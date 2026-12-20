#!/usr/bin/env python3
"""Post-restore verification for the DFlash2 maintenance window (production read-only checks + hashes)."""
import json, os, subprocess, sys, time, urllib.request

CAMP = r"<R8>"
DF2 = os.path.join(CAMP, "work", "r8_dflash2")
EVID = os.path.join(CAMP, "evidence", "r8_dflash2")
NO_WINDOW = 0x08000000

def sha(p):
    import hashlib
    if not os.path.isfile(p):
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest().upper()

def http_json(url, timeout=10):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except Exception as e:
        return 0, {"error": repr(e)[:200]}

def run(cmd, timeout=600):
    return subprocess.run(cmd, cwd=CAMP, capture_output=True, text=True, creationflags=NO_WINDOW, timeout=timeout)

def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                       capture_output=True, text=True, creationflags=NO_WINDOW, timeout=60)
    return r.stdout.strip()

def main():
    os.makedirs(EVID, exist_ok=True)
    out = {"collected_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    snap = json.load(open(os.path.join(DF2, "pre_window_snapshot.json"), encoding="utf-8"))
    t0 = time.time(); health = None; code = 0
    while time.time() - t0 < 30:
        code, h = http_json("http://127.0.0.1:8080/health", timeout=5)
        if code == 200 and h.get("loaded") and h.get("identity_verified"):
            health = h; break
        time.sleep(1)
    out["health"] = {"http": code, "body": health, "wait_s": round(time.time() - t0, 1)}
    vp = run([sys.executable, os.path.join(CAMP, "prod", "verify_production.py"), "--label", "r8_dflash2_restore"])
    out["verify_rc"] = vp.returncode
    out["verify_stdout_tail"] = vp.stdout.strip().splitlines()[-14:]
    pv = os.path.join(CAMP, "prod", "evidence", "production_verify.json")
    if os.path.isfile(pv):
        v = json.load(open(pv, encoding="utf-8"))
        out["verify"] = v
        json.dump(v, open(os.path.join(EVID, "r8_dflash2_restore_verify.json"), "w", encoding="utf-8"), indent=1)
    samples = []
    for i in range(2):
        sp = run([sys.executable, os.path.join(CAMP, "prod", "soak_probe.py")], timeout=600)
        line = (sp.stdout.strip().splitlines() or [""])[-1]
        try:
            samples.append(json.loads(line))
        except Exception:
            samples.append({"raw": line, "rc": sp.returncode, "err": sp.stderr[-200:]})
        if i == 0:
            time.sleep(10)
    out["soak_samples"] = samples
    rc, rj = http_json("http://127.0.0.1:18790/health", timeout=10)
    out["router"] = {"http": rc, "body": rj}
    # preserved files compare against snapshot
    paths = {
        "prod_pack": os.path.join(CAMP, "models", "A_IQ3S", "Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt"),
        "dflash2_pack": os.path.join(CAMP, "models", "A_IQ3S_DFLASH2", "Inkling-2-Mini-GSQ-RCO-IQ3_S-DFlash2.basalt"),
        "prod_config": os.path.join(CAMP, "prod", "basalt_config_prod.json"),
        "prod_controller": os.path.join(CAMP, "prod", "inkling_ctl_basalt.py"),
        "health_shim": os.path.join(CAMP, "prod", "health_shim.py"),
        "launcher": r"<LAB>\U71_FUSION_V10\fusion_launcher.py",
        "rollback_qwen": os.path.join(CAMP, "prod", "Rollback-To-Qwen.ps1"),
        "engine_bin": os.path.join(CAMP, "work", "r6", "basalt", "basalt-v0.7.2-ampere.1-windows-x64", "bin", "basalt.exe"),
        "config_A": os.path.join(DF2, "configs", "config_A_dspark8.json"),
        "config_B": os.path.join(DF2, "configs", "config_B_dflash2.json"),
    }
    preserved = {}
    for k, p in paths.items():
        got = sha(p)
        exp = (snap.get("hashes") or {}).get(k, {}).get("sha256")
        preserved[k] = {"path": p, "sha256": got, "expected": exp, "unchanged": got == exp}
    out["preserved_files"] = preserved
    out["prod_pack_unchanged"] = preserved["prod_pack"]["unchanged"]
    out["dflash2_pack_unchanged"] = preserved["dflash2_pack"]["unchanged"]
    out["production_config_unchanged"] = preserved["prod_config"]["unchanged"]
    out["scheduled_tasks_raw"] = ps("Get-ScheduledTask | Where-Object { $_.TaskPath -in '\\U71\\','\\' -and $_.TaskName -match 'U71|R8' } | Select-Object TaskPath,TaskName,State | ConvertTo-Json -Compress")
    out["listeners_raw"] = ps("Get-NetTCPConnection -State Listen -LocalPort 8080,18090,18093,18790,18180 -ErrorAction SilentlyContinue | Select-Object LocalPort,OwningProcess | Sort-Object LocalPort | ConvertTo-Json -Compress")
    out["engine_procs_raw"] = ps("Get-Process basalt -ErrorAction SilentlyContinue | Select-Object Id,ProcessName,Path | ConvertTo-Json -Compress")
    out["candidate_dir_procs_raw"] = ps("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'r8_dflash2|A_IQ3S_DFLASH2' } | Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    try:
        out["lease"] = json.load(open(os.path.join(DF2, "maintenance_lease.json"), encoding="utf-8"))
    except Exception as e:
        out["lease"] = {"error": repr(e)}
    wl = os.path.join(DF2, "logs", "watchdog.log")
    out["watchdog_log_tail"] = open(wl, encoding="utf-8", errors="replace").read().splitlines()[-10:] if os.path.isfile(wl) else []
    json.dump(out, open(os.path.join(EVID, "production_restore.json"), "w", encoding="utf-8"), indent=1)
    summary = {"health": out["health"]["http"], "verify": (out.get("verify") or {}).get("overall"),
               "verify_passed": (out.get("verify") or {}).get("passed"),
               "soak_ok": [bool(s.get("healthy") and s.get("chat_ok")) for s in samples],
               "router_http": rc, "inkling_ready": (rj or {}).get("inkling_ready"),
               "prod_pack_unchanged": out["prod_pack_unchanged"],
               "preserved_all": all(v["unchanged"] for v in preserved.values())}
    print(json.dumps(summary, indent=1))
    return 0 if (out["health"]["http"] == 200 and (out.get("verify") or {}).get("overall") and out["prod_pack_unchanged"] and all(v["unchanged"] for v in preserved.values())) else 1

if __name__ == "__main__":
    sys.exit(main())
