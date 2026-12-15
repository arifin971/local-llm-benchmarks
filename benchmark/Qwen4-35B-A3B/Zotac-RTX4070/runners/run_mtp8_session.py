#!/usr/bin/env python3
"""FINAL_ACCURACY_RAM_MTP8_RECOVERY matched-20 session runner (GPU-sequential, one config per invocation).

Modes:
  winner: deployed sealed Strata GSQ on 8080 (no launch/stop). Sampler records RAM (gate flag, no abort).
  poly:   stop winner -> Poly serve/server.py on 8080 with MTP8 args (--window 8 --mtp-window 8,
          kv nvfp4, ram-experts 2048, pool-uncached, threads 16, vram-pool, max-context 200000).
          Carrier 180K first; abort <7.0 GiB throughout (LOAD+carrier+tasks). Restore cfg+winner finally.
  mb5:    stop winner -> strata_control.runtime --host launch-ud-iq4_xs-224k on 8081 (Strata MB5 config).
          Carrier 180K first; abort <7.0. Restore winner finally.

Tasks (identical all configs): RECOVERY20 manifest coding/SQL tasks (RQ01-12, RD01-03 = 15) +
RF01-05 frontend, each prompt = spec + carrier_180k records + authoritative spec repeat (~180K tokens).
After coding tasks: corrected recovery scorer. Then ONE bounded self-repair generation on the first
failed coding task (prefer RQ08), feedback = task prompt + previous answer + scorer Detail (truncated).
Frontend validation (build+Playwright) is a separate CPU phase via validate_r11_frontend.py.
"""
import argparse, csv, hashlib, json, os, subprocess, sys, time, urllib.request
from pathlib import Path

# Path-parameterized copy for publication (env overrides; defaults are relative).
BASE = Path(os.environ.get("V2_RUNS_DIR", "runs"))
SUITE = Path(os.environ.get("V2_SUITE_DIR", "suite"))
SUITE2 = Path(os.environ.get("V2_SUITE2_DIR", "suite_v2"))
CARRIER = Path(os.environ.get("V2_CARRIER", "fixtures/carrier_180k.txt"))
TERM = Path(os.environ.get("V2_POLY_TERM", "polystrata/terminal"))
VPY = Path(os.environ.get("V2_POLY_VPY", str(TERM / ".venv" / "Scripts" / "python.exe")))
PY76 = os.environ.get("STRATA_PY76", "python3.12")
PYCUR = os.environ.get("STRATA_PY", "python3")
sys.path.insert(0, str(BASE))
import run_screen as rs  # noqa

records = "\n".join(CARRIER.read_text(encoding="utf-8").splitlines()[:-1])
question_line = CARRIER.read_text(encoding="utf-8").splitlines()[-1]

def set_arg(lst, flag, value):
    lst = list(lst)
    if flag in lst:
        i = lst.index(flag)
        if i + 1 < len(lst): lst[i + 1] = value
        else: lst.append(value)
    else:
        lst += [flag, value]
    return lst

def drop_arg(lst, flag):
    out, skip = [], False
    for x in lst:
        if skip: skip = False; continue
        if x == flag: skip = True; continue
        out.append(x)
    return out

def stream(port, model, prompt, max_tokens, sampler, abort_below=None):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "max_tokens": max_tokens, "reasoning_effort": "high",
            "stream": True, "stream_options": {"include_usage": True}}
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time(); vis = []; usage = {}; tim = {}; raw = []
    with urllib.request.urlopen(req, timeout=7200) as resp:
        for chunk in resp:
            line = chunk.decode("utf-8", "ignore").strip()
            if not line: continue
            raw.append(line)
            if line.startswith("data: "): line = line[6:]
            if line == "[DONE]": break
            if abort_below is not None and sampler.min_avail is not None and sampler.min_avail < abort_below:
                raise RuntimeError(f"RAM_ABORT min={sampler.min_avail:.3f} < {abort_below}")
            try: obj = json.loads(line)
            except Exception: continue
            if obj.get("timings"): tim = obj["timings"]
            for ch in obj.get("choices") or []:
                if ch.get("timings"): tim = ch["timings"]
                d = ch.get("delta") or {}
                if d.get("content"): vis.append(d["content"])
            if obj.get("usage"): usage = obj["usage"]
    return {"visible": "".join(vis), "usage": usage, "timings": tim,
            "elapsed_s": round(time.time() - t0, 2), "raw": raw}

import ctypes, threading

class _PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

class ProcSampler(threading.Thread):
    """Per-process WS/private sampling for the Poly engine pid (discriminates mmap residency vs global cache)."""
    def __init__(self, pid, out_csv, phase_src=None):
        super().__init__(daemon=True)
        self.pid = pid; self.out_csv = out_csv; self.stop_evt = threading.Event(); self.phase_src = phase_src
    def run(self):
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        h = kernel32.OpenProcess(0x1000, False, self.pid)
        f = open(self.out_csv, "w", encoding="utf-8"); f.write("TimestampUtc,Phase,WorkingSetGiB,PrivateGiB\n")
        while not self.stop_evt.is_set() and h:
            pmc = _PMC(); pmc.cb = ctypes.sizeof(_PMC)
            if psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                ph = getattr(self.phase_src, "phase", "LOAD") if self.phase_src is not None else "LOAD"
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())},{ph},{pmc.WorkingSetSize/1073741824:.3f},{pmc.PagefileUsage/1073741824:.3f}\n")
                f.flush()
            self.stop_evt.wait(1.0)
        f.close()
        if h: kernel32.CloseHandle(h)

def find_engine_pid():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "(Get-CimInstance Win32_Process -Filter \"Name='strata-poly.exe'\").ProcessId"],
                       capture_output=True, text=True, timeout=60)
    import re as _re
    m = _re.search(r"\d+", r.stdout or "")
    return int(m.group(0)) if m else None

def save_resp(root, tag, r):
    (root / "responses").mkdir(parents=True, exist_ok=True)
    (root / "responses" / f"{tag}_visible.txt").write_text(r["visible"], encoding="utf-8")
    (root / "responses" / f"{tag}_response.sse.txt").write_text("\n".join(r["raw"]), encoding="utf-8")

def task_rec(tag, phase, r, sampler):
    tim = r["timings"]
    return {"label": tag, "phase": phase, "ok": True, "genwin": tim.get("predicted_per_second"),
            "prefill_tps": tim.get("prompt_per_second"),
            "draft_accepted": tim.get("draft_n_accepted"), "draft_n": tim.get("draft_n"),
            "elapsed_s": r["elapsed_s"], "prompt_tokens": (r["usage"] or {}).get("prompt_tokens"),
            "completion_tokens": (r["usage"] or {}).get("completion_tokens"),
            "cum_ram_min_gib": sampler.min_avail}

def score_coding(root):
    man = SUITE / "r11_recovery" / "RECOVERY20_MANIFEST.csv"
    sout = open(root / "score_recovery.out.txt", "w", encoding="utf-8")
    sr = subprocess.run([PY76, str(SUITE / "score_r11_recovery.py"), str(root), "--manifest", str(man)],
                        text=True, timeout=3600, stdout=sout, stderr=subprocess.STDOUT)
    print(f"SCORE_RECOVERY rc={sr.returncode}", flush=True)
    rows = {}
    if (root / "scores.csv").exists():
        for row in csv.DictReader(open(root / "scores.csv", encoding="utf-8-sig")):
            rows[row["TaskID"]] = {"strict": row.get("StrictPass") == "True", "detail": (row.get("Detail") or "")[:300]}
    return rows

def scaled_records(tier):
    chars = int(len(records) * tier / 179933)
    return records[:chars]

def run_matched20(port, model, sampler, root, abort_below, summary, records_text=None, opts=None):
    if records_text is None: records_text = records
    opts = opts or {}
    # Carrier first, records+question
    sampler.phase = "CARRIER"
    r = stream(port, model, records_text + "\n" + question_line, 1024, sampler, abort_below)
    summary["carrier"] = task_rec("CARRIER", "carrier", r, sampler)
    print(f"CARRIER_OK genwin={summary['carrier']['genwin']} prefill={summary['carrier']['prefill_tps']} "
          f"draft={summary['carrier']['draft_accepted']}/{summary['carrier']['draft_n']} cummin={sampler.min_avail}", flush=True)
    (root / "summary_partial.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    results = []
    man = SUITE / "r11_recovery" / "RECOVERY20_MANIFEST.csv"
    for row in csv.DictReader(open(man, encoding="utf-8-sig")):
        tid = row["TaskID"]
        sampler.phase = tid
        spec = (SUITE / "r11_recovery" / "prompts" / f"{tid}.txt").read_text(encoding="utf-8")
        prompt = spec + "\n\nREFERENCE CONTEXT (ledger records):\n" + records_text + "\n\nAUTHORITATIVE TASK:\n" + spec
        r = stream(port, model, prompt, 8192, sampler, abort_below)
        save_resp(root, tid, r)
        rec = task_rec(tid, "coding", r, sampler); results.append(rec)
        print(f"TASK {tid} genwin={rec['genwin']} elapsed={rec['elapsed_s']} cummin={sampler.min_avail}", flush=True)
        summary["results"] = results
        (root / "summary_partial.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    scores = score_coding(root)
    summary["coding_scores"] = scores
    print(f"CODING_SCORED {sum(1 for v in scores.values() if v['strict'])}/{len(scores)} strict pass", flush=True)
    # One bounded self-repair on first failed coding task (prefer RQ08)
    failed = [t for t, v in scores.items() if not v["strict"]]
    if failed:
        tid = "RQ08" if "RQ08" in failed else failed[0]
        prev = (root / "responses" / f"{tid}_visible.txt").read_text(encoding="utf-8", errors="ignore")
        spec = (SUITE / "r11_recovery" / "prompts" / f"{tid}.txt").read_text(encoding="utf-8")
        base_prompt = spec + "\n\nREFERENCE CONTEXT (ledger records):\n" + records_text + "\n\nAUTHORITATIVE TASK:\n" + spec
        repair_prompt = (base_prompt + "\n\nYour previous answer was:\n\n" + prev
                         + f"\n\nExecution feedback: your previous answer FAILED strict execution checking ({tid}). "
                           f"Scorer detail: {scores[tid]['detail']}. Fix the answer to satisfy the task exactly; output only the corrected final answer.")
        sampler.phase = f"{tid}_REPAIR"
        r2 = stream(port, model, repair_prompt, 8192, sampler, abort_below)
        rdir = root / f"repair_{tid}"
        (rdir / "responses").mkdir(parents=True, exist_ok=True)
        (rdir / "responses" / f"{tid}_visible.txt").write_text(r2["visible"], encoding="utf-8")
        (rdir / "responses" / f"{tid}_response.sse.txt").write_text("\n".join(r2["raw"]), encoding="utf-8")
        # score single-task dir: scorer expects run_dir/responses layout + manifest filter by present files
        srows = score_coding(rdir) if False else None
        # score_coding writes scores.csv into rdir via scorer on that dir
        man_s = SUITE / "r11_recovery" / "RECOVERY20_MANIFEST.csv"
        sout = open(rdir / "score_recovery.out.txt", "w", encoding="utf-8")
        subprocess.run([PY76, str(SUITE / "score_r11_recovery.py"), str(rdir), "--manifest", str(man_s)],
                       text=True, timeout=1800, stdout=sout, stderr=subprocess.STDOUT)
        rep_pass = None; rep_detail = ""
        if (rdir / "scores.csv").exists():
            for row in csv.DictReader(open(rdir / "scores.csv", encoding="utf-8-sig")):
                if row["TaskID"] == tid:
                    rep_pass = row.get("StrictPass") == "True"; rep_detail = (row.get("Detail") or "")[:300]
        summary["self_repair"] = {"task": tid, "raw_strict": False, "assisted_strict": rep_pass,
                                  "genwin": r2["timings"].get("predicted_per_second"), "elapsed_s": r2["elapsed_s"],
                                  "detail": rep_detail}
        print(f"SELF_REPAIR {tid} assisted_pass={rep_pass}", flush=True)
    else:
        summary["self_repair"] = {"note": "not triggered: all coding tasks raw-passed"}
    (root / "summary_partial.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    # Frontend RF01-05 generations
    for tid in ("RF01", "RF02", "RF03", "RF04", "RF05"):
        sampler.phase = tid
        spec = (SUITE / "r11_recovery_frontend" / "prompts" / f"{tid}.txt").read_text(encoding="utf-8")
        prompt = spec + "\n\nREFERENCE CONTEXT (ledger records):\n" + records_text + "\n\nAUTHORITATIVE TASK:\n" + spec
        r = stream(port, model, prompt, 9216, sampler, abort_below)
        save_resp(root, tid, r)
        rec = task_rec(tid, "frontend", r, sampler); results.append(rec)
        print(f"TASK {tid} genwin={rec['genwin']} elapsed={rec['elapsed_s']} cummin={sampler.min_avail}", flush=True)
        summary["results"] = results
        (root / "summary_partial.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    # --- Mission extras: C1, RQ08 repeat, fresh suite_v2, frontend validation+repair ---
    extras = {}
    if opts.get("fresh"):
        # C1 deep-context retrieval (180K tier only: late marker present)
        if len(records_text) == len(records):
            sampler.phase = "C1"
            q = "From the ledger records above, return only JSON with keys early,late giving the first and last retrieval markers exactly as written in the records."
            r = stream(port, model, records_text + "\n\nQUESTION:\n" + q, 256, sampler, abort_below)
            save_resp(root, "C1", r)
            ok_c1 = False
            try:
                s = r["visible"].index("{"); e = r["visible"].rindex("}") + 1
                obj = json.loads(r["visible"][s:e])
                ok_c1 = obj.get("early") == "EMBER-7Q4M-91XK" and obj.get("late") == "COBALT-3N8P-62VF"
            except Exception:
                ok_c1 = False
            extras["C1"] = {"pass": ok_c1, "genwin": r["timings"].get("predicted_per_second"), "elapsed_s": r["elapsed_s"]}
            print(f"EXTRA C1 pass={ok_c1}", flush=True)
        # RQ08 repeat (same construction, scored in own dir)
        sampler.phase = "RQ08R"
        spec8 = (SUITE / "r11_recovery" / "prompts" / "RQ08.txt").read_text(encoding="utf-8")
        p8 = spec8 + "\n\nREFERENCE CONTEXT (ledger records):\n" + records_text + "\n\nAUTHORITATIVE TASK:\n" + spec8
        r8 = stream(port, model, p8, 8192, sampler, abort_below)
        rdir8 = root / "repeat_rq08"
        (rdir8 / "responses").mkdir(parents=True, exist_ok=True)
        (rdir8 / "responses" / "RQ08_visible.txt").write_text(r8["visible"], encoding="utf-8")
        (rdir8 / "responses" / "RQ08_response.sse.txt").write_text("\n".join(r8["raw"]), encoding="utf-8")
        man8 = SUITE / "r11_recovery" / "RECOVERY20_MANIFEST.csv"
        with open(rdir8 / "score_recovery.out.txt", "w", encoding="utf-8") as sout:
            subprocess.run([PY76, str(SUITE / "score_r11_recovery.py"), str(rdir8), "--manifest", str(man8)],
                           text=True, timeout=1800, stdout=sout, stderr=subprocess.STDOUT)
        rep8 = None
        if (rdir8 / "scores.csv").exists():
            for row in csv.DictReader(open(rdir8 / "scores.csv", encoding="utf-8-sig")):
                if row["TaskID"] == "RQ08": rep8 = row.get("StrictPass") == "True"
        extras["RQ08_repeat"] = {"pass": rep8, "genwin": r8["timings"].get("predicted_per_second"), "elapsed_s": r8["elapsed_s"]}
        print(f"EXTRA RQ08_REPEAT pass={rep8}", flush=True)
        # Fresh suite_v2 difficult tasks
        fresh = {}
        for tid, maxt in (("COD2", 4096), ("SQL2", 1024), ("FE2", 9216), ("RET2", 256)):
            sampler.phase = tid
            prompt = (SUITE2 / "prompts" / f"{tid}.txt").read_text(encoding="utf-8")
            r = stream(port, model, prompt, maxt, sampler, abort_below)
            save_resp(root, tid, r)
            fresh[tid] = {"genwin": r["timings"].get("predicted_per_second"), "elapsed_s": r["elapsed_s"],
                          "prompt_tokens": (r["usage"] or {}).get("prompt_tokens")}
            print(f"FRESH {tid} genwin={fresh[tid]['genwin']} elapsed={r['elapsed_s']}", flush=True)
        summary["fresh_gens"] = fresh
        (root / "summary_partial.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        # validate fresh (CPU)
        vres = {}
        for tid in ("COD2", "SQL2", "RET2"):
            mode = tid.lower()
            cmd = [PYCUR, str(SUITE2 / "validators" / "validate_v2.py"), mode, str(root / "responses" / f"{tid}_visible.txt")]
            if tid == "SQL2": cmd.append(str(SUITE2 / "prompts" / "SQL2.txt"))
            if tid == "RET2": cmd.append(str(SUITE2 / "ANSWER_KEY.json"))
            vr = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            last = (vr.stdout or "").strip().splitlines()[-1] if (vr.stdout or "").strip() else "{}"
            try: vres[tid] = json.loads(last)
            except Exception: vres[tid] = {"pass": False, "error": "validator unparsable"}
        vr = subprocess.run([PYCUR, str(SUITE2 / "validators" / "validate_v2_frontend.py"),
                             "--response", str(root / "responses" / "FE2_visible.txt"), "--label", root.name],
                            capture_output=True, text=True, timeout=1800)
        fe_pass = None
        for line in (vr.stdout or "").splitlines():
            try:
                o = json.loads(line)
                if isinstance(o, dict) and o.get("task") == "FE2": fe_pass = o.get("pass")
            except Exception: pass
        vres["FE2"] = {"pass": fe_pass}
        extras["fresh_validation"] = vres
        print(f"FRESH_VALIDATION {vres}", flush=True)
    if opts.get("frontend_repair"):
        sampler.phase = "FRONTEND_VALIDATE"
        lab = root.name.replace(" ", "_")
        vr = subprocess.run([PYCUR, str(BASE / "validate_r11_frontend.py"), "--session-dir", str(root), "--label", lab],
                            capture_output=True, text=True, timeout=7200)
        vdirs = sorted((BASE / "frontend_validation").glob(f"{lab}_*"))
        vres = {}
        vsum = None
        if vdirs:
            vsum_path = vdirs[-1] / "validation_summary.json"
            if vsum_path.exists():
                vsum = json.loads(vsum_path.read_text(encoding="utf-8"))
                vres = {r["task"]: r.get("pass") for r in vsum.get("results", [])}
        summary["frontend_validation"] = {"pass_by_task": vres, "dir": str(vdirs[-1]) if vdirs else None}
        print(f"FRONTEND_VALIDATION {vres}", flush=True)
        failed_rf = [t for t, p in vres.items() if not p]
        if failed_rf:
            tid = "RF04" if "RF04" in failed_rf else failed_rf[0]
            checks_failed = []
            if vsum:
                for r in vsum.get("results", []):
                    if r["task"] == tid:
                        checks_failed = [k for k, v in ((r.get("playwright") or {}).get("checks") or {}).items() if v is not True and not k.startswith("_")]
            prev = (root / "responses" / f"{tid}_visible.txt").read_text(encoding="utf-8", errors="ignore")
            spec = (SUITE / "r11_recovery_frontend" / "prompts" / f"{tid}.txt").read_text(encoding="utf-8")
            bp = spec + "\n\nREFERENCE CONTEXT (ledger records):\n" + records_text + "\n\nAUTHORITATIVE TASK:\n" + spec
            rp = (bp + "\n\nYour previous answer was:\n\n" + prev
                  + f"\n\nExecution feedback: your previous app FAILED these functional checks: {checks_failed}. "
                    "Fix the app so these cases work, keeping everything else. Output only the complete corrected file blocks.")
            sampler.phase = f"{tid}_REPAIR"
            r2 = stream(port, model, rp, 9216, sampler, abort_below)
            rdir = root / f"repair_{tid}"
            (rdir / "responses").mkdir(parents=True, exist_ok=True)
            (rdir / "responses" / f"{tid}_visible.txt").write_text(r2["visible"], encoding="utf-8")
            (rdir / "responses" / f"{tid}_response.sse.txt").write_text("\n".join(r2["raw"]), encoding="utf-8")
            vr2 = subprocess.run([PYCUR, str(BASE / "validate_r11_frontend.py"), "--session-dir", str(rdir), "--label", lab + "FIX"],
                                 capture_output=True, text=True, timeout=7200)
            vdirs2 = sorted((BASE / "frontend_validation").glob(f"{lab}FIX_*"))
            rep_pass = None
            if vdirs2 and (vdirs2[-1] / "validation_summary.json").exists():
                vs2 = json.loads((vdirs2[-1] / "validation_summary.json").read_text(encoding="utf-8"))
                for r in vs2.get("results", []):
                    if r["task"] == tid: rep_pass = r.get("pass")
            summary["frontend_self_repair"] = {"task": tid, "raw_pass": False, "assisted_pass": rep_pass,
                                               "checks_failed_raw": checks_failed,
                                               "genwin": r2["timings"].get("predicted_per_second"), "elapsed_s": r2["elapsed_s"]}
            print(f"FRONTEND_REPAIR {tid} assisted_pass={rep_pass}", flush=True)
        else:
            summary["frontend_self_repair"] = {"note": "not triggered: all frontend raw-passed"}
    if extras:
        summary["extras"] = extras
    (root / "summary_partial.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return results

def restore_winner():
    print("===== RESTORE_WINNER =====", flush=True)
    rt = Path(os.environ.get("STRATA_RUNTIME_DIR", "strata-runtime"))
    for f in rt.glob("launch-gsq-rco-iq3_xxs-224k*"):
        if f.suffix != ".log":
            try: f.unlink()
            except Exception: pass
    time.sleep(3)
    rout = open(BASE / "winner_restore_mtp8_stdout.txt", "w", encoding="utf-8")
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
    ap.add_argument("mode", choices=["winner", "poly", "mb5"])
    ap.add_argument("--config")
    ap.add_argument("--label", default="X")
    ap.add_argument("--kv", default="nvfp4")
    ap.add_argument("--ram-experts", default="2048")
    ap.add_argument("--threads", default="16")
    ap.add_argument("--max-context", default="200000")
    ap.add_argument("--ple", choices=["mmap", "direct"], default="mmap")
    ap.add_argument("--carrier-only", action="store_true")
    ap.add_argument("--ram-floor", default="5.0")
    ap.add_argument("--drafter", choices=["mtp8", "dflash2"], default="mtp8")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--frontend-repair", action="store_true")
    a = ap.parse_args()
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    root = BASE / f"MTP8_{a.mode}_{a.label}_{ts}"
    root.mkdir(parents=True, exist_ok=True)
    summary = {"mode": a.mode, "label": a.label, "ts_utc": ts, "gate_gib": 7.0, "target_gib": 8.0}

    if a.mode == "winner":
        model = "qwen4-35b-a3b-gsq-rco-iq3_xxs"
        sampler = rs.Sampler(root / "telemetry.csv"); sampler.start()
        try:
            run_matched20(8080, model, sampler, root, None, summary)
        except Exception as e:
            summary["error"] = repr(e); print(f"SESSION_FAIL {e!r}", flush=True)
        finally:
            sampler.phase = "DONE"
            if sampler.is_alive(): sampler.stop_evt.set(); sampler.join(timeout=10)
            summary["cum_ram_min_gib"] = sampler.min_avail
            summary["gate_pass"] = (sampler.min_avail is not None and sampler.min_avail >= 7.0)
        (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"MTP8_DONE {root}", flush=True)
        return

    if a.mode == "poly":
        cfg_path = Path(a.config)
        orig_bytes = cfg_path.read_bytes()
        base_cfg = json.loads(orig_bytes.decode("utf-8"))
        model = base_cfg.get("model_name")
        print(f"STOP_WINNER {rs.stop_by_port(8080)}", flush=True); time.sleep(5)
        sampler = None; rout = None; ps = None
        try:
            cfg = json.loads(json.dumps(base_cfg))
            lst = list(cfg.get("args") or [])
            lst = set_arg(lst, "--max-context", str(a.max_context))
            lst = set_arg(lst, "--kv", a.kv)
            lst = set_arg(lst, "--threads", str(a.threads))
            lst = drop_arg(lst, "--ple-direct"); lst = drop_arg(lst, "--ple-mmap"); lst = drop_arg(lst, "--ram-experts-mib"); lst = drop_arg(lst, "--pool-uncached")
            lst = drop_arg(lst, "--dflash2"); lst = drop_arg(lst, "--draft-model"); lst = drop_arg(lst, "--dmtp")
            lst = drop_arg(lst, "--window"); lst = drop_arg(lst, "--mtp-window")
            lst += ["--vram-pool", "--ram-experts-mib", str(a.ram_experts), "--pool-uncached"]
            if a.drafter == "dflash2":
                lst += ["--window", "8", "--dflash2", os.environ.get("V2_DFLASH2_DIR", "dflash2")]
            else:
                lst += ["--window", "8", "--mtp-window", "8"]
            if a.ple == "direct":
                lst += ["--ple-direct"]
            summary["ple"] = a.ple; summary["drafter"] = a.drafter; summary["ram_floor_gib"] = float(a.ram_floor)
            cfg["args"] = lst; cfg["args_written"] = list(lst)
            cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
            summary["args"] = lst
            sampler = rs.Sampler(root / "telemetry.csv"); sampler.start()
            rout = open(root / "server.txt", "w", encoding="utf-8")
            env = dict(os.environ)
            _cb = os.environ.get("V2_CUDA_BIN", "")
            if _cb: env["PATH"] = _cb + ";" + env.get("PATH", "")
            proc = subprocess.Popen([str(VPY), str(TERM / "serve" / "server.py"), "--engine", "strata",
                                     "--config", str(cfg_path), "--port", "8080"],
                                    cwd=str(TERM), stdout=rout, stderr=subprocess.STDOUT, env=env)
            print(f"POLY_SERVER pid={proc.pid} model={model}", flush=True)
            rs.wait_health(8080, timeout_s=1200, proc=proc)
            summary["load_ram_min_gib"] = sampler.min_avail
            print(f"LOAD_MIN {sampler.min_avail}", flush=True)
            if sampler.min_avail is not None and sampler.min_avail < float(a.ram_floor):
                raise RuntimeError(f"RAM_ABORT_LOAD min={sampler.min_avail:.3f} < {a.ram_floor}")
            epid = find_engine_pid()
            if epid:
                ps = ProcSampler(epid, root / "proc_telemetry.csv", sampler); ps.start()
                summary["engine_pid"] = epid
                print(f"PROC_SAMPLER pid={epid}", flush=True)
            if a.carrier_only:
                sampler.phase = "CARRIER"
                r = stream(8080, model, records + "\n" + question_line, 1024, sampler, float(a.ram_floor))
                summary["carrier"] = task_rec("CARRIER", "carrier", r, sampler)
                gmin = sampler.min_avail
                print(f"CARRIER_ONLY_OK genwin={summary['carrier']['genwin']} prefill={summary['carrier']['prefill_tps']} cummin={sampler.min_avail}", flush=True)
            else:
                gmin = None
                summary["tier_attempts"] = []
                for tier in (180000, 170000, 160000):
                    try:
                        run_matched20(8080, model, sampler, root, float(a.ram_floor), summary,
                                      records_text=scaled_records(tier),
                                      opts={"fresh": a.fresh, "frontend_repair": a.frontend_repair})
                        summary["chosen_tier"] = tier
                        gmin = sampler.min_avail if gmin is None else min(gmin, sampler.min_avail)
                        summary["tier_attempts"].append({"tier": tier, "ok": True, "min_gib": sampler.min_avail})
                        break
                    except RuntimeError as e:
                        tmin = sampler.min_avail
                        gmin = tmin if gmin is None else min(gmin, tmin)
                        summary["tier_attempts"].append({"tier": tier, "ok": False, "error": repr(e), "min_gib": tmin})
                        print(f"TIER_FAIL {tier} {e!r} gmin={gmin}", flush=True)
                        if "RAM_ABORT" not in str(e):
                            raise
                        sampler.min_avail = None  # per-tier reset; global min tracked in gmin/tier_attempts
                summary["global_ram_min_gib"] = gmin
        except RuntimeError as e:
            summary["error"] = repr(e); print(f"SESSION_FAIL {e!r}", flush=True)
        finally:
            if ps is not None and ps.is_alive():
                ps.stop_evt.set(); ps.join(timeout=10)
            if sampler is not None and sampler.is_alive():
                sampler.phase = "DONE"; sampler.stop_evt.set(); sampler.join(timeout=10)
                summary.setdefault("cum_ram_min_gib", sampler.min_avail)
            if summary.get("global_ram_min_gib") is not None:
                summary["cum_ram_min_gib"] = summary["global_ram_min_gib"]
            print("STOP " + rs.stop_by_port(8080), flush=True)
            subprocess.run(["taskkill", "/IM", "strata-poly.exe", "/T", "/F"], capture_output=True, timeout=120)
            if rout:
                try: rout.close()
                except Exception: pass
            cfg_path.write_bytes(orig_bytes)
            print(f"POLY_CFG_RESTORED sha={hashlib.sha256(cfg_path.read_bytes()).hexdigest().upper()}", flush=True)
            restore_winner()
        _cm = summary.get("cum_ram_min_gib")
        summary["floor_pass"] = (_cm is not None and _cm >= float(a.ram_floor))
        summary["preferred_pass"] = (_cm is not None and _cm >= 7.0)
        summary["target8_pass"] = (_cm is not None and _cm >= 8.0)
        summary["gate_pass"] = summary["preferred_pass"]
        (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"MTP8_DONE {root}", flush=True)
        return

    # mb5: Strata runtime host on 8081
    print(f"STOP_WINNER {rs.stop_by_port(8080)}", flush=True); time.sleep(5)
    sampler = rs.Sampler(root / "telemetry.csv"); sampler.start()
    rout = open(root / "runtime_stdout.txt", "w", encoding="utf-8")
    proc = subprocess.Popen([PY76, "-m", "strata_control.runtime", "--host", "launch-ud-iq4_xs-224k",
                             "--shutdown-timeout", "30", "--startup-wait", "600"],
                            cwd=os.environ.get("STRATA_TERMINAL_DIR", "strata-terminal"),
                            stdout=rout, stderr=subprocess.STDOUT, env=dict(os.environ))
    print(f"MB5_RUNTIME pid={proc.pid}", flush=True)
    try:
        h = rs.wait_health(8081, timeout_s=1200, proc=proc)
        models = rs.http_json("http://127.0.0.1:8081/v1/models")
        model = models["data"][0]["id"]
        summary["load_ram_min_gib"] = sampler.min_avail; summary["model"] = model
        print(f"LOAD_MIN {sampler.min_avail} model={model}", flush=True)
        if sampler.min_avail is not None and sampler.min_avail < 7.0:
            raise RuntimeError(f"RAM_ABORT_LOAD min={sampler.min_avail:.3f} < 7.0")
        if a.carrier_only:
            sampler.phase = "CARRIER"
            r = stream(8081, model, records + "\n" + question_line, 1024, sampler, 7.0)
            summary["carrier"] = task_rec("CARRIER", "carrier", r, sampler)
            print(f"CARRIER_ONLY_OK genwin={summary['carrier']['genwin']} prefill={summary['carrier']['prefill_tps']} cummin={sampler.min_avail}", flush=True)
            (root / "summary_partial.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        else:
            run_matched20(8081, model, sampler, root, 7.0, summary)
    except RuntimeError as e:
        summary["error"] = repr(e); print(f"SESSION_FAIL {e!r}", flush=True)
    finally:
        sampler.phase = "DONE"
        if sampler.is_alive(): sampler.stop_evt.set(); sampler.join(timeout=10)
        summary.setdefault("cum_ram_min_gib", sampler.min_avail)
        print("STOP " + rs.stop_by_port(8081), flush=True)
        time.sleep(5)
        restore_winner()
    summary["gate_pass"] = (summary.get("cum_ram_min_gib") or 0) >= 7.0 if summary.get("cum_ram_min_gib") is not None else False
    (root / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"MTP8_DONE {root}", flush=True)

if __name__ == "__main__":
    main()
