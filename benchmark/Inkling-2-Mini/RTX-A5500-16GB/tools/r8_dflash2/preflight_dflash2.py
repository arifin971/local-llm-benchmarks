#!/usr/bin/env python3
"""Maintenance-window preflight for the separate DFlash2 pack.

Launches the Incumbent Basalt-Ampere binary with the DFlash2 pack on isolated port 18093
(hidden), verifies actual engine load / drafter activation / context / memory feasibility,
captures engine startup evidence, then stops the candidate server cleanly.
Run only inside the owner-authorized maintenance window with production stopped.
"""
import json, os, re, subprocess, sys, time, urllib.request
import psutil

CAMP = r"<R8>"
DF2 = os.path.join(CAMP, "work", "r8_dflash2")
EVID = os.path.join(CAMP, "evidence", "r8_dflash2", "preflight_B")
EXE = os.path.join(CAMP, "work", "r6", "basalt", "basalt-v0.7.2-ampere.1-windows-x64", "bin", "basalt.exe")
CWD = os.path.join(CAMP, "work", "r6", "basalt", "basalt-v0.7.2-ampere.1-windows-x64")
PY312 = os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Python\Python312\python.exe")
CUDA_BIN = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin\x64"
CFG = os.path.join(DF2, "configs", "config_B_dflash2.json")
PORT = 18093
ALIAS = "inkling-2-mini-iq3s-200k"
CTX = 237568
NO_WINDOW = 0x08000000


def http(port, path, timeout=5):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except Exception as e:
        return 0, {"_err": repr(e)[:200]}


def gpu():
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total,memory.used,memory.free,temperature.gpu,power.draw",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, creationflags=NO_WINDOW, timeout=10).stdout.strip()
        p = [x.strip() for x in out.split(",")]
        return {"total_mib": int(p[0]), "used_mib": int(p[1]), "free_mib": int(p[2]),
                "temp_c": int(p[3]), "power_w": None if p[4].startswith("[") else float(p[4])}
    except Exception as e:
        return {"error": repr(e)[:120]}


def kill_tree(pid):
    try:
        p = psutil.Process(pid)
        for c in reversed(p.children(recursive=True)):
            try:
                c.kill()
            except Exception:
                pass
        p.kill()
    except Exception:
        pass


def main():
    os.makedirs(EVID, exist_ok=True)
    os.makedirs(os.path.join(DF2, "logs"), exist_ok=True)
    server_log = os.path.join(DF2, "logs", "preflight_B_server.log")
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + os.pathsep + env.get("PATH", "")
    logf = open(server_log, "wb")
    p = subprocess.Popen([EXE, "serve", "--config", CFG, "--python", PY312], cwd=CWD, env=env,
                         stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    out = {"label": "preflight_B", "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "server_pid": p.pid,
           "config": CFG, "engine_bin": EXE, "checks": {}, "failures": []}
    samples = []
    try:
        ready = False
        t0 = time.time()
        while time.time() - t0 < 300:
            if p.poll() is not None:
                out["failures"].append("engine_exited_%s" % p.poll())
                break
            st, h = http(PORT, "/health", timeout=4)
            if st == 200 and h.get("loaded") and int(h.get("max_context") or 0) == CTX and h.get("model") == ALIAS:
                ready = True
                break
            time.sleep(1)
        out["boot_s"] = round(time.time() - t0, 1)
        out["ready"] = ready
        out["health"] = http(PORT, "/health", timeout=5)[1]
        out["props"] = http(PORT, "/props", timeout=5)[1]
        if not ready:
            out["failures"].append("engine_not_ready")
        else:
            # keep sampling idle memory for 8 s after load
            for _ in range(8):
                st = gpu()
                try:
                    st["avail_ram_gib"] = round(psutil.virtual_memory().available / (1 << 30), 2)
                except Exception:
                    pass
                samples.append(st)
                time.sleep(1)
            out["idle_samples"] = samples
            txt = open(server_log, encoding="utf-8", errors="replace").read()
            m = re.search(r"engine log:\s*(.+)", txt)
            ep = m.group(1).strip() if m else None
            out["engine_log_path"] = ep
            if ep and os.path.isfile(ep):
                import shutil
                shutil.copyfile(ep, os.path.join(EVID, "engine_internal.log"))
                lines = open(ep, encoding="utf-8", errors="replace").read().splitlines()
                tail = lines[-12000:]
                pats = {
                    "vram_reserve": r"VRAM reserve:",
                    "drafter_plan": r"drafter: (DSpark|DFlash 2),",
                    "drafter_compaction": r"drafter: compacted|drafter: DFlash 2 block products",
                    "kv_pool": r"KV pool:",
                    "experts_plan": r"experts: \d+ of \d+ in RAM",
                    "weights_loaded": r"weights on the GPU:",
                    "cpu_pool_workers": r"experts in RAM run on the CPU",
                    "vram_free_loaded": r"MiB of VRAM free with everything loaded",
                    "startup_placement_replan": r"startup placement:.*replanning",
                    "elastic_spill_start": r"elastic spill: serving start",
                }
                ev = {}
                for k, pat in pats.items():
                    for ln in reversed(tail):
                        if re.search(pat, ln):
                            ev[k] = ln.strip()
                            break
                out["startup_evidence"] = ev
                # context load block tail (last 80 non-progress lines)
                out["load_tail"] = [ln for ln in tail if not re.search(r"basalt load: (weights|share|into|stages)", ln)][-45:]
            else:
                out["failures"].append("engine_log_missing")
        st, h2 = http(PORT, "/health", timeout=5)
        out["health_after_idle"] = {"http": st, "body": h2}
        ev = out.get("startup_evidence", {})
        checks = {
            "http_ready_loaded_ctx": bool(ready and out.get("health", {}).get("status") == "ok" and out.get("health", {}).get("loaded") is True and out.get("health", {}).get("model") == ALIAS and int(out.get("health", {}).get("max_context") or 0) == CTX),
            "ctx_on_props": bool(((out.get("props") or {}).get("default_generation_settings") or {}).get("n_ctx") == CTX),
            "drafter_is_dflash2": "DFlash 2" in (ev.get("drafter_plan") or ""),
            "drafter_dflash2_log": "DFlash 2, 5 non-causal sliding-window layers" in (ev.get("drafter_plan") or ""),
            "dflash2_block_products_log": "DFlash 2 block products in NVFP4 planes" in (ev.get("drafter_compaction") or ""),
            "no_dspark_drafter": "DSpark" not in (ev.get("drafter_plan") or ""),
            "vram_reserve_1536": "1536 MiB" in (ev.get("vram_reserve") or ""),
            "kv_pool_237568": "237568 positions" in (ev.get("kv_pool") or ""),
            "weights_loaded": bool(ev.get("weights_loaded")),
            "engine_alive_after_idle": bool(p.poll() is None and st == 200 and h2.get("loaded") is True),
            "no_oom_error_in_log": not bool(re.search(r"out of memory|cudaError|error:.*(load|drafter)|failed to load|refused", (open(os.path.join(EVID, "engine_internal.log"), encoding="utf-8", errors="replace").read()[-20000:] if os.path.isfile(os.path.join(EVID, "engine_internal.log")) else txt[-4000:]), re.I)),
            "gpu_headroom_ok": bool(samples and min(s.get("free_mib", 0) for s in samples if "free_mib" in s) >= 256),
            "host_ram_ok": bool(samples and min(s.get("avail_ram_gib", 0) for s in samples if "avail_ram_gib" in s) >= 4.0),
        }
        out["checks"] = checks
        for k, v in checks.items():
            if not v:
                out["failures"].append(k)
        out["idle_memory_summary"] = {
            "min_free_vram_mib": min([s["free_mib"] for s in samples if "free_mib" in s], default=None),
            "max_used_vram_mib": max([s["used_mib"] for s in samples if "used_mib" in s], default=None),
            "max_temp_c": max([s["temp_c"] for s in samples if "temp_c" in s], default=None),
            "min_avail_ram_gib": min([s["avail_ram_gib"] for s in samples if "avail_ram_gib" in s], default=None),
        }
        out["ok"] = bool(ready and all(checks.values()) and not out["failures"])
    finally:
        if p.poll() is None:
            kill_tree(p.pid)
        logf.close()
        # confirm candidate port free
        try:
            for c in psutil.net_connections(kind="tcp"):
                if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == PORT and c.pid:
                    kill_tree(c.pid)
        except Exception:
            pass
        out["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        out["server_log_tail"] = open(server_log, encoding="utf-8", errors="replace").read()[-4000:] if os.path.isfile(server_log) else ""
        json.dump(out, open(os.path.join(EVID, "preflight_B.json"), "w", encoding="utf-8"), indent=1)
        print(json.dumps({"ok": out.get("ok"), "ready": out.get("ready"), "boot_s": out.get("boot_s"),
                          "checks": out.get("checks"), "failures": out.get("failures"),
                          "startup_evidence": out.get("startup_evidence"),
                          "idle_memory_summary": out.get("idle_memory_summary")}, indent=1), flush=True)
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
