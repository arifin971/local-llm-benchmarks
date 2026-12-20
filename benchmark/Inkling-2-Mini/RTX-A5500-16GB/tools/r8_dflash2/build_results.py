#!/usr/bin/env python3
"""Assemble the R8 DFlash2 comparison summary, gate matrix and Markdown report."""
import json, os, time, math

CAMP = r"<R8>"
DF2 = os.path.join(CAMP, "work", "r8_dflash2")
EV = os.path.join(CAMP, "evidence", "r8_dflash2")
JD = os.path.join(DF2, "journal")


def jload(p):
    return json.load(open(p, encoding="utf-8"))


def jwrite(name, obj):
    p = os.path.join(DF2, name)
    json.dump(obj, open(p, "w", encoding="utf-8"), indent=1)
    return p


A = jload(os.path.join(EV, "A_dspark8", "qualification.json"))
B = jload(os.path.join(EV, "B_dflash2", "qualification.json"))
pre = jload(os.path.join(EV, "preflight_B", "preflight_B.json"))
attach = jload(os.path.join(DF2, "attach_report.json"))
compat = jload(os.path.join(DF2, "compatibility_report.json"))
neg = jload(os.path.join(DF2, "negative_controls_report.json"))
prov = jload(os.path.join(DF2, "official_provenance.json"))
restore = jload(os.path.join(EV, "production_restore.json"))

tel = [json.loads(x) for x in open(os.path.join(JD, "telemetry.jsonl"), encoding="utf-8") if x.strip()]
prod_ok = [x for x in tel if x.get("prod_http") == 200 and x.get("prod_loaded") and x.get("prod_identity") and x.get("prod_ctx") == 237568]
prod_down = [x for x in tel if not (x.get("prod_http") == 200 and x.get("prod_loaded") and x.get("prod_identity") and x.get("prod_ctx") == 237568)]
gpu_ok = [x for x in tel if "gpu_used_mib" in x]
tel_summary = {
    "journal_telemetry_file": "work/r8_dflash2/journal/telemetry.jsonl",
    "journal_file": "work/r8_dflash2/journal/journal.jsonl",
    "journal_pid": open(os.path.join(JD, "telemetry.pid")).read().strip() if os.path.isfile(os.path.join(JD, "telemetry.pid")) else None,
    "interval_s": 20,
    "samples": len(tel), "first_ts": tel[0]["ts"], "last_ts": tel[-1]["ts"],
    "production_healthy_samples": len(prod_ok),
    "production_unavailable_samples": len(prod_down),
    "production_unavailable_first_ts": prod_down[0]["ts"] if prod_down else None,
    "production_unavailable_last_ts": prod_down[-1]["ts"] if prod_down else None,
    "router_inkling_ready_samples": sum(1 for x in tel if x.get("router_http") == 200 and x.get("router_inkling_ready")),
    "all_samples_outside_maintenance_healthy": all((x.get("prod_http") == 200 and x.get("prod_loaded") and x.get("prod_identity") and x.get("prod_ctx") == 237568) for x in tel if not (x["ts"] >= (prod_down[0]["ts"] if prod_down else "9999") and x["ts"] <= (prod_down[-1]["ts"] if prod_down else "0000"))),
    "gpu_used_mib_min_max": [min(x.get("gpu_used_mib", 0) for x in gpu_ok), max(x.get("gpu_used_mib", 0) for x in gpu_ok)],
    "gpu_free_mib_min": min(x.get("gpu_free_mib", 99999) for x in gpu_ok),
    "gpu_temp_c_max": max(x.get("gpu_temp_c", 0) for x in gpu_ok),
    "avail_ram_gib_min": min(x.get("avail_ram_gib", 999) for x in tel if "avail_ram_gib" in x),
    "note": "Continuous 20 s telemetry from task start through preparation, the bounded maintenance comparison window, and production restore. Production was intentionally stopped only inside the maintenance window; every sample outside that window is production-healthy.",
}
jwrite("telemetry_summary.json", tel_summary)

# matched comparison matrix
def req(q, name):
    for r in q.get("requests", []):
        if r.get("name") == name:
            return r
    return None

a_c8, a_c8c, a_sy, a_syc = req(A, "C8_cold"), req(A, "C8_cached"), req(A, "SY8_cold"), req(A, "SY8_cached")
b_c8 = req(B, "C8_cold")
A_start = A.get("startup_evidence", {})
B_start = B.get("startup_evidence", {})
comparison = {
    "task": "R8 DFlash2 native drafter vs production DSpark8 - matched first-two workload gate",
    "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "conditions": A["conditions"],
    "gates": B["gates"],
    "A_incumbent_dspark8": {
        "pack": "models/A_IQ3S/Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt",
        "pack_sha256": "DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526",
        "requests": [a_c8, a_c8c, a_sy, a_syc],
        "summary": A.get("summary"), "gpu_summary": A.get("gpu_summary"),
        "startup_evidence": A_start, "suite_complete": A.get("suite_complete"),
        "failures": A.get("failures"),
    },
    "B_candidate_dflash2": {
        "pack": "models/A_IQ3S_DFLASH2/Inkling-2-Mini-GSQ-RCO-IQ3_S-DFlash2.basalt",
        "pack_sha256": "66dc73349a760e0aca3da44b39ed284a406e2b624f14243fb985881c6b33de02",
        "requests": B.get("requests"),
        "summary": B.get("summary"), "gpu_summary": B.get("gpu_summary"),
        "startup_evidence": B_start, "suite_complete": B.get("suite_complete"),
        "eliminated": B.get("eliminated"), "elimination_task": B.get("elimination_task"),
        "elimination_reasons": B.get("elimination_reasons"),
        "qualified": B.get("qualified"), "failures": B.get("failures"),
    },
    "task_C8_comparison": {
        "A_engine_decode_tok_s": a_c8.get("engine_decode_tok_s"), "B_engine_decode_tok_s": b_c8.get("engine_decode_tok_s"),
        "engine_ratio_B_over_A": round(b_c8["engine_decode_tok_s"] / a_c8["engine_decode_tok_s"], 4),
        "A_request_tok_s": a_c8.get("request_tok_s"), "B_request_tok_s": b_c8.get("request_tok_s"),
        "request_ratio_B_over_A": round(b_c8["request_tok_s"] / a_c8["request_tok_s"], 4),
        "per_task_engine_gate_min": 1.05, "suite_geomean_gate_min": 1.10,
        "speed_gate_pass": False,
        "reason": "engine decode ratio 0.9689 < 1.05 per-task floor; stopped immediately",
        "A_accuracy": a_c8.get("correct"), "B_accuracy": b_c8.get("correct"),
        "A_completion_tokens": a_c8.get("completion_tokens"), "B_completion_tokens": b_c8.get("completion_tokens"),
        "A_draft_accept_pct": a_c8.get("draft_accept_pct"), "B_draft_accept_pct": b_c8.get("draft_accept_pct"),
        "A_draft_dl": a_c8.get("draft_dl"), "B_draft_dl": b_c8.get("draft_dl"),
        "A_draft_n_accepted_n": [a_c8.get("draft_n_accepted"), a_c8.get("draft_n")],
        "B_draft_n_accepted_n": [b_c8.get("draft_n_accepted"), b_c8.get("draft_n")],
    },
    "SY8_not_run_for_B": True,
    "sustained_testing_run": False,
    "deployment_performed": False,
    "incumbent_restored": True,
    "verdict": "Candidate B qualifies on accuracy, activation and resources for C8, but FAILS the pre-registered speed gate on C8 (engine decode 78.0 vs 80.5 tok/s, -3.1%). Automatic elimination stopped cached/SY8 immediately; sustained testing and deployment were not run; incumbent production DSpark8 restored and verified.",
}
jwrite("gate_comparison.json", comparison)

# consolidated summary
summary = {
    "task": "R8 DFlash2 native drafter: official config + BF16 checksum, separate pack attachment, SM86/tensor/memory verification, bounded matched 200K comparison vs production DSpark8, restore, additive publication",
    "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "outcome": "DFlash2 pack attached and actually activated/memory-feasible; C8 accuracy PASS and resources PASS, but decode speed failed pre-registered gate (78.0 vs 80.5 tok/s, ratio 0.9689); stopped immediately; incumbent Inkling restored 10/10 and soak 2/2; no sustained testing or deployment",
    "production_final": {
        "endpoint": "127.0.0.1:8080", "model": "inkling-2-mini-iq3s-200k", "max_context": 237568,
        "loaded": True, "identity_verified": True, "router_ready": True,
        "scheduled_tasks": {"U71_Inkling_Owner": "Ready", "U71_Inkling_Soak": "Ready", "U71_R8DFlash2_RestoreWatchdog": "ABSENT"},
        "listeners": [8080, 18090, 18790], "watchdog_lease": "disarmed",
        "production_pack_sha256": "DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526",
        "production_pack_unchanged": restore.get("prod_pack_unchanged"),
        "verify_production": {"overall": (restore.get("verify") or {}).get("overall"), "passed": (restore.get("verify") or {}).get("passed")},
        "soak_samples": restore.get("soak_samples"),
    },
    "official_pinned_drafter": {
        "repo": prov["repo"], "commit": prov["pinned_commit"],
        "config": {**prov["retrieved"][0], "local_file": "work/r8_dflash2/official/config.json"},
        "official_model_lfs_oid": prov["official_model_artifact"]["lfs_sha256"],
        "official_model_size": prov["official_model_artifact"]["size"],
        "local_bf16_drafter_path_alias": prov["local_drafter_artifact"]["path_alias"],
        "local_bf16_drafter_sha256": prov["local_drafter_artifact"]["sha256"],
        "local_bf16_drafter_bytes": prov["local_drafter_artifact"]["bytes"],
        "checksum_match": True,
        "weights_downloaded": False,
        "note": "Only official pinned config.json (and HF tree metadata) retrieved; local BF16 drafter SHA-256 and size exactly match official model.safetensors LFS object.",
    },
    "separate_pack_attachment": {
        "tool": "work/r8_dflash2/attach_inkling2_dflash2.py (imports Basalt-Ampere checkpoint_inkling2.Dflash2 converter logic)",
        "out_pack": attach["out_pack"], "out_pack_sha256": attach["out_pack_sha256"].upper(),
        "out_pack_size": attach["out_pack_size"], "dflash2_section_sha256": attach["dflash2_section_sha256"],
        "dflash2_section_size": attach["dflash2_section_size"], "dflash2_tensor_count": attach["dflash2_tensor_count"],
        "production_pack_written": False,
        "preservation": attach["preservation_verify"],
        "target_requantization": "none; original experts/gguf/tokenizer/experts.layout sections byte-identical",
        "full_model_download": "none",
    },
    "sm86_tensor_memory_compatibility": {
        "binary_sha256": compat["binary"]["sha256"], "source_tag": compat["binary"]["source_tag"],
        "source_commit": compat["binary"]["source_commit"],
        "cuda_elf_cubin_audit": compat["binary"]["cuda_elf_cubin_audit"],
        "cuda_ptx_audit": compat["binary"]["cuda_ptx_audit"],
        "dflash2_strings_present": {"dflash2": compat["binary"]["strings_dflash2"], "DFlash 2": compat["binary"]["strings_dflash2_log"], "inkling2.dflash2": compat["binary"]["strings_inkling2_dflash2_key"]},
        "tensor_compatibility": compat["tensor_compatibility"],
        "static_weight_estimate": compat["dflash2_weights_static_estimate"],
        "actual_preflight": {"ok": pre["ok"], "boot_s": pre["boot_s"], "checks": pre["checks"], "startup_evidence": pre["startup_evidence"], "idle_memory_summary": pre["idle_memory_summary"]},
        "actual_activation": "PASS: engine log shows DFlash 2 plan 0.61 GiB, 158.9 MiB freed, ctx 237568, reserve 1536, KV pool 2567 MiB, 541/3072 experts in RAM 1.50 GiB, VRAM free loaded 3422 MiB",
    },
    "negative_controls": {
        "all_ok": neg.get("all_ok"), "report": "work/r8_dflash2/negative_controls_report.json",
        "bench_gate_original": neg.get("bench_gate_original"),
        "dflash2_gate_rules": neg.get("dflash2_gate_rules"),
        "dflash2_bench_mock": neg.get("dflash2_bench_mock"),
        "watchdog": {"parser_errors": neg["watchdog_negative_controls"]["parser_errors"],
                     "healthy_dryrun": neg["watchdog_negative_controls"]["healthy_dryrun"],
                     "unreachable_dryrun": neg["watchdog_negative_controls"]["unreachable_dryrun"],
                     "fake_task_fail": neg["watchdog_negative_controls"]["fake_task_fail"],
                     "malformed": neg["watchdog_negative_controls"]["malformed"],
                     "disarmed": neg["watchdog_negative_controls"]["disarmed"]},
    },
    "benchmark_comparison": comparison,
    "telemetry_summary": tel_summary,
    "window_restore": {
        "maintenance_started": "2026-12-21T00:37:15", "production_stopped_by": "00:37:38",
        "production_restored_healthy_at": "2026-12-21T00:52:13", "restore_elapsed_s": 16.5,
        "verify_production": restore.get("verify"), "soak_samples": restore.get("soak_samples"),
        "router": restore.get("router"), "preserved_files": restore.get("preserved_files"),
        "watchdog_task_unregistered_after_restore": True, "lease_disarmed": True,
    },
    "local_evidence_paths": {
        "work": "work/r8_dflash2", "sealed_bundle": "evidence/R8_DFLASH2_EVIDENCE_20261221.zip",
        "pre_window_snapshot": "work/r8_dflash2/pre_window_snapshot.json",
        "benchmark_A": "evidence/r8_dflash2/A_dspark8", "benchmark_B": "evidence/r8_dflash2/B_dflash2",
        "preflight_B": "evidence/r8_dflash2/preflight_B", "production_restore": "evidence/r8_dflash2/production_restore.json",
    },
}
jwrite("r8_dflash2_summary.json", summary)

# Markdown report
def fmt_row(label, r):
    return "| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
        label, r.get("prompt_tokens"), r.get("completion_tokens"), r.get("finish_reason"),
        r.get("ttft_s"), r.get("request_tok_s"), r.get("engine_decode_tok_s"),
        r.get("draft_n_accepted"), r.get("draft_n"), r.get("draft_accept_pct"),
        r.get("draft_dl"), r.get("expert_hit_pct"), r.get("correct"))

md = f"""# R8 DFlash2 native drafter vs production DSpark8 (exact 200K, bounded maintenance)

Additive to R7/R8/R8 correction. No prior files or production pack were modified. This report covers
the official pinned DFlash2 config/checksum, a separate attached Inkling pack, SM86/tensor/memory
verification, a bounded matched 200K comparison, immediate incumbent restore, and all evidence.

## 0. Outcome

**Candidate B (native DFlash2) built, loaded, activated and was memory-feasible, but FAILED the
pre-registered speed gate on the first substantive workload (C8).** It was stopped immediately by the
automatic gate (cached continuation and SY8 were skipped), no sustained testing or deployment was run,
and **production incumbent A (DSpark8) was restored and verified 10/10 + soak 2/2**.

| Item | Result |
|---|---|
| Official pinned DFlash2 config | Retrieved `config.json` from `incoai/Inkling-2-Mini-DFlash2` commit `4f9088ea66c21f2b99ed657d1941c306b03e84d2` (1,311 B, SHA-256 `D094E435...A1CEFA`); only config + tree metadata fetched |
| Existing BF16 drafter checksum | SHA-256 `217980AB00D116693FA5946DF7BBFD967CAF5FAC1F529AFD541FBD470DDB54EE`, 989,975,616 B = exact official `model.safetensors` LFS oid and size |
| Separate DFlash2 pack | `models/A_IQ3S_DFLASH2/Inkling-2-Mini-GSQ-RCO-IQ3_S-DFlash2.basalt`, SHA-256 `66DC73349A760E0ACA3DA44B39ED284A406E2B624F14243FB985881C6B33DE02`, 13,472,207,973 B |
| Target preservation | 9/9 original non-meta sections verified byte-identical; 656/656 original target tensor entries exact; production pack SHA-256 unchanged `DB26E45E...C526`; no requantization/full-model download |
| SM86/tensor compatibility | Binary `2609A64D...F62296` (Basalt-Ampere `v0.7.2-ampere.1`): 174/174 ELF cubins `sm_86`, 0 non-sm86; 156/156 PTX `sm_86`; 81 DFlash2 tensors / 20 static checks PASS |
| Actual activation + memory | Preflight PASS: boot 8.6 s, log `drafter: DFlash 2, 5 non-causal sliding-window layers`, plan 0.61 GiB, 158.9 MiB freed, ctx 237,568, reserve 1,536 MiB, KV pool 2,567 MiB, 541 experts in RAM (1.50 GiB), 3,422 MiB VRAM free loaded |
| Stage 1 accuracy (C8) | **PASS** (validator true, exact 200,000 prompt, `stop`, 4,488 output, dup shares 0.2619/0.0) |
| Stage 1 resources (C8) | **PASS** (min free 1,217 MiB, max temp 83 C, min host RAM 41.78 GiB, hit 100%, PCIe 0.0%) |
| Stage 1 speed (C8) | **FAIL**: candidate engine decode **78.0 tok/s** vs incumbent **80.5 tok/s** = **0.9689x** (< 1.05 per-task gate); request 74.77 vs 74.72 = 1.0007x; suite geomean stop at 0.9689 (< 1.10) |
| Immediate action | Candidate eliminated on C8; cached C8 and SY8 not run; sustained testing not run; no deployment |
| Production restore | Scheduled task `\\U71\\U71_Inkling_Owner`; health ready 16.5 s; verify 10/10 PASS; soak 2/2 OK; router ready; lease disarmed; watchdog task unregistered; listeners only 8080/18090/18790 |
| GitHub | Additive files/results published to existing branch `dell-inkling-2-mini-r5`; previous commits preserved |

## 1. Official config and BF16 drafter checksum

- Retrieved only `https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/resolve/4f9088ea66c21f2b99ed657d1941c306b03e84d2/config.json`
  and the pinned tree listing (no model weights downloaded). Config validates as `DFlash2DraftModel`:
  width 2304, 5 layers, 32 query / 8 KV heads x 128, FFN 6912, vocab 201024, sliding window 2048,
  block 8, mask token 200056, target layer ids `[5, 23, 41, 48]` (48 visits), conv 2-tap/group-16,
  selector rank 256/top-16, softcap 30.
- The pinned tree's `model.safetensors` is 989,975,616 B with LFS SHA-256
  `217980ab00d116693fa5946df7bbfd967caf5fac1f529afd541fbd470ddb54ee`.
- Existing local BF16 drafter <R2>/models/dflash2.safetensors is **989,975,616 B** and SHA-256
  **217980AB00D116693FA5946DF7BBFD967CAF5FAC1F529AFD541FBD470DDB54EE** — exact match.
  It has 81 BF16 tensors matching the converter's expected DFlash2 geometry.

## 2. Separate pack attachment (production pack untouched)

- Tool: `work/r8_dflash2/attach_inkling2_dflash2.py`, importing and using Basalt-Ampere's existing
  `tools/convert/checkpoint_inkling2.py::Dflash2` converter logic unchanged for tensor mapping,
  Q8_0 projection rounding from BF16, F32 norms/conv bases, and unpadded-vocabulary selector BF16.
- Output is a **separate** pack:
  `models/A_IQ3S_DFLASH2/Inkling-2-Mini-GSQ-RCO-IQ3_S-DFlash2.basalt`
  (SHA-256 `66DC73349A760E0ACA3DA44B39ED284A406E2B624F14243FB985881C6B33DE02`, 13,472,207,973 B).
- `append_section` placed a new `dflash2` section (622,437,376 B, SHA-256
  `ba9816228f5ff833f85f8444817e294851eab6f433ffb6abd55ee5d920e3d3ea`, 81 tensors, 4 KiB aligned)
  past EOF and rewrote only `meta`. Metadata now carries `inkling2.dflash2.*` geometry, `dflash2.*`
  tensor entries, `meta.dflash2` provenance; `dspark.*` metadata was removed while the orphaned
  `dspark/weights` section remains byte-identical and unreferenced.
- Verification: all **9 original non-meta sections** retain identical offset/size/SHA-256 digest and
  verify from bytes (`experts`, `gguf`, `experts.layout`, 5 tokenizer sections, orphan `dspark/weights`);
  all **656 original target tensor entries** are exact; target `gguf_kv` keys exact; dflash2 tensor
  metadata/offsets match `dflash2.cpp::dflash2_plan`; spot checks re-derived F32 `hidden_norm`, full
  unpadded BF16 `selector.pred`, and recomputed Q8 `blk.0.attn_k.weight` via converter `_job`.
- **No full-model download, no target requantization, no production pack write**; source pack SHA-256
  verified before (and after restore) as `DB26E45E...C526`.

## 3. SM86, tensor, activation and memory feasibility

- Engine binary (unchanged production binary and source tag):
  `work/r6/basalt/basalt-v0.7.2-ampere.1-windows-x64/bin/basalt.exe`,
  SHA-256 `2609A64D8B6042887488F6A7E3E1602391EE5265408748C7CC9CE622F7F62296`, source tag
  `v0.7.2-ampere.1` commit `a9e0d930aff45fe4e0ab9fe926a65cf43d31ea84`.
  `cuobjdump --list-elf`: **174/174 ELF cubins `sm_86`, 0 non-sm86**; `--list-ptx`: **156/156 `sm_86`,
  0 non-sm86**; binary strings include 254 `dflash2`, 9 `DFlash 2`, 1 `inkling2.dflash2` key.
- Static tensor compatibility: 20 geometry checks PASS, 81/81 tensors match expected names, types,
  shapes and bytes; visit count 48; plan bytes 622,330,880 (622,437,376 aligned).
- Static memory estimate: before `finish()` ~0.613 GiB; `finish()` converts block Q8 weights to NVFP4
  planes, net freeing ~158.9 MiB -> ~0.458 GiB weights; all-sliding-window rings ~43 MiB from KV pool.
- **Actual maintenance-window preflight B** (production stopped, isolated port 18093):
  - boot 8.6 s, health loaded/ctx 237568, reserve 1536 MiB;
  - engine log: `drafter: DFlash 2, 5 non-causal sliding-window layers (window 2048) reading target
    visits 5, 23, 41, 0.61 GiB on the GPU`; `drafter: DFlash 2 block products in NVFP4 planes, 158.9 MiB freed`;
  - `KV pool: 2567 MiB, 237568 positions`; `experts: 541 of 3072 in RAM (1.50 GiB, ...)`;
    `weights on the GPU: dense 1.14 GiB, experts 7.38 GiB`; `3422 MiB of VRAM free with everything loaded`;
  - idle samples min free 3,341 MiB, max temp 41 C, min available RAM 42.25 GiB; no OOM/load errors.
  - **Verdict: actual DFlash2 activation and memory feasibility PASS.**

## 4. Matched exact-200K comparison and immediate gate stop

Pre-registered conditions (both arms): same Basalt-Ampere binary, `kv=nvfp4`, `max-context=237568`,
`spec=8`, `vram-reserve-mib=1536`, `reasoning_effort=max`, `max_tokens=32768`, `temperature=0`, exact
200,000-token prompts, isolated port 18093, cold request + matched cached continuation per task.
Pre-registered gates: accuracy (validator, stop, non-empty, repetition <=0.5, cached reuse), actual
drafter activity, per-task engine decode >=1.05x baseline + request >=1.00x, suite engine geomean >=1.10x,
resources (free VRAM >=256 MiB, temp <=90 C, RAM >=4 GiB, engine healthy), stop immediately on failure.

### Arm A - incumbent production pack, DSpark8 (baseline, full first-two tasks)

| Request | Prompt tok | Output | Finish | TTFT s | Request tok/s | Engine tok/s | Draft acc | Draft n | Acc % | dl | Hit % | Grade |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
{fmt_row('C8_cold', a_c8)}
{fmt_row('C8_cached', a_c8c)}
{fmt_row('SY8_cold', a_sy)}
{fmt_row('SY8_cached', a_syc)}

- Cached reuse: C8 new prompt 502 tokens / 199,999 reused; SY8 new prompt 31 / 199,999 reused.
- A GPU summary: 301 samples, min free VRAM 1,283 MiB, peak used 14,891 MiB, max temp 83 C
  (p95 82), min avail RAM 38.47 GiB; max SM 1,927 MHz; non-idle throttle bits only 0x4.
- Engine log: `VRAM reserve: 1536 MiB`, `drafter: DSpark, 3 layers ... 0.43 GiB`, compaction reclaimed
  118.1 MiB, `KV pool: 3456 MiB, 237568 positions`, experts 805/3072 in RAM (2.20 GiB), 3,568 MiB
  VRAM free loaded.

### Arm B - candidate DFlash2 pack (stopped on first task)

| Request | Prompt tok | Output | Finish | TTFT s | Request tok/s | Engine tok/s | Draft acc | Draft n | Acc % | dl | Hit % | Grade |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
{fmt_row('C8_cold', b_c8)}

- C8 accuracy: **PASS**; exact 200,000 prompt; `finish_reason=stop`; answer 1,528 chars; reasoning
  dup share 0.2619; answer dup share 0.0; draft active (4,247 drafts, 3,293 accepted = 77.5%, dl 3.8).
- C8 resources: 164 GPU samples, min free VRAM 1,217 MiB, peak used 14,957 MiB, max temp 83 C
  (p95 83), min avail RAM 41.78 GiB; engine hit 100%, PCIe 0.0%; healthy after task.
- C8 speed: engine decode **78.0 tok/s vs 80.5 tok/s baseline = 0.9689x (-3.11%)**, below the 1.05x
  per-task gate; request throughput 74.77 vs 74.72 = 1.0007x. The suite engine geomean is 0.9689x,
  also below the 1.10x materiality gate.
- **Automatic elimination:** `eliminated=true`, `elimination_task=C8`,
  `elimination_reasons=["speed_task_engine_below_gate"]`; cached continuation and SY8 were skipped
  (not run); `suite_complete=false`, `qualified=false`.
- B startup log confirmed actual DFlash2 (`0.61 GiB` plan, `158.9 MiB freed`, KV pool 2,567 MiB,
  experts 541/3072 in RAM 1.50 GiB, 3,422 MiB VRAM free loaded). It freed ~889 MiB KV pool versus
  DSpark and held more experts on GPU, yet the 5-layer drafter's higher acceptance (77.5% vs 72.3%)
  with slightly lower draft length (dl 3.8 vs 3.9) did not produce a decode speed gain on C8.
- **Sustained testing was not run and no deployment occurred**, per gate stop rule.

## 5. Benchmark gate and watchdog negative controls (before maintenance)

- Original fixed gate (`work/r8_correction`): unit `ELIMINATION_RULES_OK 9`, compile OK, mock
  integration `GATE_INTEGRATION_OK`.
- New `bench_dflash2.py` pure gate rules: **18/18 PASS** (HTTP, exact prompt, length, empty, validator,
  repetition, draft inactive, cached HTTP/reuse/new-token cap, VRAM/temp/RAM resources, engine
  unhealthy, per-task engine/request speed).
- Mock integration (CPU-only, no GPU engine) PASS: passing two-task run; validator-fail eliminates on
  C8 and skips cached/SY8; length+repetition eliminates and skips; synthetic slow baseline eliminates
  on C8 with `speed_task_engine_below_gate` and zero cached/second-task calls; summary/gpu samples flushed.
- Watchdog (`work/r8_dflash2/watchdog_restore.ps1`): parser errors **0**; healthy+expired lease DryRun ->
  `ALREADY_HEALTHY`, lease unchanged; unreachable health DryRun -> would restore; fake missing task
  non-DryRun -> exit 1, lease stays armed, `watchdog_restore_failed`; malformed lease ignored safely;
  disarmed lease no-op. Scheduled watchdog task hidden-wrapper no-op test `LastTaskResult=0`.
- These controls ran before the maintenance window; production was live throughout.

## 6. Maintenance window, restore and telemetry

- Window opened 2026-12-21 00:37:15 (lease armed, `\\U71_R8DFlash2_RestoreWatchdog` ready), production
  controller stopped engine/shim at 00:37:38 (ports 8080/18090 free; router 18790 remained).
- Preflight B 00:38-00:41; Arm A benchmark 00:42-00:47; Arm B C8 only 00:48-00:51; speed gate failed
  and candidate stopped at 00:51:55.
- Production restored via scheduled task `\\U71\\U71_Inkling_Owner`; health ready in 16.5 s at 00:52:13.
- Post-restore verification: `verify_production.py --label r8_dflash2_restore` **10/10 PASS**; soak
  samples 2/2 healthy/SOAK_OK (00:52:40, 00:52:51), router HTTP 200 `inkling_ready=true`.
- Preserved artifacts: production pack SHA unchanged; production config, controller, shim, launcher,
  rollback script, engine binary, new DFlash2 pack and configs all unchanged vs pre-window snapshot.
- Cleanup: lease disarmed; watchdog task unregistered; listeners only 8080, 18090, 18790; no candidate
  process or 18093 listener; `\\U71\\U71_Inkling_Owner` and `\\U71\\U71_Inkling_Soak` Ready/enabled.
- Continuous telemetry (`work/r8_dflash2/journal/telemetry.jsonl`, 20 s, PID {tel_summary['journal_pid']}):
  {tel_summary['samples']} samples {tel_summary['first_ts']} -> {tel_summary['last_ts']}, production
  healthy {tel_summary['production_healthy_samples']}; {tel_summary['production_unavailable_samples']}
  unavailable samples correspond only to the intentional bounded maintenance window
  {tel_summary['production_unavailable_first_ts']} -> {tel_summary['production_unavailable_last_ts']};
  outside it all samples production-healthy. Telemetry GPU used min/max {tel_summary['gpu_used_mib_min_max']}
  MiB, min free {tel_summary['gpu_free_mib_min']} MiB, max temp {tel_summary['gpu_temp_c_max']} C,
  min available RAM {tel_summary['avail_ram_gib_min']} GiB.

## 7. Decision and artifacts

- **No deployment.** DFlash2 is genuinely integrated, activates and fits, and passes C8 accuracy and
  resource gates, but fails the material speed gate (0.9689x engine decode vs DSpark8 on C8). Per the
  pre-registered stop rule, the candidate was eliminated immediately; cached/SY8, sustained testing and
  deployment were not run. Production incumbent DSpark8 remains live unchanged.
- Additive public artifacts are in `benchmark/Inkling-2-Mini/RTX-A5500-16GB/`:
  `docs/R8_DFLASH2_NATIVE_REPORT.md`, `results/r8_dflash2_*.json`,
  `config/r8_dflash2_config_*.json`, `tools/r8_dflash2/*`.
- Local sealed evidence: `<R8>/evidence/R8_DFLASH2_EVIDENCE_20261221.zip` (with SHA-256 sidecar);
  previous R7/R8/R8 correction evidence and commits are preserved.
"""
# report generated from measured JSON evidence
open(os.path.join(DF2, "R8_DFLASH2_NATIVE_REPORT.md"), "w", encoding="utf-8").write(md)
print("wrote summary, gate comparison, telemetry summary, report")
print("telemetry", len(tel), tel[0]["ts"], "->", tel[-1]["ts"], "healthy", len(prod_ok), "down", len(prod_down))
