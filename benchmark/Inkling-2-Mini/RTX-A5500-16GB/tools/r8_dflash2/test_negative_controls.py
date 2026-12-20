#!/usr/bin/env python3
"""Pre-maintenance negative controls for benchmark gate, DFlash2 benchmark gate, and watchdog.

CPU-only / read-only: uses mock HTTP servers, sandbox validators, synthetic leases and
dry-run watchdog execution. Production is never stopped or modified; no GPU engine is launched.
"""
import json, os, shutil, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

CAMP = r"<R8>"
DF2 = os.path.join(CAMP, "work", "r8_dflash2")
RC = os.path.join(CAMP, "work", "r8_correction")
NO_WINDOW = 0x08000000
OUT = {"started": time.strftime("%Y-%m-%dT%H:%M:%S")}

def run(cmd, timeout=180, env=None):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW, env=env)
    return r.returncode, r.stdout, r.stderr

def ps(cmd, timeout=120):
    return run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd], timeout=timeout)

def sha_file(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest().upper()

# ------------------------------------------------------------------ 1. existing correction tests
rc1, out1, err1 = run([sys.executable, os.path.join(RC, "test_correction.py")], timeout=60)
rc1b, out1b, err1b = run([sys.executable, os.path.join(RC, "integration_test_gate.py")], timeout=120)
OUT["bench_gate_original"] = {
    "unit_rc": rc1, "unit_out": out1.strip(), "unit_err": err1.strip()[-500:],
    "integration_rc": rc1b, "integration_out": out1b.strip(), "integration_err": err1b.strip()[-500:],
}
print("=== original fixed gate unit ===", rc1, out1.strip())
print("=== original fixed gate integration ===", rc1b, out1b.splitlines()[-2:] if out1b else err1b[-500:])

# ------------------------------------------------------------------ 2. bench_dflash2 pure gate rules + mock integration
sys.path.insert(0, DF2)
import bench_dflash2 as B
CFG = {"require_draft_active": True, "require_cache_reuse": True, "min_cache_reuse_tokens": 199000,
       "max_cached_prompt_new_tokens": 1024, "reasoning_dup_threshold": 0.5, "answer_dup_threshold": 0.5,
       "min_task_speedup": 1.05, "min_request_ratio": 1.0, "min_free_vram_mib": 256, "max_temp_c": 90,
       "min_avail_ram_gib": 4.0, "max_gpu_sample_errors": 5}
ok_cold = {"http": 200, "prompt_tokens": 200000, "finish_reason": "stop", "answer_chars": 100, "correct": True,
           "reasoning_dup_line_share": 0.1, "answer_dup_line_share": 0.0, "draft_n": 100,
           "engine_decode_tok_s": 100.0, "request_tok_s": 90.0}
ok_cached = {"http": 200, "cache_n": 199999, "prompt_n_new": 30, "finish_reason": "stop"}
ok_res = {"samples": 5, "gpu_samples": 5, "min_free_vram_mib": 800, "peak_used_vram_mib": 15000,
          "max_temp_c": 70, "min_avail_ram_gib": 30.0, "gpu_sample_errors": 0}
ok_base = {"engine_decode_tok_s": 90.0, "request_tok_s": 85.0}
cases = []
def expect(reasons, want):
    ok = (len(reasons) == 0) if want == "" else (want in reasons)
    cases.append((want, ok, reasons))

expect(B.evaluate_task(ok_cold, ok_cached, CFG, ok_base, ok_res, True), "")
r = B.evaluate_task({**ok_cold, "http": 500}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "http_500")
r = B.evaluate_task({**ok_cold, "prompt_tokens": 199995}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "prompt_tokens_not_200000")
r = B.evaluate_task({**ok_cold, "finish_reason": "length"}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "output_budget_exhausted")
r = B.evaluate_task({**ok_cold, "answer_chars": 0}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "empty_answer")
r = B.evaluate_task({**ok_cold, "correct": False}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "validator_fail")
r = B.evaluate_task({**ok_cold, "reasoning_dup_line_share": 0.581}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "reasoning_repetition")
r = B.evaluate_task({**ok_cold, "answer_dup_line_share": 0.75}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "answer_repetition")
r = B.evaluate_task({**ok_cold, "draft_n": 0}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "draft_not_active")
r = B.evaluate_task(ok_cold, {**ok_cached, "http": 500}, CFG, ok_base, ok_res, True); expect(r, "cached_http_500")
r = B.evaluate_task(ok_cold, {**ok_cached, "cache_n": 0}, CFG, ok_base, ok_res, True); expect(r, "cached_prefix_not_reused")
r = B.evaluate_task(ok_cold, {**ok_cached, "prompt_n_new": 1500}, CFG, ok_base, ok_res, True); expect(r, "cached_prompt_new_tokens_high")
r = B.evaluate_task(ok_cold, ok_cached, CFG, ok_base, {**ok_res, "min_free_vram_mib": 100}, True); expect(r, "resource_vram_headroom")
r = B.evaluate_task(ok_cold, ok_cached, CFG, ok_base, {**ok_res, "max_temp_c": 95}, True); expect(r, "resource_gpu_temperature")
r = B.evaluate_task(ok_cold, ok_cached, CFG, ok_base, {**ok_res, "min_avail_ram_gib": 2.0}, True); expect(r, "resource_host_ram")
r = B.evaluate_task(ok_cold, ok_cached, CFG, ok_base, ok_res, False); expect(r, "engine_unhealthy_after_task")
r = B.evaluate_task({**ok_cold, "engine_decode_tok_s": 90.0}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "speed_task_engine_below_gate")
r = B.evaluate_task({**ok_cold, "request_tok_s": 80.0}, ok_cached, CFG, ok_base, ok_res, True); expect(r, "speed_task_request_below_gate")
rule_ok = all(ok for _, ok, _ in cases)
OUT["dflash2_gate_rules"] = {"ok": rule_ok, "cases": len(cases),
                             "failures": [{"want": w, "reasons": r} for w, ok, r in cases if not ok]}
print("DFLASH2_GATE_RULES", "OK" if rule_ok else "FAIL", len(cases))

# mock integration tests for bench_dflash2
class MockState:
    mode = "pass"
    calls = []

def make_handler():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass
        def _send(self, obj, code=200):
            b = json.dumps(obj).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path.startswith("/health"):
                self._send({"status": "ok", "loaded": True, "model": "mock-model", "identity_verified": True, "max_context": 237568})
            elif self.path.startswith("/props"):
                self._send({"model_alias": "mock-model", "default_generation_settings": {"n_ctx": 237568}})
            else:
                self._send({}, 404)
        def do_POST(self):
            n = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(n).decode() or "{}")
            sid = str(req.get("session_id") or self.headers.get("x-session-id") or "")
            is_cached = any(m.get("role") == "assistant" for m in req.get("messages", []))
            MockState.calls.append({"sid": sid, "cached": is_cached, "mode": MockState.mode})
            mode = MockState.mode
            if mode == "length_repetition" and not is_cached:
                line = "Repeated reasoning line long enough to be counted in degeneracy detection.\n"
                resp = {"choices": [{"message": {"content": "", "reasoning_content": line * 6}, "finish_reason": "length"}],
                        "usage": {"prompt_tokens": 200000, "completion_tokens": 32768},
                        "timings": {"prompt_n": 200000, "prompt_ms": 0, "predicted_n": 32768, "predicted_ms": 400000,
                                    "cache_n": 0, "draft_n": 100, "draft_n_accepted": 40}}
            elif mode == "validator_fail" and not is_cached:
                resp = {"choices": [{"message": {"content": "WRONG_ANSWER", "reasoning_content": "short"}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 200000, "completion_tokens": 10},
                        "timings": {"prompt_n": 200000, "prompt_ms": 0, "predicted_n": 10, "predicted_ms": 100,
                                    "cache_n": 0, "draft_n": 10, "draft_n_accepted": 5}}
            elif mode == "speed_slow" and not is_cached:
                resp = {"choices": [{"message": {"content": "OK_ANSWER", "reasoning_content": "short"}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 200000, "completion_tokens": 100},
                        "timings": {"prompt_n": 200000, "prompt_ms": 0, "predicted_n": 100, "predicted_ms": 1000,
                                    "cache_n": 0, "draft_n": 100, "draft_n_accepted": 40}}
            elif is_cached:
                resp = {"choices": [{"message": {"content": "cached OK", "reasoning_content": ""}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 200030, "completion_tokens": 5,
                                  "prompt_tokens_details": {"cached_tokens": 199970}},
                        "timings": {"prompt_n": 30, "prompt_ms": 0, "predicted_n": 5, "predicted_ms": 50,
                                    "cache_n": 199970, "draft_n": 4, "draft_n_accepted": 2}}
            else:
                resp = {"choices": [{"message": {"content": "OK_ANSWER", "reasoning_content": "short"}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 200000, "completion_tokens": 100},
                        "timings": {"prompt_n": 200000, "prompt_ms": 0, "predicted_n": 100, "predicted_ms": 500,
                                    "cache_n": 0, "draft_n": 100, "draft_n_accepted": 60}}
            self._send(resp)
    return H

class ReuseHTTPServer(HTTPServer):
    allow_reuse_address = True

def mock_run(mode, label, baseline_dir=None, tasks="C8,SY8"):
    MockState.mode = mode; MockState.calls = []
    srv = ReuseHTTPServer(("127.0.0.1", 18098), make_handler())
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    try:
        td = tempfile.mkdtemp(prefix="df2mock-", dir=DF2)
        tasks_file = os.path.join(td, "tasks.json")
        val = "\ntxt=open('answer.txt',encoding='utf-8').read()\nassert 'OK' in txt\nprint('ok')\n"
        json.dump({"tasks": [{"id": "C8", "cat": "reasoning", "prompt": "p", "validator": val, "timeout_s": 30},
                             {"id": "SY8", "cat": "reasoning", "prompt": "p", "validator": val, "timeout_s": 30}]},
                  open(tasks_file, "w"))
        outdir = os.path.join(td, "out")
        cmd = [sys.executable, os.path.join(DF2, "bench_dflash2.py"), "--label", label, "--port", "18098",
               "--config", os.path.join(td, "mock.json"), "--tasks", tasks, "--tasks_file", tasks_file,
               "--out_dir", outdir, "--no_spawn", "--alias", "mock-model", "--ctx", "237568"]
        if baseline_dir:
            cmd += ["--baseline_dir", baseline_dir]
        rc, so, se = run(cmd, timeout=120)
        q = json.load(open(os.path.join(outdir, "qualification.json")))
        return {"rc": rc, "qualification": q, "stdout_tail": so.strip().splitlines()[-4:], "stderr_tail": se[-500:],
                "gpu_samples_exists": os.path.isfile(os.path.join(outdir, "gpu_samples.json")), "calls": list(MockState.calls)}
    finally:
        srv.shutdown(); srv.server_close()

# passing mock (two tasks cold+cached)
pass_res = mock_run("pass", "mock_pass")
q = pass_res["qualification"]
checks_pass = {
    "suite_complete": q.get("suite_complete") is True,
    "not_eliminated": q.get("eliminated") is False,
    "cold_2_correct": q.get("summary", {}).get("cold_correct_pass") == 2 and q.get("summary", {}).get("cold_total_tasks") == 2,
    "cached_2": q.get("summary", {}).get("cached_count") == 2,
    "exact_prompt_ok": q.get("summary", {}).get("all_prompts_exact_200k") is True,
    "no_baseline_qualified_false": q.get("qualified") is False,
    "gpu_samples_flushed": pass_res["gpu_samples_exists"],
    "calls_4": len(pass_res["calls"]) == 4,
}
print("MOCK_PASS", json.dumps(checks_pass))

# validator fail on first task -> eliminate immediately, skip cached + second task
vf_res = mock_run("validator_fail", "mock_vf")
qv = vf_res["qualification"]
checks_vf = {
    "eliminated": qv.get("eliminated") is True,
    "task_C8": qv.get("elimination_task") == "C8",
    "validator_fail_reason": "validator_fail" in (qv.get("elimination_reasons") or []),
    "tasks_completed_only_C8": qv.get("tasks_completed") == ["C8"],
    "no_cached_call": not any(c["cached"] for c in vf_res["calls"]),
    "only_1_call": len(vf_res["calls"]) == 1,
    "suite_complete_false": qv.get("suite_complete") is False,
    "partial_true": qv.get("partial") is True,
    "gpu_samples_flushed": vf_res["gpu_samples_exists"],
    "summary_flushed": isinstance(qv.get("summary"), dict),
}
print("MOCK_VALIDATOR_FAIL", json.dumps(checks_vf))

# length + repetition negative control -> eliminate, cached skipped
lr_res = mock_run("length_repetition", "mock_lr")
ql = lr_res["qualification"]
checks_lr = {
    "eliminated": ql.get("eliminated") is True,
    "task_C8": ql.get("elimination_task") == "C8",
    "length_reason": "output_budget_exhausted" in (ql.get("elimination_reasons") or []),
    "repetition_reason": "reasoning_repetition" in (ql.get("elimination_reasons") or []),
    "no_cached_call": not any(c["cached"] for c in lr_res["calls"]),
    "only_1_call": len(lr_res["calls"]) == 1,
    "suite_complete_false": ql.get("suite_complete") is False,
    "gpu_samples_flushed": lr_res["gpu_samples_exists"],
}
print("MOCK_LENGTH_REPETITION", json.dumps(checks_lr))

# speed gate negative control with synthetic baseline (candidate 100 tok/s vs baseline 200 tok/s)
base_td = tempfile.mkdtemp(prefix="df2base-", dir=DF2)
fake_bq = {"label": "fake_A", "requests": [
    {"name": "C8_cold", "task": "C8", "engine_decode_tok_s": 200.0, "request_tok_s": 190.0},
    {"name": "SY8_cold", "task": "SY8", "engine_decode_tok_s": 200.0, "request_tok_s": 190.0},
], "summary": {}}
json.dump(fake_bq, open(os.path.join(base_td, "qualification.json"), "w"))
sp_res = mock_run("speed_slow", "mock_speed", baseline_dir=base_td)
qs = sp_res["qualification"]
checks_speed = {
    "eliminated": qs.get("eliminated") is True,
    "reason_speed_task_engine_below_gate": "speed_task_engine_below_gate" in (qs.get("elimination_reasons") or []),
    "no_request_speed_failure": "speed_task_request_below_gate" not in (qs.get("elimination_reasons") or []),
    "stopped_after_first_call": len(sp_res["calls"]) == 1,
    "suite_complete_false": qs.get("suite_complete") is False,
    "qualified_false": qs.get("qualified") is False,
    "threshold_1_05": abs(qs.get("gates", {}).get("min_task_speedup", 0) - 1.05) < 1e-9,
}
print("MOCK_SPEED_GATE", json.dumps(checks_speed))

OUT["dflash2_bench_mock"] = {
    "pass": {"checks": checks_pass, "summary": q.get("summary")},
    "validator_fail": {"checks": checks_vf, "elimination_reasons": qv.get("elimination_reasons")},
    "length_repetition": {"checks": checks_lr, "elimination_reasons": ql.get("elimination_reasons")},
    "speed_gate": {"checks": checks_speed, "elimination_reasons": qs.get("elimination_reasons")},
}

# ------------------------------------------------------------------ 3. watchdog negative controls
ps_parse_cmd = "$e=$null; [System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$null,[ref]$e) | Out-Null; $e.Count" % os.path.join(DF2, "watchdog_restore.ps1")
rcp, outp, errp = ps(ps_parse_cmd, timeout=60)
ps_errors = int((outp.strip().splitlines() or ["-1"])[-1]) if rcp == 0 else -1
wd = os.path.join(DF2, "watchdog_restore.ps1")
scratch = os.path.join(DF2, "test_scratch")
if os.path.isdir(scratch):
    shutil.rmtree(scratch)
os.makedirs(scratch)

def wd_run(name, lease_obj, extra, lease_raw=None):
    d = os.path.join(scratch, name); os.makedirs(d)
    lp = os.path.join(d, "lease.json"); logp = os.path.join(d, "wd.log"); jp = os.path.join(d, "journal.jsonl")
    if lease_raw is not None:
        open(lp, "w", encoding="utf-8").write(lease_raw)
    else:
        json.dump(lease_obj, open(lp, "w", encoding="utf-8"))
    before = open(lp, "rb").read() if os.path.isfile(lp) else b""
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", wd,
           "-LeasePath", lp, "-LogPath", logp, "-JournalPath", jp, "-HealthTimeoutSec", "3"] + extra
    rc, so, se = run(cmd, timeout=120)
    after = open(lp, "rb").read() if os.path.isfile(lp) else b""
    try:
        lease_after = json.loads(after.decode("utf-8")) if after else None
    except Exception:
        lease_after = after.decode("utf-8", "replace")
    return {"rc": rc, "stdout": so[-500:], "stderr": se[-500:],
            "log": open(logp, encoding="utf-8", errors="replace").read() if os.path.isfile(logp) else "",
            "journal": open(jp, encoding="utf-8", errors="replace").read() if os.path.isfile(jp) else "",
            "lease_unchanged": before == after,
            "lease_after": lease_after}

expired = {"armed": True, "expires_epoch": int(time.time()) - 120, "note": "negative-control expired lease"}
# 3a healthy production + expired + DryRun -> ALREADY_HEALTHY, exit 0, lease unchanged
a = wd_run("healthy_dryrun", expired, ["-DryRun"])
chk_a = {"rc0": a["rc"] == 0, "already_healthy": "ALREADY_HEALTHY" in a["log"],
         "journal": "watchdog_already_healthy" in a["journal"], "lease_unchanged": a["lease_unchanged"]}
print("WATCHDOG_HEALTHY_DRYRUN", json.dumps(chk_a))
# 3b unreachable health + expired + DryRun -> would restore, exit 0, lease unchanged
b = wd_run("unreachable_dryrun", expired, ["-DryRun", "-HealthUrl", "http://127.0.0.1:1/health"])
chk_b = {"rc0": b["rc"] == 0, "would_restore": "DRYRUN would stop candidate processes" in b["log"],
         "journal": "watchdog_dryrun_would_restore" in b["journal"], "lease_unchanged": b["lease_unchanged"]}
print("WATCHDOG_UNREACHABLE_DRYRUN", json.dumps(chk_b))
# 3c non-DryRun fake missing task -> restore fails, exit 1, lease remains armed true, no health claim
c = wd_run("fake_task_fail", expired, ["-HealthUrl", "http://127.0.0.1:1/health",
                                       "-TaskPath", "\\R8DF2_NegativeControl\\", "-TaskName", "NoSuchTask"])
chk_c = {"rc1": c["rc"] == 1, "lease_armed_after": c["lease_after"].get("armed") is True,
         "lease_not_claimed_restored": c["lease_after"].get("restored_by_watchdog") in (None, False),
         "log_restore_failed": "RESTORE_FAILED" in c["log"],
         "journal_failed": "watchdog_restore_failed" in c["journal"] and "task_not_found" in c["journal"]}
print("WATCHDOG_FAKE_TASK_FAIL", json.dumps(chk_c))
# 3d malformed lease ignored
d = wd_run("malformed", None, ["-DryRun"], lease_raw="{not json")
chk_d = {"rc0": d["rc"] == 0, "log_unreadable": "LEASE_UNREADABLE" in d["log"], "lease_unchanged": d["lease_unchanged"]}
print("WATCHDOG_MALFORMED", json.dumps(chk_d))
# 3e disarmed lease ignored
e = wd_run("disarmed", {"armed": False, "expires_epoch": 0}, ["-DryRun"])
chk_e = {"rc0": e["rc"] == 0, "no_log": e["log"] == "", "lease_unchanged": e["lease_unchanged"]}
print("WATCHDOG_DISARMED", json.dumps(chk_e))

wd_ok = ps_errors == 0 and all(all(v for k, v in chk.items()) for chk in [chk_a, chk_b, chk_c, chk_d, chk_e])
OUT["watchdog_negative_controls"] = {
    "parser_errors": ps_errors,
    "healthy_dryrun": {"checks": chk_a},
    "unreachable_dryrun": {"checks": chk_b},
    "fake_task_fail": {"checks": chk_c, "lease_after": c["lease_after"], "log": c["log"].strip(), "journal": c["journal"].strip()},
    "malformed": {"checks": chk_d},
    "disarmed": {"checks": chk_e},
}
OUT["all_ok"] = bool(rc1 == 0 and rc1b == 0 and rule_ok and all(checks_pass.values()) and
                     all(checks_vf.values()) and all(checks_lr.values()) and all(checks_speed.values()) and wd_ok)
OUT["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
json.dump(OUT, open(os.path.join(DF2, "negative_controls_report.json"), "w", encoding="utf-8"), indent=1)
open(os.path.join(DF2, "negative_controls_output.txt"), "w", encoding="utf-8").write(
    json.dumps(OUT, indent=1) + "\n")
print("ALL_NEGATIVE_CONTROLS", "PASS" if OUT["all_ok"] else "FAIL", "watchdog_parser_errors", ps_errors)
sys.exit(0 if OUT["all_ok"] else 1)
