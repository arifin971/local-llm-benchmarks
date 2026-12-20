#!/usr/bin/env python3
"""Exact-200K matched benchmark for Inkling 2 DSpark8 (incumbent) vs native DFlash2.

Adapted from R7 bench_r7.py (same Basalt-Ampere serve API, isolated port, exact-200K
prompts, cold + matched cached continuation, bench2 validators, per-request telemetry)
with the R8-correction fail-safe elimination gates:
  * mandatory accuracy/format/HTTP/prompt-exactness/repetition gates
  * optional matched speed gates against a baseline arm
  * resource gates per task (VRAM headroom, temperature, RAM, engine health)
  * immediate stop on first task failure; skip cached/remaining tasks
  * atomic qualification.json + gpu_samples.json flush after each task and in finally
No GPU work happens unless explicitly invoked. CPU-only mock tests use --no_spawn.
"""
import argparse, json, math, os, re, subprocess, sys, threading, time, urllib.error, urllib.request
import psutil

CAMP = r"<R8>"
WORK = os.path.join(CAMP, "work")
DF2 = os.path.join(WORK, "r8_dflash2")
LOGS = os.path.join(DF2, "logs")
EVID = os.path.join(CAMP, "evidence", "r8_dflash2")
PY312 = os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Python\Python312\python.exe")
CUDA_BIN = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin\x64"
ALIAS = "inkling-2-mini-iq3s-200k"
CTX = 237568
NO_WINDOW = 0x08000000
os.makedirs(LOGS, exist_ok=True); os.makedirs(EVID, exist_ok=True)


def http(port, path, body=None, timeout=1800, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"}
    if headers:
        h.update(headers)
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            try:
                return r.status, json.loads(b)
            except Exception:
                return r.status, {"_raw": b[:2000].decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"_err": repr(e)[:300]}


def gpu():
    try:
        out = subprocess.run(
            ["nvidia-smi",
             "--query-gpu=memory.total,memory.used,memory.free,temperature.gpu,clocks.sm,clocks.mem,power.draw,utilization.gpu,clocks_throttle_reasons.active",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, creationflags=NO_WINDOW, timeout=15).stdout.strip()
        total, used, free, temp, sm, mem, power, util, thr = [x.strip() for x in out.split(",")[:9]]
        s = {"t": round(time.time(), 2), "total_mib": int(total), "used_mib": int(used), "free_mib": int(free),
             "temp_c": int(temp), "sm_mhz": int(sm), "mem_mhz": int(mem),
             "power_w": None if power.startswith("[") else float(power), "util_pct": int(util)}
        try:
            s["throttle_bits"] = int(thr, 16)
            s["throttle_non_idle"] = int(thr, 16) & ~1
        except Exception:
            pass
        return s
    except Exception as e:
        return {"t": round(time.time(), 2), "error": repr(e)[:120]}


def parse_done(line):
    m = re.search(r"pp=(\d+)/(\d+)c ([\d.]+)s(?: (\d+)t/s)?\s+tg=(\d+) ([\d.]+)t/s acc=(\d+)% dl=([\d.]+)\s+ttft=([\d.]+)s\s+end=(\S+)\s+hit=([\d.]+)%\s+pcie=([\d.]+)%", line or "")
    if not m:
        return {"raw": (line or "").strip()}
    return {"pp": int(m.group(1)), "cached": int(m.group(2)), "prefill_s": float(m.group(3)),
            "prefill_tok_s": int(m.group(4)) if m.group(4) else None, "tg": int(m.group(5)),
            "engine_decode_tok_s": float(m.group(6)), "draft_acc_pct": int(m.group(7)), "draft_dl": float(m.group(8)),
            "ttft_s": float(m.group(9)), "end": m.group(10), "expert_hit_pct": float(m.group(11)),
            "expert_pcie_pct": float(m.group(12)), "raw": line.strip()}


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


def p95(vals):
    if not vals:
        return None
    s = sorted(vals)
    return s[min(len(s) - 1, max(0, int(round(0.95 * (len(s) - 1)))))]


def med(vals):
    s = sorted(v for v in vals if v is not None)
    return s[len(s) // 2] if s else None


def geomean(vals):
    xs = [v for v in vals if v is not None and v > 0]
    if not xs:
        return None
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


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


def startup_evidence(engine_log_path):
    out = {}
    if not engine_log_path or not os.path.isfile(engine_log_path):
        return out
    try:
        lines = open(engine_log_path, encoding="utf-8", errors="replace").read().splitlines()
    except Exception as e:
        return {"error": repr(e)[:200]}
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
    # scan from the end: last load/serve block in shared cache engine.log
    tail = lines[-12000:]
    for k, pat in pats.items():
        for ln in reversed(tail):
            if re.search(pat, ln):
                out[k] = ln.strip()
                break
    return out


def task_resource_summary(samples):
    ok = [s for s in samples if s.get("free_mib") is not None]
    frees = [s["free_mib"] for s in ok]
    temps = [s["temp_c"] for s in ok]
    rams = [s["avail_ram_gib"] for s in samples if s.get("avail_ram_gib") is not None]
    errs = [s for s in samples if s.get("error")]
    return {
        "samples": len(samples), "gpu_samples": len(ok),
        "min_free_vram_mib": min(frees) if frees else None,
        "peak_used_vram_mib": max((s["used_mib"] for s in ok), default=None),
        "max_temp_c": max(temps) if temps else None,
        "min_avail_ram_gib": min(rams) if rams else None,
        "gpu_sample_errors": len(errs),
    }


def resource_reasons(rs, cfg):
    reasons = []
    if not rs or rs.get("samples", 0) == 0 or rs.get("gpu_samples", 0) == 0:
        reasons.append("resource_no_gpu_samples")
        return reasons
    if rs.get("min_free_vram_mib") is not None and rs["min_free_vram_mib"] < cfg.get("min_free_vram_mib", 256):
        reasons.append("resource_vram_headroom")
    if rs.get("max_temp_c") is not None and rs["max_temp_c"] > cfg.get("max_temp_c", 90):
        reasons.append("resource_gpu_temperature")
    if rs.get("min_avail_ram_gib") is not None and rs["min_avail_ram_gib"] < cfg.get("min_avail_ram_gib", 4.0):
        reasons.append("resource_host_ram")
    if rs.get("gpu_sample_errors", 0) > cfg.get("max_gpu_sample_errors", 5):
        reasons.append("resource_gpu_sample_errors")
    return reasons


def evaluate_task(cold, cached, cfg, baseline_cold=None, task_resource=None, engine_healthy=True):
    """Pure mandatory-gate evaluator for one exact-200K task."""
    reasons = []
    http_code = cold.get("http")
    if http_code != 200:
        reasons.append("http_%s" % http_code)
    if cold.get("prompt_tokens") != 200000:
        reasons.append("prompt_tokens_not_200000")
    if cold.get("finish_reason") == "length":
        reasons.append("output_budget_exhausted")
    elif cold.get("finish_reason") != "stop":
        reasons.append("finish_reason_%s" % cold.get("finish_reason"))
    if not cold.get("answer_chars"):
        reasons.append("empty_answer")
    if cold.get("correct") is False:
        reasons.append("validator_fail")
    elif cold.get("correct") is not True:
        reasons.append("validator_missing")
    if cold.get("reasoning_dup_line_share") is not None and cold["reasoning_dup_line_share"] > cfg.get("reasoning_dup_threshold", 0.5):
        reasons.append("reasoning_repetition")
    if cold.get("answer_dup_line_share") is not None and cold["answer_dup_line_share"] > cfg.get("answer_dup_threshold", 0.5):
        reasons.append("answer_repetition")
    if cfg.get("require_draft_active", True):
        if not cold.get("draft_n"):
            reasons.append("draft_not_active")
    if cached is not None:
        if cached.get("http") != 200:
            reasons.append("cached_http_%s" % cached.get("http"))
        else:
            if cfg.get("require_cache_reuse", True):
                cache_n = cached.get("cache_n")
                prompt_new = cached.get("prompt_n_new")
                if cache_n is None:
                    cache_n = cached.get("cached_tokens_usage") or 0
                if cache_n < cfg.get("min_cache_reuse_tokens", 199000):
                    reasons.append("cached_prefix_not_reused")
                if prompt_new is None or prompt_new > cfg.get("max_cached_prompt_new_tokens", 1024):
                    reasons.append("cached_prompt_new_tokens_high")
            if cached.get("finish_reason") == "length":
                reasons.append("cached_truncated")
    if not engine_healthy:
        reasons.append("engine_unhealthy_after_task")
    if task_resource is not None:
        reasons.extend(resource_reasons(task_resource, cfg))
    if baseline_cold is not None:
        be = baseline_cold.get("engine_decode_tok_s")
        ce = cold.get("engine_decode_tok_s")
        if not be or not ce:
            reasons.append("speed_metric_missing")
        else:
            ratio = ce / be
            if ratio < cfg.get("min_task_speedup", 1.05):
                reasons.append("speed_task_engine_below_gate")
        br = baseline_cold.get("request_tok_s")
        cr = cold.get("request_tok_s")
        if br and cr and (cr / br) < cfg.get("min_request_ratio", 1.0):
            reasons.append("speed_task_request_below_gate")
        elif not br or not cr:
            reasons.append("request_speed_metric_missing")
    return reasons


def flush_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--engine_bin", default=os.path.join(CAMP, "work", "r6", "basalt", "basalt-v0.7.2-ampere.1-windows-x64", "bin", "basalt.exe"))
    ap.add_argument("--engine_cwd", default=os.path.join(CAMP, "work", "r6", "basalt", "basalt-v0.7.2-ampere.1-windows-x64"))
    ap.add_argument("--config", required=True)
    ap.add_argument("--port", type=int, default=18093)
    ap.add_argument("--tasks", default="C8,SY8")
    ap.add_argument("--tasks_file", default=os.path.join(WORK, "tasks_200k8_ink.json"))
    ap.add_argument("--budget", type=int, default=32768)
    ap.add_argument("--effort", default="max")
    ap.add_argument("--alias", default=ALIAS)
    ap.add_argument("--ctx", type=int, default=CTX)
    ap.add_argument("--out_dir", default=None)
    ap.add_argument("--server_log", default=None)
    ap.add_argument("--baseline_dir", default=None)
    ap.add_argument("--min_task_speedup", type=float, default=1.05)
    ap.add_argument("--min_request_ratio", type=float, default=1.0)
    ap.add_argument("--min_suite_geomean", type=float, default=1.10)
    ap.add_argument("--min_free_vram_mib", type=int, default=256)
    ap.add_argument("--max_temp_c", type=int, default=90)
    ap.add_argument("--min_avail_ram_gib", type=float, default=4.0)
    ap.add_argument("--reasoning-dup-threshold", type=float, default=0.5)
    ap.add_argument("--answer-dup-threshold", type=float, default=0.5)
    ap.add_argument("--max_cached_prompt_new_tokens", type=int, default=1024)
    ap.add_argument("--expect_drafter", default="", help="optional substring required in engine log drafter line, e.g. 'DSpark' or 'DFlash 2'")
    ap.add_argument("--no_grade", action="store_true")
    ap.add_argument("--no_cached", action="store_true")
    ap.add_argument("--no_spawn", action="store_true", help="CPU-only mock tests: use already-running server on --port")
    ap.add_argument("--cached_prompt", default="In one short sentence, confirm the main conclusion.")
    a = ap.parse_args()

    rundir = a.out_dir or os.path.join(EVID, a.label)
    os.makedirs(rundir, exist_ok=True)
    server_log = a.server_log or os.path.join(LOGS, a.label + "_server.log")
    cfg_eval = {
        "require_draft_active": True,
        "require_cache_reuse": True,
        "min_cache_reuse_tokens": 199000,
        "max_cached_prompt_new_tokens": a.max_cached_prompt_new_tokens,
        "reasoning_dup_threshold": a.reasoning_dup_threshold,
        "answer_dup_threshold": a.answer_dup_threshold,
        "min_task_speedup": a.min_task_speedup,
        "min_request_ratio": a.min_request_ratio,
        "min_suite_geomean": a.min_suite_geomean,
        "min_free_vram_mib": a.min_free_vram_mib,
        "max_temp_c": a.max_temp_c,
        "min_avail_ram_gib": a.min_avail_ram_gib,
    }
    sys.path.insert(0, WORK)
    import bench2
    spec = json.load(open(a.tasks_file, encoding="utf-8"))
    tasks_all = {t["id"]: t for t in spec["tasks"]}
    requested_tasks = [t.strip() for t in a.tasks.split(",") if t.strip()]
    baseline = None
    baseline_by_task = {}
    if a.baseline_dir:
        bq = json.load(open(os.path.join(a.baseline_dir, "qualification.json"), encoding="utf-8"))
        baseline = {"dir": a.baseline_dir, "label": bq.get("label"), "summary": bq.get("summary")}
        for r in bq.get("requests", []):
            if r.get("name", "").endswith("_cold"):
                baseline_by_task[r.get("task")] = r

    p = None
    logf = None
    if not a.no_spawn:
        env = dict(os.environ)
        env["PATH"] = CUDA_BIN + os.pathsep + env.get("PATH", "")
        logf = open(server_log, "wb")
        p = subprocess.Popen([a.engine_bin, "serve", "--config", a.config, "--python", PY312],
                             cwd=a.engine_cwd, env=env, stdout=logf, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    result = {
        "label": a.label, "engine_bin": a.engine_bin, "config": a.config, "port": a.port,
        "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "server_pid": p.pid if p else None,
        "conditions": {"prompt_tokens_exact": 200000, "max_tokens": a.budget, "temperature": 0,
                       "reasoning_effort": a.effort, "max_context": a.ctx, "tasks": requested_tasks},
        "requests": [], "failures": [], "tasks_requested": requested_tasks, "tasks_completed": [],
        "eliminated": False, "elimination_task": None, "elimination_reasons": [],
        "suite_complete": False, "partial": True,
        "gates": cfg_eval, "baseline": baseline,
    }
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
                dc = psutil.disk_io_counters()
                s["disk_read_mb"] = round(dc.read_bytes / 1e6, 1)
                s["disk_write_mb"] = round(dc.write_bytes / 1e6, 1)
            except Exception:
                pass
            samples.append(s)
            time.sleep(1.0)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    def flush_progress(final=False):
        try:
            ok_s = [s for s in samples if s.get("free_mib") is not None]
            frees = [s["free_mib"] for s in ok_s]
            temps = [s["temp_c"] for s in ok_s]
            rams = [s["avail_ram_gib"] for s in samples if s.get("avail_ram_gib") is not None]
            pf = [s.get("pagefile_pct") for s in samples if s.get("pagefile_pct") is not None]
            result["gpu_summary"] = {
                "samples": len(ok_s), "min_free_vram_mib": min(frees) if frees else None,
                "peak_used_vram_mib": max((s["used_mib"] for s in ok_s), default=None),
                "max_temp_c": max(temps) if temps else None, "p95_temp_c": p95(temps),
                "mean_temp_c": round(sum(temps) / len(temps), 1) if temps else None,
                "min_avail_ram_gib": min(rams) if rams else None,
                "max_pagefile_pct": max([x for x in pf if x is not None], default=None),
                "max_sm_mhz": max((s["sm_mhz"] for s in ok_s), default=None),
                "max_mem_mhz": max((s["mem_mhz"] for s in ok_s), default=None),
                "peak_power_w": max((s["power_w"] for s in ok_s if s.get("power_w")), default=None),
                "throttle_non_idle_bits_seen": sorted(set(s.get("throttle_non_idle", 0) for s in ok_s)),
            }
            if disk0:
                try:
                    dc = psutil.disk_io_counters()
                    result["disk_during"] = {"read_mb": round((dc.read_bytes - disk0["read_bytes"]) / 1e6, 1),
                                             "write_mb": round((dc.write_bytes - disk0["write_bytes"]) / 1e6, 1),
                                             "elapsed_s": round(time.time() - disk0["t0"], 1)}
                except Exception:
                    pass
            colds = [r for r in result["requests"] if r["name"].endswith("_cold") and r.get("http") == 200]
            cached = [r for r in result["requests"] if r["name"].endswith("_cached") and r.get("http") == 200]
            graded = [r for r in colds if "correct" in r]
            ratios_eng = []
            ratios_req = []
            for r in colds:
                b = baseline_by_task.get(r.get("task")) if baseline_by_task else None
                if b:
                    if b.get("engine_decode_tok_s") and r.get("engine_decode_tok_s"):
                        ratios_eng.append(r["engine_decode_tok_s"] / b["engine_decode_tok_s"])
                    if b.get("request_tok_s") and r.get("request_tok_s"):
                        ratios_req.append(r["request_tok_s"] / b["request_tok_s"])
            result["summary"] = {
                "cold_count": len(colds), "cached_count": len(cached),
                "cold_correct": ["%s=%s" % (r["task"], r.get("correct")) for r in graded],
                "cold_correct_pass": sum(1 for r in graded if r.get("correct")),
                "cold_total_tasks": len(colds),
                "cold_engine_median_tok_s": med([r.get("engine_decode_tok_s") for r in colds]),
                "cold_request_median_tok_s": med([r.get("request_tok_s") for r in colds]),
                "cold_ttft_median_s": med([r.get("ttft_s") for r in colds]),
                "cold_prefill_median_tok_s": med([r.get("prefill_tok_s") for r in colds]),
                "cold_completion_median": med([r.get("completion_tokens") for r in colds]),
                "cold_draft_accept_median_pct": med([r.get("draft_accept_pct") for r in colds]),
                "cold_draft_dl_median": med([r.get("draft_dl") for r in colds]),
                "all_prompts_exact_200k": all(r.get("prompt_tokens") == 200000 for r in colds) if colds else False,
                "cached_ttft_median_s": med([r.get("ttft_s") for r in cached]),
                "cached_request_median_tok_s": med([r.get("request_tok_s") for r in cached]),
                "cached_cache_n_median": med([r.get("cache_n") for r in cached]),
                "cached_prompt_n_new_median": med([r.get("prompt_n_new") for r in cached]),
                "empty_answer_count": sum(1 for r in colds if not r.get("answer_chars")),
                "truncated_length_count": sum(1 for r in colds if r.get("finish_reason") == "length"),
                "max_answer_dup_line_share": max([r.get("answer_dup_line_share") or 0 for r in colds] or [0]),
                "max_reasoning_dup_line_share": max([r.get("reasoning_dup_line_share") or 0 for r in colds] or [0]),
                "task_engine_speed_ratios": ratios_eng, "task_request_speed_ratios": ratios_req,
                "suite_speed_geomean_engine": geomean(ratios_eng) if ratios_eng else None,
                "suite_speed_geomean_request": geomean(ratios_req) if ratios_req else None,
                "computed_on_partial_or_complete_flush": True,
            }
            if baseline is not None and set(requested_tasks) <= set(result["tasks_completed"]) and not result["eliminated"]:
                gm = result["summary"].get("suite_speed_geomean_engine")
                result["summary"]["suite_speed_gate_pass"] = bool(gm is not None and gm >= a.min_suite_geomean)
            else:
                result["summary"]["suite_speed_gate_pass"] = False
            result["suite_complete"] = bool(set(requested_tasks) <= set(result["tasks_completed"]) and not result["eliminated"] and "interrupted" not in result)
            result["qualified"] = bool(result["suite_complete"] and result["summary"].get("suite_speed_gate_pass") and not result["eliminated"])
            if final:
                result["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            flush_json(os.path.join(rundir, "qualification.json"), result)
            flush_json(os.path.join(rundir, "gpu_samples.json"), list(samples))
        except Exception as exc:
            print("flush_progress error:", repr(exc), flush=True)

    try:
        if not a.no_spawn:
            ready = False
            t0 = time.time()
            while time.time() - t0 < 300:
                if p.poll() is not None:
                    break
                st, h = http(a.port, "/health", timeout=4)
                if st == 200 and h.get("loaded") and int(h.get("max_context") or 0) == a.ctx and h.get("model") in (a.alias, None):
                    ready = True
                    break
                time.sleep(1)
            result["boot_s"] = round(time.time() - t0, 1)
            result["ready"] = ready
            if not ready:
                result["failures"].append("engine_not_ready")
                result["interrupted"] = True
                result["startup_tail"] = open(server_log, encoding="utf-8", errors="replace").read()[-2000:] if os.path.isfile(server_log) else ""
                raise SystemExit(2)
            time.sleep(3)
            # discover internal engine log path from server log
            txt = open(server_log, encoding="utf-8", errors="replace").read()
            m = re.search(r"engine log:\s*(.+)", txt)
            ep = m.group(1).strip() if m else None
            result["engine_log_path"] = ep
            ev = startup_evidence(ep)
            result["startup_evidence"] = ev
            if a.expect_drafter:
                dline = ev.get("drafter_plan", "")
                if a.expect_drafter not in dline:
                    result["failures"].append("drafter_not_activated")
                    result["interrupted"] = True
                    result["startup_tail"] = txt[-2000:]
                    raise SystemExit(2)
        else:
            result["boot_s"] = 0.0
            result["ready"] = True
            st, prop = http(a.port, "/props", timeout=10)
            result["server_props"] = prop if isinstance(prop, dict) else {}
            if isinstance(prop, dict) and prop.get("model_alias"):
                a.alias = prop["model_alias"]
            if a.expect_drafter:
                pass  # mock mode

        def done_lines():
            if not os.path.isfile(server_log):
                return []
            try:
                return [ln.strip() for ln in open(server_log, encoding="utf-8", errors="replace") if "done " in ln and "pp=" in ln]
            except Exception:
                return []

        def ask(name, task_id, messages, session):
            body = {"model": a.alias, "max_tokens": a.budget, "temperature": 0, "reasoning_effort": a.effort,
                    "messages": messages, "session_id": session}
            before = len(done_lines())
            t1 = time.time()
            code, resp = http(a.port, "/v1/chat/completions", body, timeout=5400, headers={"x-session-id": session})
            wall = time.time() - t1
            time.sleep(0.4)
            lines = done_lines()
            new = lines[before:] if len(lines) > before else (lines[-1:] if lines else [])
            done = parse_done(new[-1]) if new else None
            rec = {"name": name, "task": task_id, "http": code, "wall_s": round(wall, 2)}
            if code == 200 and isinstance(resp, dict):
                tim = resp.get("timings") or {}
                usage = resp.get("usage") or {}
                ch = (resp.get("choices") or [{}])[0]
                msg = ch.get("message") or {}
                content = msg.get("content") or ""
                reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
                comp = usage.get("completion_tokens")
                prompt_n_new = tim.get("prompt_n")
                prompt_ms = tim.get("prompt_ms")
                pred_n = tim.get("predicted_n")
                pred_ms = tim.get("predicted_ms")
                wall_prompt = (prompt_ms or 0) / 1000.0
                gen_s = wall - wall_prompt
                rec.update({
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": comp,
                    "reasoning_tokens_usage": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                    "cached_tokens_usage": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                    "finish_reason": ch.get("finish_reason"),
                    "timings": tim,
                    "prompt_n_new": prompt_n_new,
                    "prompt_ms": prompt_ms,
                    "cache_n": tim.get("cache_n", tim.get("cached_n")),
                    "predicted_n": pred_n, "predicted_ms": pred_ms,
                    "ttft_s": done.get("ttft_s") if done and done.get("ttft_s") is not None else (round(wall_prompt, 3) if prompt_ms is not None else None),
                    "prefill_s": done.get("prefill_s") if done else (round(wall_prompt, 3) if prompt_ms is not None else None),
                    "prefill_tok_s": done.get("prefill_tok_s") if done and done.get("prefill_tok_s") else tim.get("prompt_per_second"),
                    "engine_decode_tok_s": (done.get("engine_decode_tok_s") if done and done.get("engine_decode_tok_s") is not None else
                                            (round(pred_n / (pred_ms / 1000.0), 2) if (pred_n and pred_ms and pred_ms > 0) else tim.get("predicted_per_second"))),
                    "request_tok_s": round(comp / gen_s, 2) if (comp and gen_s and gen_s > 0) else None,
                    "draft_n": tim.get("draft_n"), "draft_n_accepted": tim.get("draft_n_accepted"),
                    "draft_accept_pct": (round(100.0 * tim.get("draft_n_accepted", 0) / tim.get("draft_n"), 1) if tim.get("draft_n") else None),
                    "draft_dl": done.get("draft_dl") if done else None,
                    "draft_acc_pct_done": done.get("draft_acc_pct") if done else None,
                    "expert_hit_pct": done.get("expert_hit_pct") if done else None,
                    "expert_pcie_pct": done.get("expert_pcie_pct") if done else None,
                    "done": done,
                    "reasoning_chars": len(reasoning), "answer_chars": len(content),
                    "reasoning_dup_line_share": degeneracy(reasoning)[0],
                    "answer_dup_line_share": degeneracy(content)[0],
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

        for idx, tid in enumerate(requested_tasks, 1):
            task = dict(tasks_all[tid])
            ppath = os.path.join(CAMP, "evidence", "runs", "t_exact_200k", "prompt_exact_%s.json" % tid)
            prompt = json.load(open(ppath, encoding="utf-8"))["prompt"]
            sess = "%s-%s" % (a.label, tid)
            sample_start = len(samples)
            messages = [{"role": "user", "content": prompt}]
            cold = ask(tid + "_cold", tid, messages, sess)
            content = cold.pop("_content", "") if cold.get("http") == 200 else ""
            reasoning = cold.pop("_reasoning", "") if cold.get("http") == 200 else ""
            if cold.get("http") == 200 and not a.no_grade:
                st, prop = http(a.port, "/props", timeout=10)
                v = bench2.run_validator(task, bench2.extract(task, content), rundir, idx)
                cold["correct"] = bool(v.get("pass"))
                cold["validator"] = v
                if not cold["correct"]:
                    result["failures"].append(tid + "_wrong")
            cold["speed_ratio_vs_baseline"] = None
            bc = baseline_by_task.get(tid) if baseline_by_task else None
            if bc:
                if bc.get("engine_decode_tok_s") and cold.get("engine_decode_tok_s"):
                    cold["speed_ratio_vs_baseline"] = round(cold["engine_decode_tok_s"] / bc["engine_decode_tok_s"], 4)
                cold["baseline_engine_decode_tok_s"] = bc.get("engine_decode_tok_s")
                cold["baseline_request_tok_s"] = bc.get("request_tok_s")
            # cold gate (resource checked with samples so far; engine health checked below)
            st_h, h = http(a.port, "/health", timeout=10)
            engine_healthy = bool(st_h == 200 and isinstance(h, dict) and h.get("loaded"))
            task_res = task_resource_summary(samples[sample_start:])
            cold_reasons = evaluate_task(cold, None, cfg_eval, bc,
                                         task_resource=None, engine_healthy=engine_healthy)
            if engine_healthy:
                cold_reasons += resource_reasons(task_res, cfg_eval)
            cached = None
            if not cold_reasons and cold.get("http") == 200 and not a.no_cached:
                msgs_c = messages + [{"role": "assistant", "content": content or "."},
                                     {"role": "user", "content": a.cached_prompt}]
                cached = ask(tid + "_cached", tid, msgs_c, sess)
                cached.pop("_content", None); cached.pop("_reasoning", None)
                st_h, h = http(a.port, "/health", timeout=10)
                engine_healthy = bool(st_h == 200 and isinstance(h, dict) and h.get("loaded"))
                task_res = task_resource_summary(samples[sample_start:])
            reasons = list(cold_reasons)
            if cached is not None:
                reasons += evaluate_task(cold, cached, cfg_eval, bc, task_resource=None, engine_healthy=engine_healthy)
                if engine_healthy:
                    reasons += resource_reasons(task_res, cfg_eval)
            elif not cold_reasons:
                reasons += evaluate_task(cold, None, cfg_eval, bc, task_resource=None, engine_healthy=engine_healthy)
            reasons = list(dict.fromkeys(reasons))
            cold["task_resources"] = task_res
            cold["engine_healthy_after_task"] = engine_healthy
            cold["task_elimination_reasons"] = reasons
            result["tasks_completed"].append(tid)
            flush_progress()
            if reasons:
                result["eliminated"] = True
                result["elimination_task"] = tid
                result["elimination_reasons"] = reasons
                result["failures"].append(tid + ":eliminated:" + ",".join(reasons))
                print(json.dumps({"label": a.label, "task": tid, "eliminated": True, "reasons": reasons,
                                  "skipping_remaining": [x for x in requested_tasks if x not in result["tasks_completed"]]}, ensure_ascii=False), flush=True)
                break
            print(json.dumps({"label": a.label, "task": tid, "http": cold.get("http"),
                              "prompt_tokens": cold.get("prompt_tokens"), "ttft": cold.get("ttft_s"),
                              "req_tps": cold.get("request_tok_s"), "eng_tps": cold.get("engine_decode_tok_s"),
                              "speed_ratio": cold.get("speed_ratio_vs_baseline"),
                              "comp": cold.get("completion_tokens"), "finish": cold.get("finish_reason"),
                              "draft": [cold.get("draft_n"), cold.get("draft_n_accepted")],
                              "correct": cold.get("correct"), "resources": task_res}, ensure_ascii=False), flush=True)
            flush_progress()
        flush_progress(final=True)
    except SystemExit:
        raise
    except BaseException as exc:
        result["interrupted"] = True
        result["exception"] = repr(exc)[:500]
        raise
    finally:
        stop.set()
        th.join(timeout=5)
        flush_progress(final=True)
        # copy internal engine log if present
        try:
            txt = open(server_log, encoding="utf-8", errors="replace").read() if os.path.isfile(server_log) else ""
            mm = re.search(r"engine log:\s*(.+)", txt)
            if mm:
                ep = mm.group(1).strip()
                if os.path.isfile(ep) and os.path.getsize(ep) < 100 * 1024 * 1024:
                    import shutil
                    shutil.copyfile(ep, os.path.join(rundir, "engine_internal.log"))
        except Exception:
            pass
        if p is not None:
            kill_tree(p.pid)
            for q in psutil.process_iter(["pid", "name"]):
                try:
                    if (q.info["name"] or "").lower() == "basalt.exe":
                        cl = " ".join(q.cmdline())
                        if a.config.replace("\\", "/") in cl.replace("\\", "/"):
                            kill_tree(q.info["pid"])
                except Exception:
                    pass
        if logf is not None:
            logf.close()
    result["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    flush_progress(final=True)
    print("SUMMARY", json.dumps({"label": a.label, "summary": result.get("summary"), "gpu": result.get("gpu_summary"),
                                 "failures": result.get("failures"), "qualified": result.get("qualified"),
                                 "eliminated": result.get("eliminated")}, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
