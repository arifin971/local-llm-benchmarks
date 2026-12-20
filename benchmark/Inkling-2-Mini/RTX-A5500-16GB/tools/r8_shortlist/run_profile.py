#!/usr/bin/env python3
"""Profile the full-vocabulary Q8 DFlash2 draft head at exact 200K context (isolated binary).

Run only inside the owner-authorized maintenance window with production stopped.
Starts the isolated install/bin/basalt.exe with BASALT_DF2_PROFILE=1, one exact-200K prompt
(SY8) with max thinking, bounded decode, captures per-draft head timings from the engine log.
"""
import argparse, json, os, re, subprocess, sys, time, urllib.request, urllib.error
import psutil

CAMP = r"<R8>"
W = os.path.join(CAMP, "work", "r8_shortlist")
INST = os.path.join(W, "install")
EXE = os.path.join(INST, "bin", "basalt.exe")
PY312 = os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Python\Python312\python.exe")
CUDA_BIN = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin\x64"
ALIAS = "inkling-2-mini-iq3s-200k"
CTX = 237568
NO_WINDOW = 0x08000000


def http(port, path, body=None, timeout=1800):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            try:
                return r.status, json.loads(b)
            except Exception:
                return r.status, {"_raw": b[:1000].decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"_err": repr(e)[:300]}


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
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="profile_full")
    ap.add_argument("--config", default=os.path.join(W, "configs", "config_profile_full.json"))
    ap.add_argument("--prompt_task", default="SY8")
    ap.add_argument("--max_tokens", type=int, default=1024)
    ap.add_argument("--port", type=int, default=18093)
    ap.add_argument("--out_dir", default=os.path.join(CAMP, "evidence", "r8_shortlist", "profile_full"))
    ap.add_argument("--profile", action="store_true", default=True)
    a = ap.parse_args()
    rundir = a.out_dir
    os.makedirs(rundir, exist_ok=True)
    os.makedirs(os.path.join(W, "logs"), exist_ok=True)
    slog = os.path.join(W, "logs", a.label + "_server.log")
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + os.pathsep + env.get("PATH", "")
    if a.profile:
        env["BASALT_DF2_PROFILE"] = "1"
    logf = open(slog, "wb")
    p = subprocess.Popen([EXE, "serve", "--config", a.config, "--python", PY312], cwd=INST, env=env,
                         stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    out = {"label": a.label, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "pid": p.pid,
           "engine_bin": EXE, "config": a.config, "prompt_task": a.prompt_task, "max_tokens": a.max_tokens,
           "profile_env": bool(a.profile)}
    try:
        ready = False; t0 = time.time()
        while time.time() - t0 < 300:
            if p.poll() is not None:
                out["early_exit"] = p.poll(); break
            st, h = http(a.port, "/health", timeout=4)
            if st == 200 and h.get("loaded") and int(h.get("max_context") or 0) == CTX:
                ready = True; break
            time.sleep(1)
        out["boot_s"] = round(time.time() - t0, 1); out["ready"] = ready
        out["health"] = http(a.port, "/health", timeout=5)[1]
        if not ready:
            raise SystemExit(json.dumps(out, indent=1))
        time.sleep(2)
        prompt = json.load(open(os.path.join(CAMP, "evidence", "runs", "t_exact_200k", f"prompt_exact_{a.prompt_task}.json"), encoding="utf-8"))["prompt"]
        sess = a.label + "-" + a.prompt_task
        body = {"model": ALIAS, "max_tokens": a.max_tokens, "temperature": 0, "reasoning_effort": "max",
                "messages": [{"role": "user", "content": prompt}], "session_id": sess}
        t1 = time.time()
        code, resp = http(a.port, "/v1/chat/completions", body, timeout=1800)
        wall = time.time() - t1
        out["http"] = code; out["wall_s"] = round(wall, 2)
        if code == 200 and isinstance(resp, dict):
            ch = (resp.get("choices") or [{}])[0]; msg = ch.get("message") or {}
            content = msg.get("content") or ""; reasoning = msg.get("reasoning_content") or ""
            out["usage"] = resp.get("usage"); out["timings"] = resp.get("timings")
            out["finish_reason"] = ch.get("finish_reason")
            out["answer_chars"] = len(content); out["reasoning_chars"] = len(reasoning)
            open(os.path.join(rundir, "answer.txt"), "w", encoding="utf-8").write(content)
            open(os.path.join(rundir, "reasoning.txt"), "w", encoding="utf-8").write(reasoning)
            json.dump(resp, open(os.path.join(rundir, "response.json"), "w", encoding="utf-8"), indent=1)
        else:
            out["error"] = json.dumps(resp)[:1500]
        out["health_after"] = http(a.port, "/health", timeout=5)[1]
        try:
            out["props"] = http(a.port, "/props", timeout=5)[1]
        except Exception:
            pass
    finally:
        if p.poll() is None:
            kill_tree(p.pid)
        logf.close()
        try:
            for c in psutil.net_connections(kind="tcp"):
                if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == a.port and c.pid:
                    kill_tree(c.pid)
        except Exception:
            pass
        txt = open(slog, encoding="utf-8", errors="replace").read() if os.path.isfile(slog) else ""
        m = re.search(r"engine log:\s*(.+)", txt)
        ep = m.group(1).strip() if m else None
        out["engine_log_path"] = ep
        if ep and os.path.isfile(ep):
            import shutil
            shutil.copyfile(ep, os.path.join(rundir, "engine_internal.log"))
            lines = open(ep, encoding="utf-8", errors="replace").read().splitlines()
            tail = lines[-20000:]
            out["startup_lines"] = [ln for ln in tail if re.search(r"VRAM reserve:|drafter: DFlash 2,|drafter head:|drafter: DFlash 2 block products|KV pool:|experts: \d+ of|weights on the GPU|VRAM free with everything", ln)][-12:]
            prof = []
            for ln in tail:
                if "dflash2 profile:" in ln:
                    rec = {"raw": ln.strip()}
                    for k, pat in [("call", r"call=(\d+)"), ("pos", r"pos=(-?\d+)"), ("n", r"n=(\d+)"),
                                   ("total_us", r"total_us=([\d.]+)"), ("head_stage_us", r"head_stage_us=([\d.]+)"),
                                   ("norm_us", r"norm=([\d.]+)"), ("head_q8_gemm_us", r"head_q8_gemm=([\d.]+)"),
                                   ("sel_h_us", r"sel_h=([\d.]+)"), ("top16_us", r"top16=([\d.]+)"),
                                   ("select_us", r"select=([\d.]+)")]:
                        mm = re.search(pat, ln)
                        if mm:
                            rec[k] = int(mm.group(1)) if k in ("call", "pos", "n") else float(mm.group(1))
                    prof.append(rec)
            out["profile_samples"] = prof
        out["server_log_tail"] = txt[-3000:]
        out["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        json.dump(out, open(os.path.join(rundir, a.label + ".json"), "w", encoding="utf-8"), indent=1)
        print(json.dumps({k: out.get(k) for k in ("label", "ready", "boot_s", "http", "wall_s", "usage", "timings", "finish_reason", "startup_lines", "profile_samples")}, indent=1))
        if out.get("profile_samples"):
            s = out["profile_samples"][-1]
            print("LAST_PROFILE", json.dumps(s))

if __name__ == "__main__":
    main()
