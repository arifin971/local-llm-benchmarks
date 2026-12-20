#!/usr/bin/env python3
"""Build R8 correction feasibility assessment, benchmark/watchdog reports and markdown."""
import json, os, time, hashlib

CAMP = r"<R8>"
RC = os.path.join(CAMP, "work", "r8_correction")
JOURNAL_DIR = os.path.join(CAMP, "work", "r8", "correction_journal")
R8 = os.path.join(CAMP, "work", "r8")

def wj(name, obj):
    p = os.path.join(RC, name)
    json.dump(obj, open(p, "w", encoding="utf-8"), indent=1)
    return p

# ---------------- telemetry summary ----------------
tel_path = os.path.join(JOURNAL_DIR, "telemetry.jsonl")
tel = [json.loads(x) for x in open(tel_path, encoding="utf-8") if x.strip()]
prod_ok = sum(1 for x in tel if x.get("prod_http") == 200 and x.get("prod_loaded") and x.get("prod_identity") and x.get("prod_ctx") == 237568)
router_ok = sum(1 for x in tel if x.get("router_http") == 200 and x.get("router_inkling_ready"))
tel_summary = {
    "journal_file": "work/r8/correction_journal/telemetry.jsonl",
    "journal_pid": open(os.path.join(JOURNAL_DIR, "telemetry.pid")).read().strip() if os.path.isfile(os.path.join(JOURNAL_DIR, "telemetry.pid")) else None,
    "interval_s": 20,
    "samples": len(tel), "first_ts": tel[0]["ts"], "last_ts": tel[-1]["ts"],
    "production_healthy_samples": prod_ok, "router_inkling_ready_samples": router_ok,
    "production_uptime_pct_during_assessment": round(100.0 * prod_ok / max(1, len(tel)), 2),
    "gpu_used_mib_min_max": [min(x.get("gpu_used_mib", 0) for x in tel), max(x.get("gpu_used_mib", 0) for x in tel)],
    "gpu_free_mib_min": min(x.get("gpu_free_mib", 99999) for x in tel),
    "gpu_temp_c_max": max(x.get("gpu_temp_c", 0) for x in tel),
    "avail_ram_gib_min": min(x.get("avail_ram_gib", 999) for x in tel),
    "note": "Continuous journal kept throughout source feasibility preparation; no benchmark requests, no GPU engine launch, no production stop/restart was issued.",
    "compute_only_notes": "The only GPU-touching commands were read-only nvidia-smi telemetry queries; no CUDA kernel/model test or benchmark was run.",
}
wj("telemetry_summary.json", tel_summary)

# ---------------- item 1 data (from GGUF inspection) ----------------
active_rows = {
    "metadata": {"general.architecture": "qwen4exp", "block_count": 41, "nextn_predict_layers": 1,
                 "expert_count": 256, "expert_used_count": 8},
    "loader_behavior": "blk.40 (30 tensors, 408 MiB experts) is reported as unused/ignored by the running Betelgeuse binary (nextn/MTP layer); model.hparams.n_layer()=40 and fixed-layout gate checks 40 mapped layers.",
    "active_layers": [0, 39],
    "active_layer_count": 40,
    "active_layouts": {
        "layers_0_4": {"gate_up_down": ["IQ4_XS", "IQ4_XS", "Q5_K"], "count": 5,
                        "per_layer_mib": 448.0, "group_mib": 2240.0,
                        "per_expert_bytes": {"gate": 557056, "up": 557056, "down": 720896}},
        "layers_5_39": {"gate_up_down": ["IQ4_XS", "IQ4_XS", "IQ4_XS"], "count": 35,
                         "per_layer_mib": 408.0, "group_mib": 14280.0,
                         "per_expert_bytes": {"gate": 557056, "up": 557056, "down": 557056}},
    },
    "active_experts_total_mib": 16520.0,
    "mtp_layer_40_unused_mib": 408.0,
    "grouping_observed_from_source": [
        {"layers": [0, 1, 2, 3, 4], "layout": "IQ4_XS/IQ4_XS/Q5_K", "host_mib": 2240.0, "slots_max": 1280},
        {"layers": [5, 6, 7, 8, 9, 10, 11, 12, 13, 14], "layout": "IQ4_XS/IQ4_XS/IQ4_XS", "host_mib": 4080.0, "slots_max": 2560},
        {"layers": [15, 16, 17, 18, 19, 20, 21, 22, 23, 24], "layout": "IQ4_XS/IQ4_XS/IQ4_XS", "host_mib": 4080.0, "slots_max": 2560},
        {"layers": [25, 26, 27, 28, 29, 30, 31, 32, 33, 34], "layout": "IQ4_XS/IQ4_XS/IQ4_XS", "host_mib": 4080.0, "slots_max": 2560},
        {"layers": [35, 36, 37, 38, 39], "layout": "IQ4_XS/IQ4_XS/IQ4_XS", "host_mib": 2040.0, "slots_max": 1280},
    ],
    "hardcoded_gate": "src/llama-moe-cache.cpp:875 (groups max 10 layers same layout) and :891-895 require groups.size()==4, every group 10 layers, ref types IQ4_XS/IQ4_XS/Q4_K, n_scalar==0, host_bytes==4160 MiB; Fable produces 5 groups (5/10/10/10/5) with IQ4_XS/IQ4_XS/Q5_K and IQ4_XS/IQ4_XS/IQ4_XS, so gate rejects.",
    "generalization_required": [
        "Do NOT remove/bypass gate: replace with metadata-driven validator: active cached layers == hparams.n_layer() == 40 (exclude MTP layer 40), each active layer has 3 contiguous host expert tensors with ne[2]==256, nb[2]<=1 MiB, supported quant types, and VMM-unscaled requirement n_scalar==0; validate per-group host_bytes against sum of actual tensors instead of 4160 MiB magic.",
        "Core PIN-mode group machinery is already layout-aware: llama-moe-cache.cpp group holds ref/layers/banks, alloc_size/alloc_dyn_size and bank views use g.ref tensor type/shape; VMM allocation/resize/estimate loops over groups with per-group bank_bytes (resize_vmm iterates all groups). layout file 40x256 remains valid for active layers 0..39.",
        "Selective backing (non-PIN FILE/TIER1, init_layout ~:1495+) builds one sel_back.proj_off/proj_bytes/expert_bytes from groups[0].ref and uses it for every layer; mixed Q5_K-down (720896 B/expert) vs IQ4_XS-down (557056 B/expert) breaks offsets/staging. Must be per-group/per-layout or force PIN explicitly.",
        "BEL_EXPERT_PULL=1 (device_pull, init_layout ~:1424-1465) hardcodes 10 layers/group: for(i<10), state.owner[2560], state.host[2560], l.pull group index; 5-layer groups/5 groups would overrun/omit layers. Generalize directory per group/layer or disallow device_pull for mixed groups.",
        "resize_vmm applies one dyn slot count to all groups; per-group bank_bytes differ, so floor/min_prefill_dyn_slots/max_safe_prefill_ubatch and VMM total budget must be computed/validated per group.",
        "Requires GPU correctness/qualification (PIN, TIER1, VMM resize, parity vs standard MoE cache at short and 200k exact prompts) before any promotion; not run in this correction."
    ],
    "verdict": "STATICALLY FEASIBLE without weight modification, but the gate is only one of several non-uniform assumptions; implementation + GPU correctness qualification required. Not a gate-bypass; no GPU window authorized."
}

feas = {
    "campaign": "R8 correction - source-level feasibility assessment",
    "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "scope": "Source-level feasibility only. No R8 benchmark re-run, no GPU maintenance window, production kept live.",
    "production_reference": {
        "model": "Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt", "alias": "inkling-2-mini-iq3s-200k",
        "pack_sha256": "DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526",
        "basalt_ampere_version": "v0.7.2-ampere.1", "context": 237568,
        "existing_baseline": "R7 matched screen: 78.9 engine / 73.54 request tok/s, TTFT 122.2 s, 3/3 cold validators; preserved as-is."
    },
    "items": {
        "1_vmm_mixed_layout_expert_banks": {
            "verdict": "statically feasible with source generalization; not implemented/GPU-qualified; no gate bypass",
            "source": ["Betelgeuse/src/llama-moe-cache.cpp: group struct ~368-400, grouping ~875, hard gate ~891-895, alloc/init_layout ~979-1550, resize_vmm ~2748-2799, estimate_device_dyn_bytes ~2863", "Betelgeuse/src/llama-context.cpp:1320 BEL_EXPERT_LAYOUT requires --moe-cache-mib"],
            "data": active_rows,
            "blockers_to_gpu_test": active_rows["generalization_required"],
        },
        "2_qsa_layer_streaming_corruption": {
            "verdict": "root cause identified in source; correctness-critical fix required; currently unsafe -> keep BEL_QSA_LAYER_STREAM=0",
            "symptom_r8": "With default layer streaming ON, 48k/64k/200k prompts lost prompt context/task comprehension; BEL_QSA_LAYER_STREAM=0 restored correctness and gave C8 PASS at 200k in R8.",
            "root_cause": [
                "src/models/qwen4exp.cpp:1459-1464 enables layer_stream only for NVFP4 LONG (n_kv>32768 dense=false) n_tokens>=256; calls store->ensure_layer_buffers(); then appends fresh rows and dequants/attends from store layer buffers; writeback at ~1580.",
                "FAST/dense prefix (<32768 KV) appends via qwen4_host_store -> store::write_rows (qwen4exp.cpp:1050-1074; qsa-host-store.cu:2096). write_rows scatters rows into GPU hot slot_ptr(s), sets slot.dirty_rows, and only updates host history when flush_slot() evicts or store::flush() is called (qsa-host-store.cu:1370, 2222); it ends with p.sync_stream, not a host flush.",
                "Compact gather path sees hot hits correctly: store::gather (qsa-host-store.cu:2229) checks p.hit(b) and uses slot_ptr(s)+offset, so BEL_QSA_LAYER_STREAM=0 is correct.",
                "Layer-stream load_layer (qsa-host-store.cu:1647-1699) calls p.prepare() and then read_history(host history) for [0, first_cell) with NO check of hot slots and NO flush_slot; with --kv-hot-mib 256 the FAST prefix rows for 10 QSA layers at <=32768 cells = 32768*576*10 = 180 MiB < 256 MiB, so zero evictions occur and host history is zero/stale at the 32768 transition.",
                "writeback_layer_rows (qsa-host-store.cu:1779-1834) writes newly appended rows via write_rows into hot slots again; unless evicted, the next ubatch load_layer also misses every prior layer-stream writeback. This explains systematic corruption with large hot cache and why earlier small-hot (16 MiB) tests masked it through eviction."
            ],
            "required_fix": [
                "Before read_history in load_layer (classic AND resident branches), flush every dirty hot slot intersecting [0, first_cell) — simplest correct implementation: flush all dirty hot slots via flush_slot under the existing prepare/lease discipline before loading.",
                "Make layer-stream writeback durable for the next load_layer: either write-through to host history bypassing hot slots, or flush the written hot slots immediately (preserving generations/dirty tracking); do not skip store hot-cache invariants.",
                "Add regression test to test-qsa-host-store/unit: hot cache large enough to hold FAST prefix, run FAST prefix append -> layer_stream load(prefix)+append/attend/writeback -> compare layer buffer bytes/gather output to compact path across >=32768 transition; then run bounded 200k exact prompt correctness test only in an authorized window."
            ],
            "materiality": "Once fixed and verified, layer streaming is a documented prefill optimization (q3.12: 1507 tok/s incremental vs 1199 compact at 64k; docs: ub 4096/8192 probe-gated). Currently not correct, so not authorized.",
            "blockers_to_gpu_test": ["source fix not applied/compiled/tested", "requires GPU host-store regression + 200k correctness test; no window authorized"]
        },
        "3_gdn_batched_verification_recurrent_replay": {
            "verdict": "unresolved correctness blocker; keep sequential verification / no-drafter fallback",
            "source": ["common/common.h:430-463 need_n_rs_seq returns draft.n_max (DFlash2 n_max=7)", "src/llama-context.cpp:897-904 rs_replay=true when n_rs_seq>0 for qwen4exp", "src/llama-memory-recurrent.cpp:725-729 rs_max/rs_pend rule", "src/models/delta-net-base.cpp:137-197 build_conv_state_replay, 200-281 build_recurrent_attn_replay", "ggml/src/ggml-cuda/gated_delta_net.cu:27-139 replay template loop, 375-528 dispatch", "ggml/src/ggml-cuda/gated-delta-net-mma.cu:437-509 tensor-core gdn_single path", "common/common.cpp:1295-1300 sequential DFlash2 forces n_rs_seq=0"],
            "analysis": [
                "Batched DFlash2 verification needs rollback of rejected draft rows. With rs_replay=true, target state stores committed state plus pending k/v/g/beta inputs; build_conv_state_replay reconstructs conv input via rep_cols window selection; build_recurrent_attn_replay passes pending slices and keep flag; gated_delta_net_cuda<replay=true> replays pending tokens in a separate template loop before new tokens and conditionally writes pre-token state (keep) rather than final state (because the batch remains pending for future rollback).",
                "Non-equivalence sources: (a) replay loop is a distinct template instantiation from the normal update loop (different codegen/FMA/rounding); (b) conv state window/pending concatenation and ssm-conv argument path differ from clean single-token decode; (c) q3.3 recorded first divergence at conv_output_raw-0 max_abs=1.77e-4 and logit delta up to 1.81 (same argmax in fixture, but unresolved); (d) R8 server-level fresh vs snapshot replay reproduced greedy flip, and C batched greedy outputs diverged from B ordinary greedy outputs; (e) prefill n_tokens>=64 uses a different tensor-core chunked GDN kernel (gated-delta-net-mma) with no bitwise parity to vector decode; (f) host-backed QSA does not support full llama_state_seq save/restore, so full checkpoints are unavailable.",
                "Candidate fixes: replace input-replay with exact state snapshots (kernel already has keep_rs_t snapshot slots for GDN state; conv state snapshots also needed; measured llama_recurrent_snapshot size 66,159,340 B ~63.1 MiB; 8 slots ~505 MiB VRAM — tight on 16GB A5500) OR refactor replay/new-token arithmetic into one shared inline routine with identical rounding/conv construction and add bitwise parity tests for batch 1..8, pending 0..7, rollback suffixes; requires implementation + GPU qualification."
            ],
            "safe_fallback": "Sequential DFlash2 verification (--spec-verify sequential) or no drafter: common.cpp forces n_rs_seq=0, no replay buffers; B ordinary snapshots-off full-reprocess fallback verified exact in prior R8.",
            "blockers_to_gpu_test": ["requires kernel/source implementation and bitwise parity tests; unresolved numerical contract; not a small source-only change"]
        },
        "4_context_237568_gpu_kv_expert_residency": {
            "verdict": "host-backed 237,568 fits with modest tuning; GPU-resident/VMM improvements require items 1-2 + bounded GPU qualification",
            "formulas": {
                "qsa_layers": 10, "nvfp4_row_bytes": 576, "context_cells": 237568,
                "history_mib": round(10 * 237568 * 576 / 1048576, 2),
                "host_metadata_mib": round((10 * ((237568 + 15)//16) * 16 + 1820*40 + 10*237568*9) / 1048576, 2),
                "dma_pinned_staging_mib_formula": "588*C + hot_bytes + 9216",
                "dma_pinned_staging_mib_at_C_no_hot": round((588*237568 + 9216) / 1048576, 2),
                "host_mib_minimum_with_256m_hot": round((10*237568*576 + (588*237568 + 256*1048576 + 9216) + 10*((237568+15)//16)*16 + 1820*40 + 10*237568*9) / 1048576, 1),
                "current_config": {"kv_host_mib": 3072, "kv_hot_mib": 256, "moe_cache_mib": 5120, "ctx": 262144},
                "recommendation_if_test_authorized": {"kv_host_mib": "1792-2048 (saves ~1.0-1.25 GiB pinned host RAM versus 3072, still covers ~1461 MiB history+metadata+staging baseline plus margin)", "kv_hot_mib": "512 MiB (+256 MiB VRAM, 39.2% of 10x237568 rows vs 19.6% at 256 MiB); 768 MiB (+512 MiB) is upper bound given current min free 2360 MiB at 262144", "ctx": 237568},
            },
            "expert_residency": {
                "active_experts_mib": 16520.0,
                "current_screen_dynamic_cache_mib": 5120, "current_hit_pct_screen": 94.35, "current_h2d_mib_screen": 5335.0,
                "vmm_permanent_bank_hot100_mib": 6453.1, "vmm_min_dynamic_floor_mib": 1267.5, "vmm_total_min_mib": 7720.6,
                "vmm_hot80_perm_mib": 5162.5, "vmm_hot80_total_min_mib": 6430.0,
                "note": "Per-group slot sizing uses slot bytes: layer group Q5_K=1.75 MiB/expert slot (448/256), IQ4_XS=1.59375 MiB/expert slot (408/256); perm=sum(layers*hot_per_layer*slot_bytes); dyn floor=156 slots/group * slot_bytes (min_prefill_dyn_slots max cold layer=156). VMM mode needs item 1 generalization and unscaled experts; 16 GiB A5500 has ~2.36 GiB free at peak 262k config, so hot100 VMM minimum 7.72 GiB exceeds current 5.12+2.36 available and competes with GPU KV.",
                "gpu_resident_kv": "BEL_QSA_GPU_RESIDENT=1 needs ~1305 MiB persistent VRAM at 237568 cells (q3.13): feasible only by moving ~4 expert layers to CPU (n-cpu-moe 29/30) or reducing expert cache; it slows FAST <32768 prompts and needs 200k GPU correctness/perf qualification; no source change."
            },
            "inkling_production": "Already allocated at ctx 237,568 with NVFP4 KV pool 3458 MiB, vram reserve 1536 MiB, min free 1285 MiB in R7; unchanged by this correction.",
            "verdict_detail": "Config-level host KV right-sizing and moderate hot-cache increase are source-supported without new code, but no material architectural acceleration is demonstrated without GPU tests; GPU-resident/VMM paths depend on items 1/2."
        },
        "5_prefill_chunk_optimizations_4096_6144_8192": {
            "verdict": "not safe/feasible to authorize at 4096/6144/8192 now; source supports opt-in probe only",
            "source": ["common/arg.cpp:2929-2944 --prefill-min-tokens/--prefill-ubatch accept any >=0", "src/llama-context.cpp:42 BEL_PREFILL_UBATCH_MAX_DEFAULT=2048", "src/llama-context.cpp:5228-5550 enter_prefill_phase/probe_safe_prefill_ubatch/graph_reserve", "src/llama-context.cpp:2320-2370 layer_inp_dev_alloc sizes rows up to max(ub_cfg,2048)", "docs/betelgeuse-512k.md notes --prefill-ubatch 4096/8192 probe-gated; measured +13.5% at 64K for 8192"],
            "analysis": [
                "Explicit --prefill-ubatch 4096/6144/8192 are accepted by CLI and inserted as first candidate; probe_safe_prefill_ubatch builds graph_reserve for each candidate and requires probe_sizes[GPU]+reserve_bytes <= free_vram, else falls back to {2048,1024,orig_n_ubatch} (non-fixed layout) or probe smaller; B R8 v4 screen logs show prompt chunks stayed at 256, meaning the probe rejected 2048/1024 under current 262k context + 5120 MiB expert cache/hot KV layout.",
                "For n_tokens>=256 at populated>32768, QSA layer_stream activates (qwen4exp.cpp:1459), which is currently corrupt (item 2). With BEL_QSA_LAYER_STREAM=0 compact path remains correct but emits ceil(n_tokens/width_tile) attention tiles per QSA layer (width_tile<=256, cap up to 131328 cells; per-tile F16 KV scratch up to ~256 MiB live) and graph reserve grows sharply with ubatch; 4096/6144/8192 have no special source support beyond generic ubatch and will require much more VRAM or expert-cache borrowing.",
                "Non-fixed layout prefill phase default phase_borrow=1 exports/destroys MoE cache during prefill and restores after, making free VRAM transiently available, but graph arena/layer_inp_dev/compact tiles still scale with ubatch and the probe is the safety guard; bypassing probe or forcing ubatch is prohibited.",
                "GDN prefill for n_tokens>=64 uses gated-delta-net-mma gdn_single (different chunked algorithm from decode vector kernel) and ssm-conv long-token kernel for n_t>32; no bitwise parity contract vs decode/small batch, so any chunk-size change requires GPU correctness tests at exact 200k."
            ],
            "blockers_to_gpu_test": ["item 2 layer-stream corruption must be fixed and regression-tested", "VRAM probe likely rejects 4096/6144/8192 on 16GB at 237568 without reducing cache/residency; requires bounded isolation tests and 200k correctness"],
        },
        "6_inkling_dflash2_basalt_ampere_lineage": {
            "verdict": "runtime already present in Basalt-Ampere lineage; blocked by sealed pack artifact/config/checkpoint and GPU parity requirement; no in-place change",
            "source": ["Basalt-Ampere v0.7.2-ampere.1 tag a9e0d93 (work/r6/Basalt-Ampere)", "src/models/inkling2/dflash2.cpp/.hpp implement DFlash2 block drafter for Inkling2 (width 2304, 1..8 layers, 32q/8kv*128, block 8, 2-tap conv group16, rank256 top16, 4 target taps ending at visit 48)", "src/models/inkling2/pack.cpp:120-132 parses inkling2.dflash2.* metadata / tensors", "tools/convert/checkpoint_inkling2.py: class Dflash2 ~491-617, DFLASH2_LAYER/GLOBAL maps, --dflash2 DIR; requires config.json architectures=['DFlash2DraftModel'] and every tensor BF16", "tools/convert/dflash2_attach.py refuses non-qwen4exp packs"],
            "local_artifacts": {
                "production_pack": {"path": "models/A_IQ3S/Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt", "sha256": "DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526", "drafter": "DSpark (dspark.*); built from source GGUF; no dflash2 section"},
                "strata_mix_file": {"path": "models/A_IQ3S/dflash2.safetensors", "bytes": 551600700, "sha256": "cf7dbb08560dfd99544af0cdbab2915406fc571f516b19aff0fe113b9458d387", "format": "strata-dflash2-q1 variant mix", "tensors": 121, "dtypes": {"F32": 57, "U8": 30, "BF16": 24, "I8": 10}, "issue": "converter requires all-BF16 DFlash2DraftModel directory + config.json; mix has .q/.s/.o split quantized tensors and no config.json"},
                "raw_bf16_file": {"path": "<R2>/models/dflash2.safetensors", "bytes": 989975616, "sha256": "217980ab00d116693fa5946df7bbfd967caf5fac1f529afd541fbd470ddb54ee", "tensors": 81, "dtypes": {"BF16": 81}, "geometry": {"fc": [2304, 9216], "layers": 5, "q_proj": [4096, 2304], "k_proj": [1024, 2304], "mlp": 6912, "codebook_rows": 201024, "codebook_cols": 256}, "issue": "matches expected BF16 DFlash2 tensor set (padded codebook rows can be sliced to unpadded 200058), but config.json is not present locally; exact mask_token_id and target_layer_ids must come from pinned incoai/Inkling-2-Mini-DFlash2 commit 4f9088ea66c21f2b99ed657d1941c306b03e84d2"},
                "official_checkpoint": "Only Inkling2 GGUF (11.4 GB) and DSpark mtp.safetensors (635.8 MB) are present in work/r6/hf; official safetensors model checkpoint directory required by checkpoint_inkling2.py --checkpoint is absent. R2 config.json at work/main_config.json is the main model config, not drafter config; U71_STRATA_0210_DFLASH2 config.json is Qwen4 DFlash2 (2560 width/248320 vocab), not Inkling2.",
            },
            "feasibility_path": "Native runtime support exists in Basalt-Ampere source, so no new kernels strictly required for Inkling2 DFlash2. A safe build would need: (1) obtain pinned DFlash2 config.json and original Inkling2 checkpoint or implement a new Inkling2 pack attach converter that preserves all existing GGUF-derived tensors/pack integrity; (2) convert to dflash2.* section (Q8_0 projections/norms/selector) as checkpoint_inkling2.py does; (3) build/verify new pack artifact without touching incumbent pack; (4) GPU parity (greedy exactness vs DSpark/plain) and 200k exact benchmark + rollback tests. No in-place mutation of sealed production pack allowed; new pack build + GPU window not authorized.",
            "potential_benefit_reference": "PolyStrata docs/models/inkling.md: on RTX 4090 D 24GB fully resident GSQ-RCO IQ3_S, default DFlash2 ~255 tok/s write vs --no-draft ~151 tok/s; Basalt-Ampere uses similar native DFlash2 path. Not a Dell 16GB guarantee (experts partially host-resident, current DSpark baseline 78.9 engine tok/s); must be measured.",
            "priority_note": "This is the only item offering a clear Inkling acceleration path; it is prioritized for follow-up over any Qwen4 speculative replacement."
        }
    },
    "decision": {
        "gpu_window_authorized": False,
        "reason": "No item has both a complete source implementation and passing correctness qualification on this host within this correction. Items 1/2/3/5 require code changes + GPU correctness tests; item 4 is tuning/probe-dependent; item 6 requires new pack artifact + missing config/checkpoint + GPU parity. Per owner rule, no production availability is spent without a material, correctness-qualified improvement. All blockers are documented below.",
        "production_kept_live": True,
        "r8_benchmark_repeated": False,
        "fixes_completed": ["bench_r8_gate.py automatic elimination + interruption-safe partial flush (unit+integration tested CPU-only)", "watchdog_restore_v2.ps1 robust/idempotent/health-verified watchdog (parse + dry-run tested)"],
        "next_if_authorized": ["Fix QSA layer-stream hot-slot flush/write-through + regression test (smallest concrete bug fix; enables layer streaming/prefill chunks)", "Generalize VMM group validation + selective backing/device_pull or explicitly constrain modes; GPU correctness up to 200k", "Resolve GDN replay/verify bitwise parity or snapshot rollback; then evaluate C batched", "For Inkling: build separate DFlash2 pack from pinned BF16 drafter+config+official checkpoint or new attach tool, then bounded 200k exact parity/perf test."]
    }
}
wj("source_feasibility.json", feas)

# ---------------- benchmark elimination report ----------------
bench_report = {
    "files": ["bench_r8_gate.py", "test_correction.py", "integration_test_gate.py"],
    "derived_from": "work/r8/bench_r8.py (original preserved)",
    "fixes": [
        "automatic elimination on first mandatory failure: HTTP/error, finish_reason=length, empty answer, validator_fail, answer/reasoning repetition > threshold (default 0.5), cached HTTP error or prefix reuse failure (cached_n<199000 or prompt_n>400); skips cached continuation and all remaining tasks after elimination",
        "explicit suite_complete / partial / eliminated / elimination_task / elimination_reasons in qualification.json; partial run can never be reported as complete",
        "atomic qualification.json + gpu_samples.json + disk counters flushed after every task and in finally on exceptions; summary recomputed on partial data; sampler stopped/joined",
        "pure evaluate_elimination() unit-tested; CPU-only mock-server integration verified X1 pass+cached, X2 eliminated (length+repetition), X2 cached skipped, X3 skipped, suite_complete=false, summary/gpu_samples flushed"
    ],
    "unit_test_output": open(os.path.join(RC, "test_correction_output.txt"), encoding="utf-8").read(),
    "integration_test_output": open(os.path.join(RC, "integration_gate_output.txt"), encoding="utf-8").read(),
    "gpu_used": False,
    "verdict": "PASS (CPU-only tests; original history preserved)"
}
wj("benchmark_elimination_report.json", bench_report)

# ---------------- watchdog report ----------------
wd_report = {
    "files": ["watchdog_restore_v2.ps1"],
    "original": "work/r8/watchdog_restore.ps1 (preserved, task unregistered after R8)",
    "fixes": [
        "idempotent: checks /health (loaded, identity_verified, model=inkling-2-mini-iq3s-200k, context=237568) first; if already healthy logs ALREADY_HEALTHY and disarms without restarting",
        "atomic lease write (tmp+Move-Item) and DryRun mode",
        "stops only candidate processes/port 18093; never touches basalt.exe or production ports 8080/18090/18790/18180",
        "starts incumbent only via scheduled task \\U71\\U71_Inkling_Owner; polls health up to HealthTimeoutSec; sets armed=false/restored_by_watchdog=true ONLY after verified healthy; on failure keeps armed=true for retry and logs RESTORE_FAILED",
        "logs to watchdog.log and journal JSONL; handles malformed/missing lease safely"
    ],
    "tests": {
        "powershell_parser_errors": 0,
        "dryrun_expired_lease_prod_healthy": "RC=0, log ALREADY_HEALTHY, journal watchdog_already_healthy, lease file untouched in dry run",
        "dryrun_expired_lease_unreachable_health": "RC=0, log DRYRUN would stop candidate processes on port 18093 and start scheduled task, journal watchdog_dryrun_would_restore",
        "live_production_touched": False
    },
    "verdict": "PASS (syntax + dry-run tests; no expiry/maintenance window triggered)"
}
wj("watchdog_report.json", wd_report)

# ---------------- markdown correction ----------------
md = f"""# R8 correction - source-level feasibility, benchmark elimination fix, watchdog fix

Additive correction to R8. Previous R8 report, raw evidence, commit `0e12ab6`, and sealed
`evidence\\R8_EVIDENCE_20261220.zip` are preserved unchanged. This correction does **not** repeat R8
benchmarking and did **not** open a GPU maintenance window or stop/restart production.

## 0. Status

- **Inkling production stayed live throughout preparation.** Telemetry journal:
  `{tel_summary['samples']} samples` from `{tel_summary['first_ts']}` to `{tel_summary['last_ts']}` at 20 s interval,
  production healthy `{prod_ok}/{tel_summary['samples']}` (`{tel_summary['production_uptime_pct_during_assessment']}%`),
  router `inkling_ready` `{router_ok}/{tel_summary['samples']}`; GPU used {tel_summary['gpu_used_mib_min_max']} MiB,
  max temp {tel_summary['gpu_temp_c_max']} C, min avail RAM {tel_summary['avail_ram_gib_min']} GiB.
- **GPU window authorized:** **NO**. No item had both a complete source implementation and passing correctness
  qualification; no production availability was spent. Documented blockers are below.
- **Benchmark elimination logic and watchdog:** fixed in new files and tested CPU-only (no GPU engine); old
  `work/r8/bench_r8.py` and `work/r8/watchdog_restore.ps1` are untouched.

## 1. VMM expert banks for Fable mixed I/Q layouts without weight modification

**Corrected layer accounting (active vs MTP):**
- GGUF metadata: `block_count=41`, `nextn_predict_layers=1`, `expert_count=256`, `expert_used_count=8`.
- Loader/warnings show `blk.40.*` (30 tensors, 408 MiB expert weights) is unused MTP/nextn and ignored.
- **Active layers are 40 (0..39), total experts 16,520 MiB:**
  - layers 0..4: `ffn_gate_exps=IQ4_XS`, `ffn_up_exps=IQ4_XS`, `ffn_down_exps=Q5_K` (448 MiB/layer; group 2,240 MiB);
  - layers 5..39: `IQ4_XS/IQ4_XS/IQ4_XS` (408 MiB/layer; 14,280 MiB total).
- Betelgeuse grouping (`llama-moe-cache.cpp:875`) splits same-layout layers at max 10/group -> **5 groups**
  (layers 5-14/15-24/25-34/35-39 + 0-4), not 4. Hard gate `llama-moe-cache.cpp:891-895` requires exactly 4
  groups x 10 layers, types `IQ4_XS/IQ4_XS/Q4_K`, `n_scalar==0`, `host_bytes==4160 MiB`; Fable fails on group
  count, group sizes, down types (Q5_K and IQ4_XS, not Q4_K) and bytes. Removing this gate would be a bypass
  and is **not** proposed.

**Feasibility:** statically feasible **without modifying weights**, but requires real source generalization:
1. Replace hardcoded gate with metadata-driven validator: active cached layers == `hparams.n_layer()` (40,
   excluding MTP 40); every active layer has 3 contiguous host expert tensors, `ne[2]==256`, `nb[2]<=1 MiB`,
   VMM-unscaled (`n_scalar==0`), supported quant types; validate per-group byte sums instead of 4160 MiB.
2. Core PIN-mode machinery is already layout-aware: `group` stores its own `ref`/layers/banks, bank views and
   `alloc_size`/`alloc_dyn_size` use `g.ref` type/shape, `init_layout`, VMM allocation and `resize_vmm` iterate
   groups with per-group `bank_bytes`; the 40x256 layout file remains valid for layers 0..39.
3. **Non-uniform blockers to fix:** selective backing (`FILE`/`TIER1`, `init_layout` ~1495+) builds one
   `sel_back.proj_off/proj_bytes/expert_bytes` from `groups[0].ref`, invalid because Q5_K-down per-expert bytes
   (720,896) differ from IQ4_XS-down (557,056); `BEL_EXPERT_PULL=1` hardcodes 10 layers/group (`i<10`,
   `state.owner[2560]`, `state.host[2560]`, group slot indices), invalid for 5-layer groups/5 groups;
   `resize_vmm`/`min_prefill_dyn_slots`/`max_safe_prefill_ubatch` assume group-uniform slot geometry.
4. Required before any test: implement above, then GPU correctness/parity tests for PIN, TIER1 and VMM resize
   paths vs standard MoE cache at short and 200k prompts. **Verdict: feasible with non-trivial source work; not
   implemented or GPU-qualified; no gate bypass.**

## 2. QSA layer-streaming corruption (root cause found)

**Root cause (source-proven):**
- Layer streaming activates only for NVFP4 LONG (`n_kv>32768`, dense=false), `n_tokens>=256`, seq_max 1
  (`src/models/qwen4exp.cpp:1459-1464`).
- FAST prefix rows (<32768 KV) come through `qwen4_host_store` -> `store::write_rows`
  (`qwen4exp.cpp:1050-1074`, `qsa-host-store.cu:2096`). `write_rows` scatters into GPU **hot slots**
  (`slot_ptr(s)`), marks `slot.dirty_rows`, and only writes host history on `flush_slot` eviction or explicit
  `store::flush()`.
- Compact gather is correct because it reads hot hits via `p.hit(b)` -> `slot_ptr(s)` (`qsa-host-store.cu:2229`).
- Layer-stream `store::load_layer` (`qsa-host-store.cu:1647-1699`) calls only `p.prepare()` then `read_history`
  from the host history for `[0, first_cell)`; it never flushes or consults dirty hot slots.
- With R8 config `--kv-hot-mib 256`, the FAST prefix for 10 QSA layers at <=32768 cells is
  `32768 * 576 * 10 = 180 MiB < 256 MiB`, so no eviction ever flushes it: layer buffers load zero/stale history at
  the 32768 transition -> context/task loss.
- Worse, `writeback_layer_rows` (`qsa-host-store.cu:1779-1834`) writes layer-stream rows back through
  `write_rows` into hot slots, so subsequent ubatches' `load_layer` also miss all prior writebacks unless evicted.
  Small-hot (16 MiB) earlier tests masked this via constant eviction; the 256 MiB R8 hot cache exposed it.

**Fix required:** flush overlapping dirty hot slots before `load_layer` reads host history (both classic and
resident branches), and make layer-stream writeback durable for the next `load_layer` (write-through to host
history or flush written slots immediately), preserving generation/dirty tracking. Add a host-store regression
test with hot cache large enough to hold the FAST prefix across the >32768 transition, then a bounded exact-200k
correctness test in an authorized window. Kill switch `BEL_QSA_LAYER_STREAM=0` remains the safe setting; **verdict:
root cause found, small correctness-critical fix required, currently unsafe/not authorized.**

## 3. GDN batched verification and recurrent replay correctness

- `common.h:430-463` `need_n_rs_seq()` returns drafter `n_max` (7 for DFlash2); `llama-context.cpp:897-904`
  sets `rs_replay=true` for qwen4exp; `llama-memory-recurrent.cpp:725-729` stores `rs_max`/`rs_pend`.
- `delta-net-base.cpp:137-197` `build_conv_state_replay` rebuilds conv input from `[window|pending]` using
  `rep_cols`; `200-281` `build_recurrent_attn_replay` passes pending k/v/g/beta and `keep` to
  `ggml_gated_delta_net_ext`.
- `gated_delta_net.cu:27-139` runs a separate `replay=true` template loop before new tokens; when `keep=true` it
  writes the state after replay and returns before committing the post-token state; pending inputs are stored as
  float32 copies. The replay loop is a distinct template instantiation/code path from normal updates, and the conv
  window/pending construction differs from clean decode.
- q3.3 measured first divergence at `conv_output_raw-0` (`max_abs=1.77e-4`) and logit deltas up to `1.81`
  (same argmax in that fixture); R8 server-level fresh vs cached snapshot replay reproduced a greedy flip and
  20K chat logit shift, and C batched greedy outputs diverged from B ordinary greedy.
- Prefill `n_tokens>=64` uses a different tensor-core chunked GDN kernel (`gated-delta-net-mma.cu:437-509`) than
  vector decode; host-backed QSA cannot save/restore full sequence state, so full checkpoints are unavailable.
- Candidate fixes: exact state snapshots for the verify window (GDN `keep_rs_t` snapshots exist; conv state too;
  measured full recurrent snapshot ~66,159,340 B ≈63.1 MiB; 8 slots ≈505 MiB VRAM, tight on 16 GB) or unify
  replay/normal arithmetic into one shared inline routine with identical rounding/conv construction and add
  bitwise parity tests for batch 1..8 / pending 0..7 / rollback suffixes.
- Safe fallback remains sequential DFlash2 (`common.cpp:1295-1300` forces `n_rs_seq=0`) or no drafter plus
  snapshots-off full-reprocess fallback. **Verdict: unresolved correctness blocker; not promotable.**

## 4. Allocating 237,568 context with improved GPU KV and expert residency

- **Host-backed 237,568 fits**: QSA NVFP4 history = 10 * 237,568 * 576 B = **1,305.0 MiB**; metadata ≈22.7 MiB;
  DMA staging `588*C + hot_bytes + 9216` ≈133.2 MiB + hot; total pinned host budget ≈1,461 MiB + hot. Current
  `--kv-host-mib 3072` over-allocates; `--kv-host-mib 1792-2048` is sufficient with margin (saves ~1.0-1.25 GiB host RAM).
- **GPU hot KV**: 256 MiB holds ~19.6% of 237,568x10 rows; 512 MiB ~39.2% (+256 MiB VRAM); 768 MiB ~58.8%
  (+512 MiB; current R8 screen min free VRAM 2,360 MiB at 262k config, so 512 MiB is the safer tuning candidate).
  Full GPU-resident `BEL_QSA_GPU_RESIDENT=1` needs ~1,305 MiB VRAM + arena and per q3.13 requires moving ~4 expert
  layers to CPU (`--n-cpu-moe 29/30`) or reducing cache; slows <32768 FAST prompts; needs GPU qualification.
- **Expert residency**: active experts 16,520 MiB. R8 5,120 MiB dynamic cache got 94.35% hits but 5,335 MiB H2D
  across screen run. VMM permanent/dynamic at `hot_per_layer=100` needs **6,453.1 MiB permanent + 1,267.5 MiB
  minimum dynamic floor = 7,720.6 MiB**, exceeding current 5,120 MiB cache + ~2,360 MiB free (minus reserve) and
  competing with GPU KV. At hot=80: 5,162.5 + 1,267.5 = 6,430.0 MiB, still tight. Requires item-1 generalization
  and GPU memory/correctness validation. Inkling production already sits at 237,568 with 3,458 MiB NVFP4 KV,
  1,536 MiB reserve, 1,285 MiB min free (R7), unchanged. **Verdict: host-backed allocation fits and tunable;
  VMM/GPU-resident improvements blocked on items 1/2 + GPU qualification.**

## 5. Isolating prefill chunk optimizations at 4096 / 6144 / 8192

- `--prefill-ubatch` accepts any >=0 (`arg.cpp:2933-2944`), but auto default max candidate is only 2,048
  (`llama-context.cpp:42 BEL_PREFILL_UBATCH_MAX_DEFAULT=2048`). Explicit 4096/6144/8192 are added as first probe
  candidates plus 2048/1024/orig (`llama-context.cpp:5228-5550`). `probe_safe_prefill_ubatch` builds `graph_reserve`
  and accepts only if `probe_sizes[GPU]+reserve_bytes <= free_vram`; R8 B v4 logs show prompt chunks stayed at
  256, i.e., even 2048/1024 did not fit under the 262k/5120-cache layout.
- With `n_tokens>=256` and populated >32768, layer streaming activates and is currently corrupt (item 2). Disabling
  it keeps compact correctness but creates `ceil(n_tokens/width_tile)` tiles per QSA layer (width_tile<=256,
  union cap up to 131,328 cells, per-tile F16 KV scratch up to ~256 MiB live), sharply increasing graph reserve.
- GDN uses `gated-delta-net-mma` for n_tokens>=64 and ssm-conv long-token kernel for n_t>32; no bitwise parity
  contract with decode/small batches.
- **Verdict: source supports opt-in probe-gated chunking only; 4096/6144/8192 are not safe/feasible to authorize
  until item 2 is fixed, VRAM probe shows fit at 237,568, and 200k correctness tests pass. Do not bypass probe.**

## 6. Genuine Inkling DFlash2 in the existing Basalt-Ampere lineage (priority Inkling path)

- **Source already has the full Inkling2 DFlash2 runtime** in Basalt-Ampere v0.7.2-ampere.1 tag `a9e0d93`:
  `src/models/inkling2/dflash2.cpp/.hpp` (width 2304, 1..8 layers, 32 query/8 KV heads x 128, block 8, 2-tap
  group-16 convs, rank-256 top-16 selector, 4 target taps ending at visit 48), `pack.cpp:120-132` metadata parser,
  and converter `checkpoint_inkling2.py` `class Dflash2` (DFLASH2_LAYER/GLOBAL maps, `--dflash2 DIR`).
- **Blocker is the pack artifact, not the engine kernel source:**
  - Production sealed pack `Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt` (SHA `DB26E45E...`) carries `dspark.*`, built
    from the source GGUF; no `dflash2` section/metadata.
  - Converter requires a directory with `config.json` (`architectures=["DFlash2DraftModel"]`) and **all-BF16**
    `model.safetensors`. Local mix file `models\\A_IQ3S\\dflash2.safetensors` is `strata-dflash2-q1` variant mix
    (551,600,700 B, SHA `cf7dbb08...`, 121 tensors: 57 F32 / 30 U8 / 24 BF16 / 10 I8 with `.q/.s/.o`) -> rejected.
  - Raw BF16 file `D:\\AI_MODEL_LAB\\DELL_NEXTGEN_SLM_R2_20261216\\models\\dflash2.safetensors`
    (989,975,616 B, SHA `217980ab...`, 81/81 BF16, fc 2304x9216, 5 layers, q 4096, kv 1024, FF 6912,
    codebook 201024x256) matches the expected tensor set, but has **no `config.json`** locally (the only
    `config.json` found in older assets is Qwen4 DFlash2: 2560 width / 248320 vocab). Exact Inkling drafter
    config (mask_token_id, target_layer_ids, softcap/window) must come from pinned
    `incoai/Inkling-2-Mini-DFlash2` commit `4f9088ea...`.
  - `checkpoint_inkling2.py --checkpoint` also needs the official Inkling2 checkpoint dir; local `work/r6/hf`
    has only `config.json` and DSpark `mtp.safetensors` (no model safetensors), and `dflash2_attach.py` refuses
    non-qwen4exp packs. Rebuilding from official checkpoint (large download/requantization) or writing a new
    Inkling2 pack attach tool are both outside an in-place safe change.
- **Potential benefit:** PolyStrata docs report RTX 4090 D 24GB full-resident GSQ-RCO IQ3_S DFlash2 ~255 tok/s
  write vs no-draft ~151 tok/s; Basalt-Ampere has the same native DFlash2 path. Dell 16GB partial-residency and
  current DSpark baseline (78.9 engine tok/s) must be measured, not assumed.
- **Feasibility:** native runtime support exists, but a separate new pack artifact (keeping incumbent intact)
  plus missing drafter config/checkpoint + GPU parity/200k benchmark/rollback qualification are required.
  **Verdict: best Inkling acceleration path; blocked now by pack artifact/config/checkpoint and GPU qualification;
  no in-place change or production pack mutation.**

## 7. Benchmark automatic elimination and watchdog fixes (done, CPU-only tested)

- `work/r8_correction/bench_r8_gate.py` (derived copy; original untouched):
  - first mandatory failure eliminates candidate and skips cached/remaining tasks: HTTP error, `finish_reason=length`,
    empty answer, validator fail, answer/reasoning repetition >0.5, cached HTTP error or prefix reuse failure
    (`cached_n<199000` or `prompt_n>400`);
  - explicit `eliminated`, `elimination_task`, `elimination_reasons`, `tasks_completed`, `partial`,
    `suite_complete`;
  - atomic `qualification.json` + `gpu_samples.json` + disk counters flushed after each task and in `finally`;
  - unit tests: 9/9 elimination cases pass; mock-server integration: X1 pass+cached, X2 eliminated on
    length+repetition, X2 cached skipped, X3 skipped, `suite_complete=false`, summary/gpu samples flushed. No GPU/HTTP
    to candidate engine used.
- `work/r8_correction/watchdog_restore_v2.ps1` (original untouched): idempotent health-first check, atomic lease
  write, DryRun, candidate-only stop, scheduled-task restore, health verification before instating
  `restored_by_watchdog`, keeps lease armed on failure for retry, never touches production processes/ports.
  PowerShell parse 0 errors; DryRun tests: healthy->ALREADY_HEALTHY; unreachable health->DRYRUN would restore.
- **Continuous telemetry journal:** `work/r8/correction_journal/telemetry.jsonl` (20 s, pid
  `{tel_summary['journal_pid']}`) + `journal.jsonl` events; summary in `results/r8_correction_telemetry_summary.json`.

## 8. Decision and documented technical blockers

**No GPU maintenance window is authorized.** Production remained live at 237,568 context, max effort, 32,768
output budget baseline untouched; no R8 benchmark was repeated. Technical blockers:

1. **QSA layer-stream corruption:** root cause identified (dirty GPU hot slots not flushed before `load_layer`;
   writeback returns to hot slots); requires source fix + host-store regression test + 200k correctness test.
   Until then `BEL_QSA_LAYER_STREAM=0` is mandatory.
2. **GDN batched verify/replay:** unresolved numerical non-equivalence; requires snapshot rollout or unified
   bitwise-accurate arithmetic and comprehensive GPU parity tests; sequential/no-drafter fallback only.
3. **VMM mixed-layout banks:** hardcoded gate is only the first blocker; selective backing, device_pull, resize
   and floor geometry assume uniform layers/types; requires generalization and GPU validation without gate bypass.
4. **237,568 residency:** host-backed fits with right-sized `--kv-host-mib` and moderate hot-cache tuning, but
   VMM/GPU-resident gains depend on item 1/2 fixes and GPU memory/correctness tests.
5. **Prefill chunks 4096/6144/8192:** opt-in probe only; current 16GB/262k config rejected even 2048/1024; large
   chunks blocked by item 2 + compact tile VRAM + unproven GDN parity; probe must not be bypassed.
6. **Inkling DFlash2:** native runtime exists in Basalt-Ampere, but sealed production pack lacks dflash2; mix file
   and raw BF16 sidecar cannot be converted without config.json and pack rebuild/attach tooling + original
   checkpoint; new pack + GPU parity/perf test are prerequisites. This remains the prioritized Inkling path.

**Published:** additive correction files only; previous R8 files/commit `0e12ab6`/sealed evidence preserved.
"""
open(os.path.join(RC, "R8_CORRECTION.md"), "w", encoding="utf-8").write(md)
print("wrote correction docs/json in", RC)
print("telemetry", tel_summary["samples"], tel_summary["first_ts"], "->", tel_summary["last_ts"], "prod_ok", prod_ok)
