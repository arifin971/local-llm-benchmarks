# R8 correction - source-level feasibility, benchmark elimination fix, watchdog fix

Additive correction to R8. Previous R8 report, raw evidence, commit `0e12ab6`, and sealed
`evidence\R8_EVIDENCE_20261220.zip` are preserved unchanged. This correction does **not** repeat R8
benchmarking and did **not** open a GPU maintenance window or stop/restart production.

## 0. Status

- **Inkling production stayed live throughout preparation.** Telemetry journal:
  `179 samples` from `2026-12-20T22:27:01` to `2026-12-20T23:32:48` at 20 s interval,
  production healthy `179/179` (`100.0%`),
  router `inkling_ready` `179/179`; GPU used [13019, 13019] MiB,
  max temp 38 C, min avail RAM 41.63 GiB.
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
    `model.safetensors`. Local mix file `models\A_IQ3S\dflash2.safetensors` is `strata-dflash2-q1` variant mix
    (551,600,700 B, SHA `cf7dbb08...`, 121 tensors: 57 F32 / 30 U8 / 24 BF16 / 10 I8 with `.q/.s/.o`) -> rejected.
  - Raw BF16 file `<R2>\models\dflash2.safetensors`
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
  `28488`) + `journal.jsonl` events; summary in `results/r8_correction_telemetry_summary.json`.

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
