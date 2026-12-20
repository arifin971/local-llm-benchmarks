#!/usr/bin/env python3
"""R8 correction: exact-200K benchmark runner with fail-safe automatic elimination.

Derived from work/r8/bench_r8.py (historical evidence untouched). Fixes the R8 defects:
  * indispensable mandatory-gate failures (validator fail, 32,768-token budget exhaustion,
    empty answer, HTTP/error, repetition threshold) now eliminate the candidate immediately
    and skip remaining tasks/cached continuation instead of burning hours;
  * partial qualification.json, summary, GPU samples and disk counters are flushed atomically
    after every task and in finally on exceptions/signals, never losing partial evidence;
  * suite_complete / eliminated / elimination_reasons are explicit so a partial run can never
    be reported as a complete suite.
No GPU maintenance window is authorized by this script; it only runs when explicitly invoked.
"""
import argparse, json, os, re, subprocess, sys, threading, time, urllib.request, urllib.error, hashlib
import psutil

CAMP = r"<R8>"
R8 = os.path.join(CAMP, "work", "r8")
OUTROOT = os.path.join(CAMP, "evidence", "r8")
NO_WINDOW = 0x08000000


def http(port, path, body=None, timeout=3600):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            try:
                return r.status, json.loads(raw)
            except Exception:
                return r.status, {"_raw": raw[:2000].decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"_err": repr(e)[:300]}


def gpu():
    try:
        out = subprocess.run([
            "nvidia-smi",
            "--query-gpu=memory.total,memory.used,memory.free,temperature.gpu,clocks.sm,clocks.mem,power.draw,utilization.gpu,clocks_throttle_reasons.active,pcie.link.gen.current,pcie.link.width.current",
            "--format=csv,noheader,nounits"], capture_output=True, text=True, creationflags=NO_WINDOW, timeout=15).stdout.strip()
        parts = [x.strip() for x in out.split(",")]
        total, used, free, temp, sm, mem, power, util, thr = parts[:9]
        s = {"t": round(time.time(), 2), "total_mib": int(total), "used_mib": int(used), "free_mib": int(free),
             "temp_c": int(temp), "sm_mhz": int(sm), "mem_mhz": int(mem),
             "power_w": None if power.startswith("[") else float(power), "util_pct": int(util)}
        try:
            s["throttle_bits"] = int(thr, 16); s["throttle_non_idle"] = int(thr, 16) & ~1
        except Exception:
            pass
        if len(parts) >= 11:
            try:
                s["pcie_gen"] = int(float(parts[9])); s["pcie_width"] = int(float(parts[10]))
            except Exception:
                pass
        return s
    except Exception as e:
        return {"t": round(time.time(), 2), "error": repr(e)[:120]}


def p95(vals):
    if not vals:
        return None
    s = sorted(vals)
    return s[min(len(s) - 1, max(0, int(round(0.95 * (len(s) - 1)))))]


def med(vals):
    s = sorted(v for v in vals if v is not None)
    return s[len(s) // 2] if s else None


def degeneracy(text):
    if not text:
        return 0.0, 0
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) >= 24]
    if not lines:
        return 0.0, 0
    seen = {}
    for ln in lines:
        seen[ln] = seen.get(ln, 0) + 1
    return round(sum(v for v in seen.values() if v > 1) / float(len(lines)), 4), len(lines)


def evaluate_elimination(cold, cached, cfg):
    """Pure mandatory-gate check (unit-testable without GPU/HTTP).

    Returns a list of elimination reasons; empty list means the task passed every configured gate.
    A candidate is eliminated on the first task with any reason when auto-elimination is enabled.
    """
    reasons = []
    http = cold.get("http")
    if http != 200:
        reasons.append("http_%s" % http)
    if cold.get("finish_reason") == "length":
        reasons.append("output_budget_exhausted")
    if not cold.get("answer_chars"):
        reasons.append("empty_answer")
    if cold.get("correct") is False:
        reasons.append("validator_fail")
    if cfg.get("eliminate_repetition", True):
        if (cold.get("reasoning_dup_line_share") or 0.0) > cfg.get("reasoning_dup_threshold", 0.5):
            reasons.append("reasoning_repetition")
        if (cold.get("answer_dup_line_share") or 0.0) > cfg.get("answer_dup_threshold", 0.5):
            reasons.append("answer_repetition")
    if cached is not None:
        if cached.get("http") != 200:
            reasons.append("cached_http_%s" % cached.get("http"))
        elif cfg.get("require_cache_reuse", True):
            cached_n = cached.get("cached_n")
            if cached_n is None:
                cached_n = cached.get("cached_tokens_usage") or 0
            prompt_n = cached.get("prompt_n")
            if cached_n < 199000 or (prompt_n is not None and prompt_n > 400):
                reasons.append("cached_prefix_not_reused")
    return reasons


def count_tokens_local(text):
    try:
        sys.path.insert(0, os.path.join(R8, "tools", "pydeps_tok"))
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        from tokenizers import Tokenizer
        path = os.path.join(R8, "tokenizer", "tokenizer.json")
        if not hasattr(count_tokens_local, "_tok"):
            count_tokens_local._tok = Tokenizer.from_file(path).compile()
        return len(count_tokens_local._tok.encode(text or "").ids)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--port", type=int, default=18093)
    ap.add_argument("--model", default="auto")
    ap.add_argument("--tasks", required=True, help="comma task ids")
    ap.add_argument("--tasks_file", default=os.path.join(CAMP, "work", "tasks_200k8_ink.json"))
    ap.add_argument("--prompts_dir", default=os.path.join(R8, "prompts"))
    ap.add_argument("--prompt_prefix", default="prompt_qwen4_")
    ap.add_argument("--effort", default="xhigh")
    ap.add_argument("--budget", type=int, default=32768)
    ap.add_argument("--system", default=None)
    ap.add_argument("--cached_prompt", default="In one short sentence, confirm the main conclusion.")
    ap.add_argument("--exp_dir", default=None)
    ap.add_argument("--no_cached", action="store_true")
    ap.add_argument("--no_grade", action="store_true")
    ap.add_argument("--session_prefix", default="")
    ap.add_argument("--no-auto-eliminate", action="store_true",
                    help="disable automatic candidate elimination (not recommended; prior R8 behavior)")
    ap.add_argument("--no-eliminate-repetition", action="store_true",
                    help="do not eliminate on repetition share threshold")
    ap.add_argument("--reasoning-dup-threshold", type=float, default=0.5)
    ap.add_argument("--answer-dup-threshold", type=float, default=0.5)
    ap.add_argument("--no-require-cache-reuse", action="store_true",
                    help="do not eliminate when cached continuation fails to reuse ~200k prefix")
    a = ap.parse_args()
    elim_cfg = {
        "auto": not a.no_auto_eliminate,
        "eliminate_repetition": not a.no_eliminate_repetition,
        "reasoning_dup_threshold": a.reasoning_dup_threshold,
        "answer_dup_threshold": a.answer_dup_threshold,
        "require_cache_reuse": not a.no_require_cache_reuse,
    }
    exp = a.exp_dir or os.path.join(OUTROOT, a.label)
    rundir = exp
    os.makedirs(rundir, exist_ok=True)
    sys.path.insert(0, os.path.join(CAMP, "work"))
    import bench2
    spec = json.load(open(a.tasks_file, encoding="utf-8"))
    tasks_all = {t["id"]: t for t in spec["tasks"]}
    # optional fresh task definitions in separate file
    extra_file = os.path.join(R8, "tasks_r8_extra.json")
    if os.path.exists(extra_file):
        try:
            for t in json.load(open(extra_file, encoding="utf-8"))["tasks"]:
                tasks_all.setdefault(t["id"], t)
        except Exception:
            pass

    requested_tasks = [t.strip() for t in a.tasks.split(",") if t.strip()]
    result = {"label": a.label, "port": a.port, "model": a.model, "effort": a.effort,
              "budget": a.budget, "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "requests": [], "failures": [],
              "tasks_requested": requested_tasks, "tasks_completed": [],
              "eliminated": False, "elimination_task": None, "elimination_reasons": [],
              "suite_complete": False, "partial": True, "elimination_policy": elim_cfg}
    samples = []
    stop = threading.Event()
    disk0 = None
    try:
        dc = psutil.disk_io_counters()
        disk0 = {"read_bytes": dc.read_bytes, "write_bytes": dc.write_bytes, "t0": time.time()}
    except Exception:
        pass

    def sampler():
        while not stop.is_set():
            s = gpu()
            try:
                vm = psutil.virtual_memory()
                sm = psutil.swap_memory()
                s["avail_ram_gib"] = round(vm.available / (1024 ** 3), 2)
                s["pagefile_pct"] = sm.percent
                s["pagefile_used_mib"] = round(sm.used / (1024 ** 2), 1)
                dc = psutil.disk_io_counters()
                s["disk_read_mb"] = round(dc.read_bytes / 1e6, 1)
                s["disk_write_mb"] = round(dc.write_bytes / 1e6, 1)
            except Exception:
                pass
            samples.append(s)
            time.sleep(1.0)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    def flush_progress():
        """Flush partial evidence atomically after every task and in finally/signal paths."""
        try:
            dc = psutil.disk_io_counters()
            if disk0 and dc:
                result["disk_during"] = {"read_mb": round((dc.read_bytes - disk0["read_bytes"]) / 1e6, 1),
                                         "write_mb": round((dc.write_bytes - disk0["write_bytes"]) / 1e6, 1),
                                         "elapsed_s": round(time.time() - disk0["t0"], 1)}
            ok_s = [s for s in samples if s.get("free_mib") is not None]
            frees = [s["free_mib"] for s in ok_s]
            temps = [s["temp_c"] for s in ok_s]
            rams = [s["avail_ram_gib"] for s in samples if s.get("avail_ram_gib") is not None]
            pf = [s.get("pagefile_pct") for s in samples if s.get("pagefile_pct") is not None]
            result["gpu_summary"] = {
                "samples": len(ok_s),
                "min_free_vram_mib": min(frees) if frees else None,
                "peak_used_vram_mib": max((s["used_mib"] for s in ok_s), default=None),
                "max_temp_c": max(temps) if temps else None,
                "p95_temp_c": p95(temps),
                "mean_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
                "min_avail_ram_gib": min(rams) if rams else None,
                "max_pagefile_pct": max([x for x in pf if x is not None], default=None),
                "max_sm_mhz": max((s["sm_mhz"] for s in ok_s), default=None),
                "max_mem_mhz": max((s["mem_mhz"] for s in ok_s), default=None),
                "peak_power_w": max((s["power_w"] for s in ok_s if s.get("power_w")), default=None),
                "throttle_non_idle_bits_seen": sorted(set(s.get("throttle_non_idle", 0) for s in ok_s)),
                "pcie_gen_seen": sorted(set(s.get("pcie_gen") for s in ok_s if "pcie_gen" in s)),
                "pcie_width_seen": sorted(set(s.get("pcie_width") for s in ok_s if "pcie_width" in s)),
            }
            colds = [r for r in result["requests"] if r["name"].endswith("_cold") and r.get("http") == 200]
            cached = [r for r in result["requests"] if r["name"].endswith("_cached") and r.get("http") == 200]
            graded = [r for r in colds if "correct" in r]
            correct_n = sum(1 for r in graded if r.get("correct"))
            result["summary"] = {
                "cold_count": len(colds), "cached_count": len(cached),
                "cold_all_http200": len(colds) == len(result["tasks_completed"]),
                "all_prompts_exact_200k_usage": all(r.get("prompt_tokens") == 200000 for r in colds) if colds else False,
                "cold_prompt_tokens": [r.get("prompt_tokens") for r in colds],
                "cold_engine_median_tok_s": med([r.get("engine_decode_tok_s") for r in colds]),
                "cold_request_median_tok_s": med([r.get("request_tok_s") for r in colds]),
                "cold_ttft_median_s": med([r.get("ttft_s") for r in colds]),
                "cold_prefill_median_tok_s": med([(r.get("prompt_n") / (r.get("prompt_ms") / 1000.0)) if r.get("prompt_n") and r.get("prompt_ms") else None for r in colds]),
                "cold_completion_median": med([r.get("completion_tokens") for r in colds]),
                "draft_n_total": sum((r.get("draft_n") or 0) for r in colds + cached),
                "draft_accepted_total": sum((r.get("draft_n_accepted") or 0) for r in colds + cached),
                "cached_ttft_median_s": med([r.get("ttft_s") for r in cached]),
                "cached_request_median_tok_s": med([r.get("request_tok_s") for r in cached]),
                "cached_cached_tokens_median": med([r.get("cached_tokens_usage") if r.get("cached_tokens_usage") is not None else r.get("cached_n") for r in cached]),
                "graded_cold_count": len(graded), "correct_cold_count": correct_n,
                "cold_correct": ["%s=%s" % (r["task"], r.get("correct")) for r in graded],
                "empty_answer_count": sum(1 for r in colds if not r.get("answer_chars")),
                "truncated_length_count": sum(1 for r in colds if r.get("finish_reason") == "length"),
                "max_answer_dup_line_share": max([r.get("answer_dup_line_share") or 0 for r in colds] or [0]),
                "max_reasoning_dup_line_share": max([r.get("reasoning_dup_line_share") or 0 for r in colds] or [0]),
                "computed_on_partial_or_complete_flush": True,
            }
            result["suite_complete"] = bool(set(requested_tasks) <= set(result["tasks_completed"]) and not result["eliminated"])
            result["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            qpath = os.path.join(rundir, "qualification.json")
            tmp = qpath + ".tmp"
            json.dump(result, open(tmp, "w", encoding="utf-8"), indent=1)
            os.replace(tmp, qpath)
            json.dump(list(samples), open(os.path.join(rundir, "gpu_samples.json"), "w", encoding="utf-8"), indent=1)
        except Exception as exc:
            print("flush_progress error:", repr(exc), flush=True)

    try:
        st, prop = http(a.port, "/props", timeout=10)
        result["server_props_keys"] = list(prop.keys())[:30] if isinstance(prop, dict) else []
        result["server_props_alias"] = prop.get("model_alias") if isinstance(prop, dict) else None
        if a.model == "auto" and isinstance(prop, dict) and prop.get("model_alias"):
            a.model = prop["model_alias"]
        result["model"] = a.model
        result["server_n_ctx"] = (prop.get("default_generation_settings") or {}).get("n_ctx") if isinstance(prop, dict) else None
        result["chat_template_caps"] = prop.get("chat_template_caps") if isinstance(prop, dict) else None
        for idx, tid in enumerate(a.tasks.split(","), 1):
            tid = tid.strip()
            if not tid:
                continue
            task = dict(tasks_all[tid])
            ppath = os.path.join(a.prompts_dir, a.prompt_prefix + tid + ".txt")
            if os.path.exists(ppath):
                prompt = open(ppath, encoding="utf-8").read()
            else:
                prompt = task["prompt"]
            task["_prompt"] = prompt
            sess = "%s%s-%s" % (a.session_prefix, a.label, tid)

            def ask(name, messages):
                body = {"model": a.model, "messages": messages, "max_tokens": a.budget,
                        "temperature": 0, "reasoning_effort": a.effort, "stream": False}
                t1 = time.time()
                code, resp = http(a.port, "/v1/chat/completions", body, timeout=5400)
                wall = time.time() - t1
                rec = {"name": name, "task": tid, "http": code, "wall_s": round(wall, 2),
                       "sent_prompt_chars": sum(len(str(m.get("content", ""))) for m in messages)}
                if code == 200 and isinstance(resp, dict):
                    tim = resp.get("timings") or {}
                    usage = resp.get("usage") or {}
                    ch = (resp.get("choices") or [{}])[0]
                    msg = ch.get("message") or {}
                    content = msg.get("content") or ""
                    reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
                    det = usage.get("completion_tokens_details") or {}
                    pd = usage.get("prompt_tokens_details") or {}
                    comp = usage.get("completion_tokens")
                    pn = usage.get("prompt_tokens")
                    prompt_ms = tim.get("prompt_ms")
                    pred_ms = tim.get("predicted_ms")
                    pred_n = tim.get("predicted_n")
                    ttft = (prompt_ms / 1000.0) if prompt_ms is not None else None
                    gen_s = wall - (ttft or 0.0)
                    rec.update({
                        "prompt_tokens": pn, "completion_tokens": comp,
                        "reasoning_tokens_usage": det.get("reasoning_tokens"),
                        "cached_tokens_usage": pd.get("cached_tokens"),
                        "finish_reason": ch.get("finish_reason"),
                        "ttft_s": round(ttft, 3) if ttft is not None else None,
                        "wall_s": round(wall, 2),
                        "gen_s_after_ttft": round(gen_s, 2),
                        "request_tok_s": round(comp / gen_s, 2) if (comp and gen_s and gen_s > 0) else None,
                        "timings": tim,
                        "prompt_n": tim.get("prompt_n"), "prompt_ms": prompt_ms,
                        "cached_n": tim.get("cache_n", tim.get("cached_n")),
                        "predicted_n": pred_n, "predicted_ms": pred_ms,
                        "engine_decode_tok_s": round(pred_n / (pred_ms / 1000.0), 2) if (pred_n and pred_ms and pred_ms > 0) else None,
                        "draft_n": tim.get("draft_n"), "draft_n_accepted": tim.get("draft_n_accepted"),
                        "draft_accept_pct": round(100.0 * tim.get("draft_n_accepted", 0) / tim.get("draft_n"), 1) if tim.get("draft_n") else None,
                        "reasoning_chars": len(reasoning), "answer_chars": len(content),
                        "reasoning_dup_line_share": degeneracy(reasoning)[0],
                        "answer_dup_line_share": degeneracy(content)[0],
                        "reasoning_tokens_tokenizer": count_tokens_local(reasoning),
                        "answer_tokens_tokenizer": count_tokens_local(content),
                        "tool_calls": msg.get("tool_calls"),
                    })
                    open(os.path.join(rundir, name + "_answer.txt"), "w", encoding="utf-8").write(content)
                    open(os.path.join(rundir, name + "_reasoning.txt"), "w", encoding="utf-8").write(reasoning)
                    json.dump(resp, open(os.path.join(rundir, name + "_response.json"), "w", encoding="utf-8"), indent=1)
                    rec["_content"] = content
                    rec["_reasoning"] = reasoning
                else:
                    rec["error"] = json.dumps(resp)[:1500]
                    result["failures"].append(name + ":http%s" % code)
                result["requests"].append(rec)
                return rec

            messages = []
            if a.system:
                messages.append({"role": "system", "content": a.system})
            messages.append({"role": "user", "content": prompt})
            cold = ask(tid + "_cold", messages)
            content = cold.pop("_content", "") if cold.get("http") == 200 else ""
            reasoning = cold.pop("_reasoning", "") if cold.get("http") == 200 else ""
            if cold.get("http") == 200 and not a.no_grade:
                v = bench2.run_validator(task, bench2.extract(task, content), rundir, idx)
                cold["correct"] = bool(v.get("pass"))
                cold["validator"] = v
                if not cold["correct"]:
                    result["failures"].append(tid + "_wrong")
            cold_elim = evaluate_elimination(cold, None, elim_cfg) if elim_cfg.get("auto") else []
            # matched cached continuation: include assistant reasoning_content so the Qwen4
            # chat template reconstructs the exact previous turn and the slot prefix is reused
            # without any recurrent-state rollback/replay. Skipped when the cold task already eliminated.
            cached = None
            if not cold_elim and cold.get("http") == 200 and not a.no_cached:
                am = {"role": "assistant", "content": content or "."}
                if reasoning:
                    am["reasoning_content"] = reasoning
                msgs_c = messages + [am, {"role": "user", "content": a.cached_prompt}]
                cached = ask(tid + "_cached", msgs_c)
                cached.pop("_content", None)
                cached.pop("_reasoning", None)
            elim_reasons = list(cold_elim)
            if not elim_reasons and elim_cfg.get("auto"):
                elim_reasons = evaluate_elimination(cold, cached, elim_cfg)
            result["tasks_completed"].append(tid)
            if elim_reasons:
                result["eliminated"] = True
                result["elimination_task"] = tid
                result["elimination_reasons"] = elim_reasons
                result["failures"].append(tid + ":eliminated:" + ",".join(elim_reasons))
                print(json.dumps({"label": a.label, "task": tid, "eliminated": True, "reasons": elim_reasons,
                                  "skipping_remaining": [t for t in requested_tasks if t not in result["tasks_completed"]]}, ensure_ascii=False), flush=True)
            flush_progress()
            print(json.dumps({"label": a.label, "task": tid, "http": cold.get("http"),
                              "prompt_tokens": cold.get("prompt_tokens"), "timings": cold.get("timings"),
                              "ttft": cold.get("ttft_s"), "wall": cold.get("wall_s"),
                              "req_tps": cold.get("request_tok_s"), "eng_tps": cold.get("engine_decode_tok_s"),
                              "comp": cold.get("completion_tokens"), "finish": cold.get("finish_reason"),
                              "draft": [cold.get("draft_n"), cold.get("draft_n_accepted")],
                              "correct": cold.get("correct")}, ensure_ascii=False), flush=True)
            if result["eliminated"]:
                break
    except BaseException as exc:
        result["interrupted"] = True
        result["exception"] = repr(exc)[:500]
        raise
    finally:
        stop.set()
        th.join(timeout=5)
        flush_progress()
        try:
            dc = psutil.disk_io_counters()
            if disk0:
                result["disk_during"] = {"read_mb": round((dc.read_bytes - disk0["read_bytes"]) / 1e6, 1),
                                         "write_mb": round((dc.write_bytes - disk0["write_bytes"]) / 1e6, 1),
                                         "elapsed_s": round(time.time() - disk0["t0"], 1)}
        except Exception:
            pass

    ok_s = [s for s in samples if s.get("free_mib") is not None]
    frees = [s["free_mib"] for s in ok_s]
    temps = [s["temp_c"] for s in ok_s]
    rams = [s["avail_ram_gib"] for s in samples if s.get("avail_ram_gib") is not None]
    pf = [s.get("pagefile_pct") for s in samples if s.get("pagefile_pct") is not None]
    colds = [r for r in result["requests"] if r["name"].endswith("_cold") and r.get("http") == 200]
    cached = [r for r in result["requests"] if r["name"].endswith("_cached") and r.get("http") == 200]
    graded = [r for r in colds if "correct" in r]
    total_scored_wall = sum(r.get("wall_s", 0) for r in result["requests"] if r.get("name", "").endswith("_cold") or r.get("name", "").endswith("_cached"))
    correct_n = sum(1 for r in graded if r.get("correct"))
    result["summary"] = {
        "cold_count": len(colds), "cached_count": len(cached),
        "cold_all_http200": len(colds) == len([t for t in a.tasks.split(",") if t.strip()]),
        "all_prompts_exact_200k_usage": all(r.get("prompt_tokens") == 200000 for r in colds) if colds else False,
        "cold_prompt_tokens": [r.get("prompt_tokens") for r in colds],
        "cold_engine_median_tok_s": med([r.get("engine_decode_tok_s") for r in colds]),
        "cold_request_median_tok_s": med([r.get("request_tok_s") for r in colds]),
        "cold_ttft_median_s": med([r.get("ttft_s") for r in colds]),
        "cold_prefill_median_tok_s": med([(r.get("prompt_n") / (r.get("prompt_ms") / 1000.0)) if r.get("prompt_n") and r.get("prompt_ms") else None for r in colds]),
        "cold_completion_median": med([r.get("completion_tokens") for r in colds]),
        "cold_reasoning_tokens_usage_median": med([r.get("reasoning_tokens_usage") for r in colds]),
        "cold_reasoning_tokens_tok_median": med([r.get("reasoning_tokens_tokenizer") for r in colds]),
        "cold_answer_tokens_tok_median": med([r.get("answer_tokens_tokenizer") for r in colds]),
        "draft_n_total": sum((r.get("draft_n") or 0) for r in colds + cached),
        "draft_accepted_total": sum((r.get("draft_n_accepted") or 0) for r in colds + cached),
        "draft_accept_pct_overall": round(100.0 * sum((r.get("draft_n_accepted") or 0) for r in colds + cached) / sum((r.get("draft_n") or 0) for r in colds + cached), 2) if sum((r.get("draft_n") or 0) for r in colds + cached) else None,
        "cold_draft_accept_pct_median": med([r.get("draft_accept_pct") for r in colds]),
        "cached_ttft_median_s": med([r.get("ttft_s") for r in cached]),
        "cached_request_median_tok_s": med([r.get("request_tok_s") for r in cached]),
        "cached_cached_tokens_median": med([r.get("cached_tokens_usage") if r.get("cached_tokens_usage") is not None else r.get("cached_n") for r in cached]),
        "graded_cold_count": len(graded), "correct_cold_count": correct_n,
        "cold_correct": ["%s=%s" % (r["task"], r.get("correct")) for r in graded],
        "correct_tasks_per_hour_cold_wall": round(correct_n / (sum(r.get("wall_s", 0) for r in colds) / 3600.0), 2) if colds else None,
        "empty_answer_count": sum(1 for r in colds if not r.get("answer_chars")),
        "truncated_length_count": sum(1 for r in colds if r.get("finish_reason") == "length"),
        "max_answer_dup_line_share": max([r.get("answer_dup_line_share") or 0 for r in colds] or [0]),
        "max_reasoning_dup_line_share": max([r.get("reasoning_dup_line_share") or 0 for r in colds] or [0]),
    }
    result["gpu_summary"] = {
        "samples": len(ok_s),
        "min_free_vram_mib": min(frees) if frees else None,
        "peak_used_vram_mib": max((s["used_mib"] for s in ok_s), default=None),
        "max_temp_c": max(temps) if temps else None,
        "p95_temp_c": p95(temps),
        "mean_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
        "min_avail_ram_gib": min(rams) if rams else None,
        "max_pagefile_pct": max([x for x in pf if x is not None], default=None),
        "max_sm_mhz": max((s["sm_mhz"] for s in ok_s), default=None),
        "max_mem_mhz": max((s["mem_mhz"] for s in ok_s), default=None),
        "peak_power_w": max((s["power_w"] for s in ok_s if s.get("power_w")), default=None),
        "throttle_non_idle_bits_seen": sorted(set(s.get("throttle_non_idle", 0) for s in ok_s)),
        "pcie_gen_seen": sorted(set(s.get("pcie_gen") for s in ok_s if "pcie_gen" in s)),
        "pcie_width_seen": sorted(set(s.get("pcie_width") for s in ok_s if "pcie_width" in s)),
    }
    result["suite_complete"] = bool(set(requested_tasks) <= set(result["tasks_completed"]) and not result["eliminated"] and "interrupted" not in result)
    result["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    json.dump(samples, open(os.path.join(rundir, "gpu_samples.json"), "w", encoding="utf-8"), indent=1)
    json.dump(result, open(os.path.join(rundir, "qualification.json"), "w", encoding="utf-8"), indent=1)
    print("SUMMARY", json.dumps({"label": a.label, "summary": result["summary"], "gpu": result["gpu_summary"], "failures": result["failures"]}, indent=1), flush=True)


if __name__ == "__main__":
    main()
