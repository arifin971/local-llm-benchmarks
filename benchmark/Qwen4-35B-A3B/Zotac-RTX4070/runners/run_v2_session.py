#!/usr/bin/env python3
"""suite_v2 session driver.
Modes:
  winner: deployed server on 8080 already serving; run V2 tasks, record RAM (no abort).
  poly:   stop winner, patch Poly config (kv/ram-experts/pool-uncached/threads/max-context/extra),
          launch on 8080, carrier_180k with <7.0 GiB abort throughout; if carrier passes and
          --accuracy, run V2 tasks. Restore config bytes + winner in finally.
Usage:
  python run_v2_session.py winner
  python run_v2_session.py poly --config <cfg.json> --label UD_NVFP4_2048 --kv nvfp4 \
      --ram-experts 2048 --pool-uncached --threads 16 --max-context 200000 \
      [--extra JSON list] [--accuracy] [--carrier-only]
"""
import argparse, hashlib, json, os, subprocess, sys, time, urllib.request
from pathlib import Path

# Path-parameterized copy for publication (env overrides; defaults are relative).
BASE = Path(os.environ.get("V2_RUNS_DIR", "runs"))
SUITE = Path(os.environ.get("V2_SUITE_DIR", "fixtures/suite_v2"))
CARRIER = Path(os.environ.get("V2_CARRIER", "fixtures/carrier_180k.txt"))
TERM = Path(os.environ.get("V2_POLY_TERM", "polystrata/terminal"))
VPY = Path(os.environ.get("V2_POLY_VPY", str(TERM / ".venv" / "Scripts" / "python.exe")))
PY76 = os.environ.get("STRATA_PY76", "python3.12")
PYCUR = os.environ.get("STRATA_PY", "python3")
sys.path.insert(0, str(BASE))
import run_screen as rs  # noqa

def set_arg(lst, flag, value):
    lst = list(lst)
    if flag in lst:
        i = lst.index(flag)
        if i + 1 < len(lst):
            lst[i + 1] = value
        else:
            lst.append(value)
    else:
        lst += [flag, value]
    return lst

def drop_arg(lst, flag):
    out, skip = [], False
    for x in lst:
        if skip:
            skip = False
            continue
        if x == flag:
            skip = True
            continue
        out.append(x)
    return out

def stream(model, prompt, max_tokens, sampler, abort_below=None):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "max_tokens": max_tokens, "reasoning_effort": "high",
            "stream": True, "stream_options": {"include_usage": True}}
    req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time(); vis = []; usage = {}; tim = {}; raw = []
    with urllib.request.urlopen(req, timeout=3600) as resp:
        for chunk in resp:
            line = chunk.decode("utf-8", "ignore").strip()
            if not line:
                continue
            raw.append(line)
            if line.startswith("data: "):
                line = line[6:]
            if line == "[DONE]":
                break
            if abort_below is not None and sampler.min_avail is not None and sampler.min_avail < abort_below:
                raise RuntimeError(f"RAM_ABORT min={sampler.min_avail:.3f} < {abort_below}")
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if obj.get("timings"):
                tim = obj["timings"]
            for ch in obj.get("choices") or []:
                if ch.get("timings"):
                    tim = ch["timings"]
                d = ch.get("delta") or {}
                if d.get("content"):
                    vis.append(d["content"])
            if obj.get("usage"):
                usage = obj["usage"]
    return {"visible": "".join(vis), "usage": usage, "timings": tim,
            "elapsed_s": round(time.time() - t0, 2), "raw": raw}

def validate(tid, resp_path):
    v = SUITE / "validators" / "validate_v2.py"
    if tid == "COD2":
        cmd = [PYCUR, str(v), "cod2", str(resp_path)]
    elif tid == "SQL2":
        cmd = [PYCUR, str(v), "sql2", str(resp_path), str(SUITE / "prompts" / "SQL2.txt")]
    elif tid == "RET2":
        cmd = [PYCUR, str(v), "ret2", str(resp_path), str(SUITE / "ANSWER_KEY.json")]
    else:
        return {"task": tid, "pass": None, "note": "frontend validation deferred"}
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    last = (r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else "{}"
    try:
        return json.loads(last)
    except Exception:
        return {"task": tid, "pass": False, "error": "validator unparsable", "stdout_tail": (r.stdout or "")[-300:]}

TASKS = [("COD2", 4096), ("SQL2", 1024), ("FE2", 9216), ("RET2", 256)]

def run_tasks(model, sampler, root, abort_below, summary):
    for tid, maxt in TASKS:
        sampler.phase = tid
        prompt = (SUITE / "prompts" / f"{tid}.txt").read_text(encoding="utf-8")
        try:
            r = stream(model, prompt, maxt, sampler, abort_below)
        except RuntimeError:
            raise
        except Exception as e:
            summary[tid] = {"ok": False, "error": repr(e)}
            print(f"TASK_FAIL {tid} {e!r}", flush=True)
            continue
        tdir = root / tid
        (tdir / "responses").mkdir(parents=True, exist_ok=True)
        resp = tdir / "responses" / f"{tid}_visible.txt"
        resp.write_text(r["visible"], encoding="utf-8")
        (tdir / "responses" / f"{tid}_response.sse.txt").write_text("\n".join(r["raw"]), encoding="utf-8")
        v = validate(tid, resp)
        summary[tid] = {"ok": True, "genwin": r["timings"].get("predicted_per_second"),
                        "prefill_tps": r["timings"].get("prompt_per_second"),
                        "draft": f"{r['timings'].get('draft_n_accepted')}/{r['timings'].get('draft_n')}",
                        "elapsed_s": r["elapsed_s"], "prompt_tokens": (r["usage"] or {}).get("prompt_tokens"),
                        "completion_tokens": (r["usage"] or {}).get("completion_tokens"),
                        "cum_ram_min_gib": sampler.min_avail, "validation": v}
        print(f"TASK {tid} pass={v.get('pass')} genwin={summary[tid]['genwin']} elapsed={r['elapsed_s']} cummin={sampler.min_avail}", flush=True)
        (root / "summary_partial.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

def restore_winner():
    print("===== RESTORE_WINNER =====", flush=True)
    rt = Path(os.environ.get("STRATA_RUNTIME_DIR", "strata-runtime"))
    for f in rt.glob("launch-gsq-rco-iq3_xxs-224k*"):
        if f.suffix != ".log":
            try:
                f.unlink()
            except Exception:
                pass
    time.sleep(3)
    rout = open(BASE / "winner_restore_v2_stdout.txt", "w", encoding="utf-8")
    proc = subprocess.Popen([PY76, "-m", "strata_control.runtime", "--host", "launch-gsq-rco-iq3_xxs-224k",
                             "--shutdown-timeout", "30", "--startup-wait", "600"],
                            cwd=os.environ.get("STRATA_TERMINAL_DIR", "strata-terminal"),
                            stdout=rout, stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    ok = False; mid = ""
    for _ in range(180):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=10) as resp:
                if resp.status == 200:
                    models = json.loads(urllib.request.urlopen("http://127.0.0.1:8080/v1/models", timeout=10).read().decode("utf-8", "ignore"))
                    mid = models["data"][0]["id"]; ok = (mid == "qwen4-35b-a3b-gsq-rco-iq3_xxs"); break
        except Exception:
            pass
        time.sleep(5)
    print(f"WINNER_RESTORED ok={ok} model_id={mid} pid={proc.pid}", flush=True)
    return ok

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["winner", "poly"])
    ap.add_argument("--config")
    ap.add_argument("--label", default="POLY")
    ap.add_argument("--kv", default="nvfp4")
    ap.add_argument("--ram-experts", default="2048")
    ap.add_argument("--threads", default="16")
    ap.add_argument("--max-context", default="200000")
    ap.add_argument("--pool-uncached", action="store_true")
    ap.add_argument("--extra", default="[]")
    ap.add_argument("--accuracy", action="store_true")
    ap.add_argument("--carrier-only", action="store_true")
    a = ap.parse_args()

    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    label = "V2_WINNER" if a.mode == "winner" else f"V2_POLY_{a.label}"
    root = BASE / f"{label}_{ts}"
    root.mkdir(parents=True, exist_ok=True)
    summary = {"mode": a.mode, "label": a.label, "ts_utc": ts}

    if a.mode == "winner":
        model = "qwen4-35b-a3b-gsq-rco-iq3_xxs"
        sampler = rs.Sampler(root / "telemetry.csv"); sampler.start()
        try:
            run_tasks(model, sampler, root, None, summary)
        finally:
            sampler.phase = "DONE"
            if sampler.is_alive():
                sampler.stop_evt.set(); sampler.join(timeout=10)
            summary["cum_ram_min_gib"] = sampler.min_avail
        (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"V2_DONE {root}", flush=True)
        return

    cfg_path = Path(a.config)
    orig_bytes = cfg_path.read_bytes()
    base_cfg = json.loads(orig_bytes.decode("utf-8"))
    model = base_cfg.get("model_name") or "qwen4-35b-a3b-ud-iq4_xs"
    print(f"STOP_WINNER {rs.stop_by_port(8080)}", flush=True)
    time.sleep(5)
    sampler = None; rout = None
    try:
        cfg = json.loads(json.dumps(base_cfg))
        lst = list(cfg.get("args") or [])
        lst = set_arg(lst, "--max-context", str(a.max_context))
        lst = set_arg(lst, "--kv", a.kv)
        lst = set_arg(lst, "--threads", str(a.threads))
        lst = drop_arg(lst, "--ple-direct")
        lst = drop_arg(lst, "--ram-experts-mib")
        lst = drop_arg(lst, "--pool-uncached")
        lst = drop_arg(lst, "--dflash2")
        lst = drop_arg(lst, "--draft-model")
        lst += ["--vram-pool", "--ram-experts-mib", str(a.ram_experts)]
        if a.pool_uncached:
            lst += ["--pool-uncached"]
        extra = json.loads(a.extra)
        if extra:
            lst += list(extra)
        cfg["args"] = lst
        cfg["args_written"] = list(lst)
        cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        summary["args"] = lst
        sampler = rs.Sampler(root / "telemetry.csv"); sampler.start()
        rout = open(root / "server.txt", "w", encoding="utf-8")
        env = dict(os.environ)
        cuda_bin = os.environ.get("V2_CUDA_BIN", "")
        if cuda_bin:
            env["PATH"] = cuda_bin + ";" + env.get("PATH", "")
        proc = subprocess.Popen([str(VPY), str(TERM / "serve" / "server.py"), "--engine", "strata",
                                 "--config", str(cfg_path), "--port", "8080"],
                                cwd=str(TERM), stdout=rout, stderr=subprocess.STDOUT, env=env)
        print(f"POLY_SERVER pid={proc.pid} model={model}", flush=True)
        rs.wait_health(8080, timeout_s=1200, proc=proc)
        summary["load_ram_min_gib"] = sampler.min_avail
        print(f"LOAD_MIN {sampler.min_avail}", flush=True)
        if sampler.min_avail is not None and sampler.min_avail < 7.0:
            raise RuntimeError(f"RAM_ABORT_LOAD min={sampler.min_avail:.3f} < 7.0")
        sampler.phase = "CARRIER"
        prompt = CARRIER.read_text(encoding="utf-8")
        r = stream(model, prompt, 1024, sampler, abort_below=7.0)
        tim = r["timings"]
        summary["carrier"] = {"ok": True, "genwin": tim.get("predicted_per_second"),
                              "prefill_tps": tim.get("prompt_per_second"),
                              "draft": f"{tim.get('draft_n_accepted')}/{tim.get('draft_n')}",
                              "elapsed_s": r["elapsed_s"],
                              "prompt_tokens": (r["usage"] or {}).get("prompt_tokens"),
                              "completion_tokens": (r["usage"] or {}).get("completion_tokens"),
                              "cum_ram_min_gib": sampler.min_avail}
        print(f"CARRIER_RESULT genwin={summary['carrier']['genwin']} prefill={summary['carrier']['prefill_tps']} draft={summary['carrier']['draft']} elapsed={r['elapsed_s']} cummin={sampler.min_avail}", flush=True)
        if a.accuracy and not a.carrier_only:
            run_tasks(model, sampler, root, 7.0, summary)
    except RuntimeError as e:
        summary["error"] = repr(e)
        summary["cum_ram_min_gib"] = sampler.min_avail if sampler else None
        print(f"SESSION_FAIL {e!r}", flush=True)
    finally:
        if sampler is not None and sampler.is_alive():
            sampler.phase = "DONE"
            sampler.stop_evt.set(); sampler.join(timeout=10)
            summary.setdefault("cum_ram_min_gib", sampler.min_avail)
        print("STOP " + rs.stop_by_port(8080), flush=True)
        subprocess.run(["taskkill", "/IM", "strata-poly.exe", "/T", "/F"], capture_output=True, timeout=120)
        if rout:
            try:
                rout.close()
            except Exception:
                pass
        cfg_path.write_bytes(orig_bytes)
        print(f"POLY_CFG_RESTORED sha={hashlib.sha256(cfg_path.read_bytes()).hexdigest().upper()}", flush=True)
        restore_winner()
    (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"V2_DONE {root}", flush=True)

if __name__ == "__main__":
    main()
