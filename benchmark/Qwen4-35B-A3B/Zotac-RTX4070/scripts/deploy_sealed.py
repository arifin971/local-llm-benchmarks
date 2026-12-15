#!/usr/bin/env python3
"""Supervised deployment helper for the sealed GSQ-RCO IQ3_XXS MTP2 configuration (sanitized release version).

Safety model:
- Default invocation is a DRY-RUN: verifies hashes you supply and prints the plan. It stops/starts nothing.
- Real deployment requires BOTH --execute AND --confirm "DEPLOY WINNER" (explicit owner authorization).
- Exclusive GPU execution: aborts if the staging port (default 8081) is occupied by an unexpected server.
- RAM/health validation is built in (sampler thread + /health polls during the monitor window; breach gate < 6.0 GiB).
  There is NO external watchdog process.
- The previous launch config is backed up before installation; any failure rolls back to it.
- Rollback-only mode: --rollback (same confirm gate).

All host-specific paths/commands are parameters (see --help). This script contains no model weights
and does not download anything. It manages LOCAL Strata launch configs/profiles only.
"""
import argparse, ctypes, hashlib, json, shutil, socket, subprocess, sys, threading, time, urllib.request
from pathlib import Path

CONFIRM_PHRASE = "DEPLOY WINNER"

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(8 * 1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest().upper()

def sha256_bytes(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()

def port_open(port: int) -> bool:
    s = socket.socket(); s.settimeout(2)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()

def kill_listener(port: int) -> None:
    r = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=60)
    for line in (r.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0] == "TCP" and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
            print(f"KILL_LISTENER port={port} pid={parts[4]}", flush=True)
            subprocess.run(["taskkill", "/PID", parts[4], "/T", "/F"], capture_output=True, timeout=120)
            return

def health_ok(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=10) as r:
            return r.status == 200
    except Exception:
        return False

class RamSampler(threading.Thread):
    """Sample available physical RAM (GiB) every 0.5s; records the minimum. Windows only."""
    def __init__(self):
        super().__init__(daemon=True)
        self.stop_evt = threading.Event()
        self.min_avail = None
    def run(self):
        class MS(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]
        while not self.stop_evt.is_set():
            m = MS(); m.dwLength = ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                avail = m.ullAvailPhys / 2**30
                self.min_avail = avail if self.min_avail is None else min(self.min_avail, avail)
            self.stop_evt.wait(0.5)

def verify_hashes(manifest_path: Path):
    data = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    entries = data.get("files", data)
    results = []
    for rel, expected in entries.items():
        p = Path(rel)
        if not p.exists():
            results.append((rel, False))
            continue
        exp = expected["sha256"] if isinstance(expected, dict) else str(expected)
        results.append((rel, sha256_file(p) == exp.upper()))
    return results

def stop_port(port: int, strata_cmd: str) -> None:
    try:
        subprocess.run([strata_cmd, "launch", "--stop"], capture_output=True, text=True, timeout=300)
    except Exception:
        pass
    for _ in range(30):
        if not port_open(port):
            break
        time.sleep(2)
    if port_open(port):
        kill_listener(port)
    time.sleep(3)

def launch_runtime(args, profile: str, log_path: Path):
    rout = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [args.python, "-m", "strata_control.runtime", "--host", profile,
         "--shutdown-timeout", "30", "--startup-wait", "600"],
        cwd=args.terminal_dir, stdout=rout, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    print(f"RUNTIME_PID {proc.pid} profile={profile}")
    return proc

def wait_health(port: int, timeout_s: int = 900) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if health_ok(port):
            return True
        time.sleep(5)
    return False

def engine_argv_ok() -> bool:
    """Best-effort identity check: find a strata.exe --serve command line via CIM."""
    script = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'strata.exe' -and "
              "$_.CommandLine -match '--serve' } | Select-Object -First 1 -ExpandProperty CommandLine")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                           capture_output=True, text=True, timeout=120)
        cl = (r.stdout or "").replace("\\", "/")
    except Exception:
        return False
    return ("--mtp" in cl and "blk40-iq3_xxs" in cl and "--spec 2" in cl and "--draft" not in cl)

def plan_lines(port, monitor_minutes):
    return [
        "PLAN (supervised deployment, exclusive GPU):",
        " 1. Verify all hashes in the supplied manifest. Abort on any mismatch.",
        " 2. Back up the current launch config; record its hash.",
        " 3. Abort if the staging port (8081) is occupied. Stop the current server on the target port.",
        " 4. Install the candidate config (profile port := target) and sync the profile.",
        " 5. Start the candidate runtime; wait for /health; check effective engine argv.",
        f" 6. Monitor health + RAM (breach gate < 6.0 GiB, no external watchdog) for {monitor_minutes} min. Any failure -> automatic rollback.",
        " 7. On success, leave the candidate serving detached and print its PID/stop command.",
    ]

def main():
    ap = argparse.ArgumentParser(description="Supervised sealed-config deployment (dry-run by default)")
    ap.add_argument("--config", required=True, help="Candidate launch config JSON (placeholders already resolved)")
    ap.add_argument("--config-name", default="gsq-rco-iq3_xxs-224k.json", help="File name to install under --launch-dir")
    ap.add_argument("--hash-manifest", required=True, help="JSON manifest mapping file paths to SHA-256 hashes")
    ap.add_argument("--profile", required=True, help="Strata profile name bound to the candidate config")
    ap.add_argument("--previous-profile", default="", help="Profile to relaunch on rollback (default: --profile)")
    ap.add_argument("--launch-dir", default=str(Path.home() / "AppData" / "Local" / "Strata" / "launch"))
    ap.add_argument("--strata-cmd", default="strata.cmd")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--terminal-dir", default=".")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--staging-port", type=int, default=8081)
    ap.add_argument("--monitor-minutes", type=int, default=10)
    ap.add_argument("--backup-dir", default="deployment_backups")
    ap.add_argument("--execute", action="store_true", help="Actually deploy (requires --confirm)")
    ap.add_argument("--rollback", action="store_true", help="Rollback-only mode (requires --execute --confirm)")
    ap.add_argument("--confirm", default="")
    args = ap.parse_args()
    previous_profile = args.previous_profile or args.profile

    launch_dir = Path(args.launch_dir)
    target_cfg = launch_dir / args.config_name
    backup_dir = Path(args.backup_dir)

    if not args.execute and not args.rollback:
        print("MODE: DRY-RUN (no servers touched)")
        for name, ok in verify_hashes(Path(args.hash_manifest)):
            print(f"VERIFY {name}: {'OK' if ok else 'MISMATCH'}")
        print(f"PORTS target_open={port_open(args.port)} staging_open={port_open(args.staging_port)} health={health_ok(args.port)}")
        for line in plan_lines(args.port, args.monitor_minutes):
            print(line)
        print('Dry-run done. To deploy, re-run with --execute --confirm "DEPLOY WINNER" after owner authorization.')
        return 0
    if args.confirm != CONFIRM_PHRASE:
        print(f'REFUSED: execution requires --confirm "{CONFIRM_PHRASE}" (explicit owner authorization).')
        return 2

    def rollback(backup_bytes):
        print("===== ROLLBACK =====")
        stop_port(args.port, args.strata_cmd)
        if backup_bytes is not None:
            target_cfg.write_bytes(backup_bytes)
            subprocess.run([args.strata_cmd, "profile", "use-config", previous_profile, "--from-config", str(target_cfg)],
                           capture_output=True, text=True, timeout=300)
            print(f"RESTORED_CONFIG {target_cfg} sha={sha256_bytes(target_cfg)}")
        launch_runtime(args, previous_profile, backup_dir / "rollback_runtime_stdout.txt")
        ok = wait_health(args.port)
        print(f"ROLLBACK_VERIFY health_ok={ok}")
        return ok

    if args.rollback:
        backups = sorted(backup_dir.glob("*.json.bak")) if backup_dir.exists() else []
        backup_bytes = backups[-1].read_bytes() if backups else None
        return 0 if rollback(backup_bytes) else 1

    print("MODE: EXECUTE (owner authorization confirmed)")
    if port_open(args.staging_port):
        print(f"ABORT: staging port {args.staging_port} occupied — exclusive-GPU guard.")
        return 1
    bad = [n for n, ok in verify_hashes(Path(args.hash_manifest)) if not ok]
    print(f"VERIFY mismatches={bad}")
    if bad:
        print("ABORT: hash mismatch.")
        return 1
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_bytes = target_cfg.read_bytes() if target_cfg.exists() else None
    if backup_bytes is not None:
        (backup_dir / (args.config_name + ".bak")).write_bytes(backup_bytes)
        print(f"BACKUP {target_cfg} sha={hashlib.sha256(backup_bytes).hexdigest().upper()} -> {backup_dir}")

    stop_port(args.port, args.strata_cmd)
    if port_open(args.port):
        print("ABORT: target port still occupied after stop attempts.")
        return 1
    c = json.loads(Path(args.config).read_text(encoding="utf-8"))
    if "port" in c:
        c["port"] = args.port
    target_cfg.write_text(json.dumps(c, indent=1), encoding="utf-8")
    subprocess.run([args.strata_cmd, "profile", "use-config", args.profile, "--from-config", str(target_cfg)],
                   capture_output=True, text=True, timeout=300)
    subprocess.run([args.strata_cmd, "profile", "set", args.profile, f"port={args.port}"],
                   capture_output=True, text=True, timeout=300)
    print(f"INSTALLED {target_cfg} sha={sha256_bytes(target_cfg)} profile_port={args.port}")

    sampler = RamSampler(); sampler.start()
    try:
        launch_runtime(args, args.profile, backup_dir / "runtime_stdout.txt")
        if not wait_health(args.port):
            raise RuntimeError("health timeout on target port")
        if not engine_argv_ok():
            raise RuntimeError("identity argv gate failed (expected MTP sidecar --spec 2, no --draft)")
        print("IDENTITY_GATE_OK")
        deadline = time.time() + args.monitor_minutes * 60
        while time.time() < deadline:
            if not health_ok(args.port):
                raise RuntimeError("health check failed during monitor window")
            if sampler.min_avail is not None and sampler.min_avail < 6.0:
                raise RuntimeError(f"RAM breach min_avail={sampler.min_avail:.3f} GiB during monitor window")
            print(f"MONITOR_OK min_avail={sampler.min_avail}")
            time.sleep(30)
    except Exception as e:
        print(f"DEPLOY_FAILURE {e!r} — rolling back")
        sampler.stop_evt.set(); sampler.join(timeout=10)
        rollback(backup_bytes)
        return 1
    sampler.stop_evt.set(); sampler.join(timeout=10)
    print(f"DEPLOYED candidate on port {args.port} (detached; stop with strata launch --stop)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
