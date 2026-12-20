#!/usr/bin/env python3
"""CPU-only mock-server integration test for bench_r8_gate.py (no GPU engine, production untouched)."""
import json, os, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
state = {"calls": []}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = json.dumps({"model_alias": "mock-model", "default_generation_settings": {"n_ctx": 262144}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(n).decode() or "{}")
        content = (req.get("messages") or [{}])[0].get("content", "")
        is_cached = any(m.get("role") == "assistant" for m in req.get("messages", []))
        state["calls"].append({"cached": is_cached, "has_task2": "TASK2" in content})
        if "TASK2" in content:
            long_line = "This is a repeated reasoning line that makes the degeneration detector flag the output.\n"
            resp = {"choices": [{"message": {"content": "", "reasoning_content": long_line * 6}, "finish_reason": "length"}],
                    "usage": {"prompt_tokens": 200000, "completion_tokens": 32768},
                    "timings": {"prompt_n": 200000, "prompt_ms": 300000, "predicted_n": 32768, "predicted_ms": 1000000,
                                "cache_n": 0, "prompt_per_second": 667.0}}
        elif is_cached:
            resp = {"choices": [{"message": {"content": "cached ok", "reasoning_content": ""}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 200010, "completion_tokens": 2, "prompt_tokens_details": {"cached_tokens": 200000}},
                    "timings": {"prompt_n": 10, "prompt_ms": 300, "predicted_n": 2, "predicted_ms": 50,
                                "cache_n": 200000, "prompt_per_second": 33.0}}
        else:
            resp = {"choices": [{"message": {"content": "good answer", "reasoning_content": "short"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 200000, "completion_tokens": 5},
                    "timings": {"prompt_n": 200000, "prompt_ms": 300000, "predicted_n": 5, "predicted_ms": 200,
                                "cache_n": 0, "prompt_per_second": 667.0}}
        body = json.dumps(resp).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

def main():
    srv = HTTPServer(("127.0.0.1", 18098), H)
    th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
    with tempfile.TemporaryDirectory() as td:
        prom = os.path.join(td, "prompts"); os.makedirs(prom)
        for tid, txt in [("X1", "TASK1 prompt"), ("X2", "TASK2 prompt"), ("X3", "TASK3 prompt")]:
            open(os.path.join(prom, "p_" + tid + ".txt"), "w").write(txt)
        tasks = {"tasks": [{"id": tid, "cat": "reasoning", "prompt": f"TASK{i+1} prompt",
                            "validator": "\ntxt = open('answer.txt', encoding='utf-8').read()\nassert txt.strip()\nprint('ok')\n",
                            "timeout_s": 30}
                           for i, tid in enumerate(["X1", "X2", "X3"])]}
        tf = os.path.join(td, "tasks.json"); json.dump(tasks, open(tf, "w"))
        out = os.path.join(td, "out")
        cmd = [sys.executable, os.path.join(HERE, "bench_r8_gate.py"), "--label", "mock_gate", "--port", "18098",
               "--tasks", "X1,X2,X3", "--tasks_file", tf, "--prompts_dir", prom, "--prompt_prefix", "p_",
               "--exp_dir", out, "--model", "mock-model"]
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        q = json.load(open(os.path.join(out, "qualification.json")))
        checks = {
            "exit_zero": r.returncode == 0,
            "eliminated": q.get("eliminated") is True,
            "elimination_task_X2": q.get("elimination_task") == "X2",
            "reasons_has_length": "output_budget_exhausted" in (q.get("elimination_reasons") or []),
            "reasons_has_repetition": "reasoning_repetition" in (q.get("elimination_reasons") or []),
            "tasks_completed_X1_X2": q.get("tasks_completed") == ["X1", "X2"],
            "X3_skipped": not any(x.get("task") == "X3" for x in q.get("requests", [])),
            "X2_cached_skipped": not any(x.get("name") == "X2_cached" for x in q.get("requests", [])),
            "X1_cached_present": any(x.get("name") == "X1_cached" for x in q.get("requests", [])),
            "suite_complete_false": q.get("suite_complete") is False,
            "summary_flushed": isinstance(q.get("summary"), dict) and q["summary"].get("correct_cold_count") == 1,
            "gpu_samples_flushed": os.path.isfile(os.path.join(out, "gpu_samples.json")),
            "mock_calls": len(state["calls"]),
        }
        print(json.dumps(checks, indent=1))
        if not all(v is True for k, v in checks.items() if k != "mock_calls" and (k == "exit_zero" or isinstance(v, bool))):
            print("SUMMARY", json.dumps(q.get("summary"), indent=1))
            print("REQUESTS", [(x.get("name"), x.get("http"), x.get("correct"), x.get("validator")) for x in q.get("requests", [])])
            print("STDERR", r.stderr[-500:])
            raise SystemExit(1)
        print("GATE_INTEGRATION_OK elapsed_s", round(time.time() - t0, 2))

if __name__ == "__main__":
    main()
