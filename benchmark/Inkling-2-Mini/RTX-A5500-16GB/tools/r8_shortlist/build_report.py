#!/usr/bin/env python3
"""Analyze the 200K full-vocab Q8 head profile and write the negative-result report."""
import json, os, time

CAMP = r"<R8>"
W = os.path.join(CAMP, "work", "r8_shortlist")
EV = os.path.join(CAMP, "evidence", "r8_shortlist")
JD = os.path.join(W, "journal")

prof = json.load(open(os.path.join(EV, "profile_full", "profile_full.json"), encoding="utf-8"))
restore = json.load(open(os.path.join(EV, "production_restore.json"), encoding="utf-8"))
snap = json.load(open(os.path.join(W, "pre_window_snapshot.json"), encoding="utf-8"))
A = json.load(open(os.path.join(CAMP, "evidence", "r8_dflash2", "A_dspark8", "qualification.json"), encoding="utf-8"))
Bprev = json.load(open(os.path.join(CAMP, "evidence", "r8_dflash2", "B_dflash2", "qualification.json"), encoding="utf-8"))

samples = prof["profile_samples"]
steady = [s for s in samples if s.get("call", 0) >= 32]
avg = lambda key: sum(s[key] for s in steady) / len(steady)
avg_norm = avg("norm_us"); avg_head = avg("head_q8_gemm_us"); avg_selh = avg("sel_h_us")
avg_top = avg("top16_us"); avg_select = avg("select_us"); avg_stage = avg("head_stage_us"); avg_total = avg("total_us")
tim = prof["timings"]
decode_window_us = tim["predicted_ms"] * 1000.0 / tim["decode_windows"]
max_stage_share_pct = 100.0 * avg_stage / decode_window_us
# Shortlist model: Q8 head rows 200058 -> 32768; top16 chunks 49 -> 8 (4096-col chunks).
n_vocab = 200058; short_k = 32768
row_ratio = short_k / n_vocab
chunk_ratio = 8.0 / ((n_vocab + 4095) // 4096)
est_head_gemm_us = avg_head * row_ratio
est_top16_us = avg_top * chunk_ratio
est_saving_us = (avg_head - est_head_gemm_us) + (avg_top - est_top16_us)
est_speedup_pct = 100.0 * est_saving_us / decode_window_us
max_speedup_pct = 100.0 * avg_stage / decode_window_us

def req(q, name):
    return next(r for r in q["requests"] if r["name"] == name)

a_c8 = req(A, "C8_cold"); bprev_c8 = req(Bprev, "C8_cold")
prev_b_engine = bprev_c8["engine_decode_tok_s"]; base_engine = a_c8["engine_decode_tok_s"]
gate_engine = base_engine * 1.05
gap_to_gate_pct = 100.0 * (gate_engine / prev_b_engine - 1.0)
gap_to_baseline_pct = 100.0 * (base_engine / prev_b_engine - 1.0)
projected_optimistic = prev_b_engine * (1.0 + est_speedup_pct / 100.0)
projected_max = prev_b_engine * (1.0 + max_speedup_pct / 100.0)

# telemetry summary
tel = [json.loads(x) for x in open(os.path.join(JD, "telemetry.jsonl"), encoding="utf-8") if x.strip()]
def healthy(x):
    return x.get("prod_http") == 200 and x.get("prod_loaded") and x.get("prod_identity") and x.get("prod_ctx") == 237568
maintenance_down = [x for x in tel if x["ts"] >= "2026-12-21T01:54:00" and x["ts"] <= "2026-12-21T01:59:30" and not healthy(x)]
compile_timeout = [x for x in tel if x["ts"] >= "2026-12-21T01:41:00" and x["ts"] <= "2026-12-21T01:45:00" and not healthy(x)]
healthy_samples = [x for x in tel if healthy(x)]
gpu_ok = [x for x in tel if "gpu_used_mib" in x]
tel_summary = {
    "journal_file": "work/r8_shortlist/journal/telemetry.jsonl",
    "interval_s": 20,
    "samples": len(tel), "first_ts": tel[0]["ts"], "last_ts": tel[-1]["ts"],
    "production_healthy_samples": len(healthy_samples),
    "planned_maintenance_unavailable_samples": len(maintenance_down),
    "planned_maintenance_first_last": [maintenance_down[0]["ts"], maintenance_down[-1]["ts"]] if maintenance_down else None,
    "parallel_build_health_timeout_samples": len(compile_timeout),
    "parallel_build_timeout_first_last": [compile_timeout[0]["ts"], compile_timeout[-1]["ts"]] if compile_timeout else None,
    "parallel_build_note": "8 telemetry samples during -j16 CMake build had 4 s health-check timeouts; production listener/process remained up (health with longer timeout returned 200) and was healthy again immediately after build; controller log shows one transient ENGINE_NOT_READY timeout, no production restart until the planned maintenance window.",
    "gpu_used_mib_min_max": [min(x.get("gpu_used_mib", 0) for x in gpu_ok), max(x.get("gpu_used_mib", 0) for x in gpu_ok)],
    "gpu_free_mib_min": min(x.get("gpu_free_mib", 99999) for x in gpu_ok),
    "gpu_temp_c_max": max(x.get("gpu_temp_c", 0) for x in gpu_ok),
    "avail_ram_gib_min": min(x.get("avail_ram_gib", 999) for x in tel if "avail_ram_gib" in x),
}
json.dump(tel_summary, open(os.path.join(W, "telemetry_summary.json"), "w", encoding="utf-8"), indent=1)

analysis = {
    "task": "R8 SM86 DFlash2 vocabulary shortlist profiling gate (stopped before implementation)",
    "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "verdict": "NEGATIVE / STOPPED BEFORE SHORTLIST IMPLEMENTATION: profiling at exact 200K context shows the full-vocabulary Q8 draft head is only ~2.9% (ceiling) of the decode window; realistic shortlist saving ~2.3%, far below the required gate (+8.4% over prior full-vocab DFlash2 to meet 1.05x archived DSpark8 baseline on C8; even reaching the ungated 80.5 tok/s baseline from 78.0 needs +3.2%, above the theoretical head-only ceiling).",
    "source_audit": {
        "dflash2.cpp_lines_224_278": "Under #if BASALT_CUDA_CC < 100 the SM86 path sets head_cols=head_rows=n_vocab (200,058) and loads full selector pred/succ BF16 tables to the GPU (2 x 200,058 x 256 x 2 = 204.86 MB); the #else SM100 path loads the 32,768-token draft vocabulary, builds head_fp4/head_map/col_of and shortlist selector rows with full selector tables in mapped host memory.",
        "dflash2.cpp_lines_762_797": "SM86 head executes norm_draft_pack -> full-vocabulary Q8 wgemm (w.head, n_vocab=200,058 rows, K=2304) -> sel_h BF16 GEMM -> dflash2_top16 over all 200,058 columns (49 chunks of 4096) -> dflash2_select over full GPU pred/succ tables. SM100 uses an FP4 shortlist screen + Q8 top-64 rescore + mapped-host selector fallback.",
        "architecture_guards": "Not removed and not faked; no SM100 compatibility spoofing; no shortlist code added because the profiling gate failed first."
    },
    "profile_run": {
        "binary": "work/r8_shortlist/install/bin/basalt.exe (profiling-instrumented build of Basalt-Ampere tag v0.7.2-ampere.1 commit a9e0d930aff45fe4e0ab9fe926a65cf43d31ea84)",
        "binary_sha256": "D49B0A5CE3724F0A44C609DD0DD6C4DE415D5D026343419398067318F2A45C5E",
        "base_unmodified_build_sha256": "C278F0FD12E2279025423A5308D440ECD63EE09FF31A361B3C28EBF60F0FCA1E",
        "source_change": "66-line profiling instrumentation only (cuda events under BASALT_DF2_PROFILE=1, graphs off only when profiling env set); see source_profile.patch",
        "config": "work/r8_shortlist/configs/config_profile_full.json (DFlash2 pack, kv=nvfp4, max-context=237568, spec=8, vram-reserve=1536)",
        "prompt": "exact-200K SY8 prompt (200,000 prompt tokens reported), reasoning_effort=max, max_tokens=1024",
        "response": {"prompt_tokens": prof["usage"]["prompt_tokens"], "completion_tokens": prof["usage"]["completion_tokens"], "finish_reason": prof["finish_reason"], "prompt_ms": tim["prompt_ms"], "predicted_ms": tim["predicted_ms"], "predicted_tok_s": tim["predicted_per_second"], "decode_windows": tim["decode_windows"]},
        "profile_samples": samples,
        "steady_samples_calls_ge_32": steady,
        "averages_us": {"norm_pack": round(avg_norm, 3), "head_q8_gemm": round(avg_head, 3), "sel_h_gemm": round(avg_selh, 3), "top16": round(avg_top, 3), "select": round(avg_select, 3), "head_stage": round(avg_stage, 3), "draft_begin_total": round(avg_total, 3)},
        "decode_window_us_from_predicted_ms_over_windows": round(decode_window_us, 2),
        "head_stage_pct_of_decode_window_ceiling": round(max_stage_share_pct, 3),
        "shortlist_projection": {
            "shortlist_tokens": short_k, "full_vocab": n_vocab,
            "q8_gemm_row_ratio": round(row_ratio, 4), "top16_chunk_ratio": round(chunk_ratio, 4),
            "estimated_shortlist_q8_gemm_us": round(est_head_gemm_us, 2),
            "estimated_shortlist_top16_us": round(est_top16_us, 2),
            "estimated_saving_us": round(est_saving_us, 2),
            "estimated_overall_decode_speedup_pct": round(est_speedup_pct, 3),
            "theoretical_ceiling_if_entire_head_stage_free_pct": round(max_speedup_pct, 3),
            "note": "Even a zero-cost shortlist head could save at most the full 1.356 ms head stage per ~47.13 ms decode window (2.88%)."
        }
    },
    "archived_baseline_and_gate": {
        "archived_DSpark8_C8_engine_tok_s": base_engine,
        "archived_DSpark8_C8_request_tok_s": a_c8["request_tok_s"],
        "prior_full_vocab_DFlash2_C8_engine_tok_s": prev_b_engine,
        "prior_full_vocab_DFlash2_C8_request_tok_s": bprev_c8["request_tok_s"],
        "pre_registered_per_task_engine_ratio_min": 1.05,
        "required_gate_engine_tok_s": round(gate_engine, 2),
        "required_speedup_over_prior_full_vocab_DFlash2_pct": round(gap_to_gate_pct, 2),
        "required_speedup_just_to_match_ungated_baseline_pct": round(gap_to_baseline_pct, 2),
        "projected_engine_tok_s_at_estimated_saving": round(projected_optimistic, 2),
        "projected_engine_tok_s_at_theoretical_ceiling": round(projected_max, 2),
        "gate_conclusion": "FAIL before implementation: estimated ~2.3% and ceiling ~2.9% overall decode speedup vs +8.4% needed for per-task gate (+3.2% needed merely to reach ungated baseline); per instruction do not implement shortlist or run matched screen."
    },
    "actions_taken": {
        "shortlist_implemented": False,
        "candidate_binary_built": False,
        "candidate_200k_screen_run": False,
        "deployment_performed": False,
        "production_restored_verified": True,
        "production_winner_retained": "DSpark8 Basalt-Ampere v0.7.2-ampere.1 on Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt",
        "production_verify": {"overall": (restore.get("verify") or {}).get("overall"), "passed": (restore.get("verify") or {}).get("passed"), "soak_ok": [bool(s.get("healthy") and s.get("chat_ok")) for s in restore.get("soak_samples", [])], "router_ready": (restore.get("router") or {}).get("body", {}).get("inkling_ready")},
        "preserved_all": all(v["unchanged"] for v in restore["preserved_files"].values()),
        "production_pack_unchanged": restore.get("prod_pack_unchanged"),
    },
    "telemetry_summary": tel_summary,
    "local_evidence": {"profile_dir": "evidence/r8_shortlist/profile_full", "production_restore": "evidence/r8_shortlist/production_restore.json", "source_profile_patch": "work/r8_shortlist/source_profile.patch"},
}
json.dump(analysis, open(os.path.join(W, "profile_analysis.json"), "w", encoding="utf-8"), indent=1)

md = f"""# R8 SM86 DFlash2 shortlist profiling gate - negative result (no implementation, DSpark8 retained)

Additive to R7/R8/R8 correction/DFlash2 native report. No prior evidence or production files were
modified. Owner-authorized bounded profiling was performed; the profiling gate failed, so the
vocabulary shortlist was **not implemented**, no candidate 200K screen was run, and no deployment
occurred. Production incumbent **DSpark8** remains live and verified.

## 0. Decision

**STOP BEFORE IMPLEMENTATION - insufficient acceleration potential.** At exact 200K context the
full-vocabulary Q8 draft head is only **~2.9% of the decode window even if the entire head stage were
made free** (1,355.5 us of a ~47,130 us decode window); the realistic 32,768-token shortlist saving is
**~2.3%** (about 1.10 ms per window). The archived DSpark8 C8 baseline is **80.5 engine tok/s**; prior
full-vocab DFlash2 was **78.0 tok/s**. The pre-registered per-task gate needs **>=84.53 tok/s
(+8.4%)** and even the ungated baseline requires **+3.2%** over 78.0 tok/s -- above the theoretical
head-only ceiling (~78.0 * 1.029 = 80.26 tok/s). Per owner instruction, the shortlist was not
implemented and production DSpark8 was retained.

## 1. Source audit (`dflash2.cpp` lines 224-278 and 762-797)

- **`dflash2.cpp:224-278`** (`#if BASALT_CUDA_CC < 100`): the SM86 build scores the **whole vocabulary**:
  `head_cols = head_rows = n_vocab = 200,058`; `dflash2.selector.pred/succ` full BF16 tables are loaded
  to GPU memory (`2 * 200,058 * 256 * 2 B = 204.86 MB`). The `#else` (SM100/Blackwell) branch is the
  only one that calls `load_draft_vocab`, uses `head_fp4`, `head_map`, `col_of`, and keeps the shortlist
  selector rows on GPU with full tables in mapped host memory.
- **`dflash2.cpp:762-797`** (`#if BASALT_CUDA_CC < 100`): the SM86 draft-head stage runs
  `dflash2_norm_draft_pack` -> **full-vocabulary Q8 wgemm** (`w.head`, 200,058 rows x 2304) ->
  `sel_h` BF16 GEMM -> `dflash2_top16` over **200,058 columns (49 chunks of 4,096)** ->
  `dflash2_select` over full GPU selector tables. The SM100 branch uses an FP4 shortlist screen plus
  Q8 top-64 rescore and mapped-host fallback.
- Architecture guards were **not** removed or spoofed; no SM100 compatibility was faked.

## 2. Profile at exact 200K context (isolated SM86 profiling binary)

- Built isolated binary from existing Basalt-Ampere source tag `v0.7.2-ampere.1` commit
  `a9e0d930aff45fe4e0ab9fe926a65cf43d31ea84` using existing C:\\BuildTools + CUDA 13.2 + CMake/Ninja
  artifacts, no downloads. Base unmodified build SHA-256 `C278F0FD...0FCA1E`; profiling-instrumented
  binary SHA-256 `D49B0A5C...A45C5E` (only 66-line `BASALT_DF2_PROFILE=1` CUDA-event instrumentation;
  graphs disabled only when profiling env is set; source patch included).
- Conditions: existing separate DFlash2 pack (`66DC7334...3DE02`), `kv=nvfp4`,
  `max-context=237568`, `spec=8`, `vram-reserve-mib=1536`, exact-200K SY8 prompt (reported
  `prompt_tokens=200000`), `reasoning_effort=max`, bounded decode 531 tokens / 149 decode windows.
- Startup log: `drafter: DFlash 2, 5 non-causal sliding-window layers ... 0.61 GiB`,
  `KV pool: 2568 MiB, 237568 positions`, `weights on the GPU: dense 1.14 GiB, experts 7.41 GiB`,
  `3464 MiB of VRAM free with everything loaded`.
- Decode response: `predicted_n=531`, `predicted_ms=7022.4` (75.3 tok/s with profiling instrumentation),
  `decode_windows=149` -> **47,130 us per decode window** (target verify + draft block).
- Steady-state per-draft-window profile averages (calls 32/64/96/128, positions 200,084-200,451):

| Stage | Average us | Share of head stage | Note |
|---|---:|---:|---|
| `norm_draft_pack` | {avg_norm:.1f} | {100*avg_norm/avg_stage:.1f}% | unchanged by shortlist |
| **full-vocab Q8 head GEMM** | **{avg_head:.1f}** | **{100*avg_head/avg_stage:.1f}%** | 200,058 rows -> 32,768 shortlist rows (ratio {row_ratio:.4f}) |
| `sel_h` BF16 GEMM | {avg_selh:.1f} | {100*avg_selh/avg_stage:.1f}% | unchanged |
| `dflash2_top16` | {avg_top:.1f} | {100*avg_top/avg_stage:.1f}% | 49 -> 8 chunks (ratio {chunk_ratio:.4f}) |
| `dflash2_select` | {avg_select:.1f} | {100*avg_select/avg_stage:.1f}% | shortlist/fallback; small |
| **Head stage total** | **{avg_stage:.1f}** | 100% | **{max_stage_share_pct:.2f}% of 47,130 us decode window (absolute ceiling)** |
| Draft block pass total | {avg_total:.1f} | - | 5 layers + head (graphs off for profiling) |

- Projection: shortlist Q8 GEMM ~{avg_head*row_ratio:.1f} us (saving ~{avg_head-avg_head*row_ratio:.1f} us)
  and top16 ~{avg_top*chunk_ratio:.1f} us (saving ~{avg_top-avg_top*chunk_ratio:.1f} us); total realistic
  saving ~{est_saving_us:.1f} us/window = **{est_speedup_pct:.2f}% overall decode speedup**. Absolute
  ceiling if the whole head stage were zero-cost = **{max_speedup_pct:.2f}%**.

## 3. Comparison against archived DSpark8 baseline and pre-registered gate

| Metric | Value |
|---|---:|
| Archived DSpark8 C8 engine tok/s (prior matched run) | {base_engine} |
| Archived DSpark8 C8 request tok/s | {a_c8['request_tok_s']} |
| Prior full-vocab DFlash2 C8 engine tok/s (same pack/200K) | {prev_b_engine} |
| Pre-registered per-task gate (>=1.05x baseline) | {gate_engine:.2f} tok/s |
| Speedup needed from prior full-vocab DFlash2 to gate | **+{gap_to_gate_pct:.2f}%** |
| Speedup needed just to match ungated DSpark8 baseline | +{gap_to_baseline_pct:.2f}% |
| Projected engine tok/s at realistic shortlist saving | {projected_optimistic:.2f} |
| Projected engine tok/s at theoretical head-free ceiling | {projected_max:.2f} |
| Gate result | **FAIL before implementation** |

- Therefore the profiling precondition ("confirm profiling establishes sufficient acceleration
  potential") is **not met**. Shortlist implementation, parity/shortlist validation, matched 200K
  candidate screen, and deployment were all skipped per the stop rule.

## 4. Production preservation and restore

- Maintenance window stopped production via `prod/inkling_ctl_basalt.py stop` at 01:54:25 after
  disabling repeating owner/soak tasks; restored via scheduled task `\\U71\\U71_Inkling_Owner` and
  health-ready in 17.3 s at 01:58:46.
- Post-restore verification: `verify_production.py --label r8_shortlist_restore` **10/10 PASS**;
  soak samples 2/2 healthy/SOAK_OK; router HTTP 200 `inkling_ready=true`.
- Preserved unchanged vs pre-window snapshot: production pack `DB26E45E...C526`, DFlash2 pack
  `66DC7334...3DE02`, production config, controller, health shim, launcher, rollback script, engine
  binary `2609A64D...F62296`. No production pack/config/wrapper changes; no deployment.
- Lease disarmed; `\\U71_R8Shortlist_RestoreWatchdog` unregistered; listeners only 8080/18090/18790;
  no candidate processes; `\\U71\\U71_Inkling_Owner` and `\\U71\\U71_Inkling_Soak` Ready.
- Continuous telemetry (`work/r8_shortlist/journal/telemetry.jsonl`, 20 s, PID {tel_summary.get('journal_pid', 'stopped at closeout')}):
  {tel_summary['samples']} samples {tel_summary['first_ts']} -> {tel_summary['last_ts']},
  {tel_summary['production_healthy_samples']} healthy, {tel_summary['planned_maintenance_unavailable_samples']}
  planned maintenance-unavailable samples ({tel_summary['planned_maintenance_first_last']}), and
  {tel_summary['parallel_build_health_timeout_samples']} 4 s telemetry health timeouts during the
  parallel `-j16` compile ({tel_summary['parallel_build_timeout_first_last']}) while the production
  process stayed up and answered longer-timeout checks; healthy immediately outside those intervals.
  GPU temp max {tel_summary['gpu_temp_c_max']} C, min free VRAM {tel_summary['gpu_free_mib_min']} MiB,
  min available RAM {tel_summary['avail_ram_gib_min']} GiB.

## 5. Artifacts and outcome

- **Winner:** DSpark8 incumbent retained; production endpoint 8080 / alias `inkling-2-mini-iq3s-200k`
  / context 237,568 unchanged.
- **Not implemented:** no SM86 shortlist patch, no SM100 guard removal/spoofing, no candidate binary,
  no candidate 200K benchmark, no deployment.
- **Published additively:** source profiling patch, build commands, profiling config, raw profile
  JSON, analysis, restore evidence, telemetry/journal snapshot, and this report on branch
  `dell-inkling-2-mini-r5`.
- **Sealed evidence:** `<R8>/evidence/R8_SHORTLIST_EVIDENCE_20261221.zip` (SHA-256 sidecar).
"""
open(os.path.join(W, "R8_SHORTLIST_PROFILE_REPORT.md"), "w", encoding="utf-8").write(md)
print(json.dumps({"avg": analysis["profile_run"]["averages_us"], "decode_window_us": decode_window_us,
                  "max_stage_pct": max_stage_share_pct, "est_saving_us": est_saving_us,
                  "est_speedup_pct": est_speedup_pct, "gate_engine": gate_engine,
                  "gap_to_gate_pct": gap_to_gate_pct, "gap_to_baseline_pct": gap_to_baseline_pct}, indent=1))
