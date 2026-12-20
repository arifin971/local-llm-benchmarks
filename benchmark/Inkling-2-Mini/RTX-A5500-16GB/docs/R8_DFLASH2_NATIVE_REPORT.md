# R8 DFlash2 native drafter vs production DSpark8 (exact 200K, bounded maintenance)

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
| Production restore | Scheduled task `\U71\U71_Inkling_Owner`; health ready 16.5 s; verify 10/10 PASS; soak 2/2 OK; router ready; lease disarmed; watchdog task unregistered; listeners only 8080/18090/18790 |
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
| C8_cold | 200000 | 3207 | stop | 114.5 | 74.72 | 80.5 | 2389 | 3303 | 72.3 | 3.9 | 100.0 | True |
| C8_cached | 200501 | 526 | stop | 0.8 | 54.42 | 55.0 | 317 | 555 | 57.1 | 2.5 | 99.9 | None |
| SY8_cold | 200000 | 1149 | stop | 122.2 | 83.53 | 84.3 | 902 | 1173 | 76.9 | 4.7 | 100.0 | True |
| SY8_cached | 200030 | 669 | stop | 0.3 | 79.82 | 80.5 | 517 | 654 | 79.1 | 4.3 | 100.0 | None |

- Cached reuse: C8 new prompt 502 tokens / 199,999 reused; SY8 new prompt 31 / 199,999 reused.
- A GPU summary: 301 samples, min free VRAM 1,283 MiB, peak used 14,891 MiB, max temp 83 C
  (p95 82), min avail RAM 38.47 GiB; max SM 1,927 MHz; non-idle throttle bits only 0x4.
- Engine log: `VRAM reserve: 1536 MiB`, `drafter: DSpark, 3 layers ... 0.43 GiB`, compaction reclaimed
  118.1 MiB, `KV pool: 3456 MiB, 237568 positions`, experts 805/3072 in RAM (2.20 GiB), 3,568 MiB
  VRAM free loaded.

### Arm B - candidate DFlash2 pack (stopped on first task)

| Request | Prompt tok | Output | Finish | TTFT s | Request tok/s | Engine tok/s | Draft acc | Draft n | Acc % | dl | Hit % | Grade |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| C8_cold | 200000 | 4488 | stop | 118.3 | 74.77 | 78.0 | 3293 | 4247 | 77.5 | 3.8 | 100.0 | True |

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

- Window opened 2026-12-21 00:37:15 (lease armed, `\U71_R8DFlash2_RestoreWatchdog` ready), production
  controller stopped engine/shim at 00:37:38 (ports 8080/18090 free; router 18790 remained).
- Preflight B 00:38-00:41; Arm A benchmark 00:42-00:47; Arm B C8 only 00:48-00:51; speed gate failed
  and candidate stopped at 00:51:55.
- Production restored via scheduled task `\U71\U71_Inkling_Owner`; health ready in 16.5 s at 00:52:13.
- Post-restore verification: `verify_production.py --label r8_dflash2_restore` **10/10 PASS**; soak
  samples 2/2 healthy/SOAK_OK (00:52:40, 00:52:51), router HTTP 200 `inkling_ready=true`.
- Preserved artifacts: production pack SHA unchanged; production config, controller, shim, launcher,
  rollback script, engine binary, new DFlash2 pack and configs all unchanged vs pre-window snapshot.
- Cleanup: lease disarmed; watchdog task unregistered; listeners only 8080, 18090, 18790; no candidate
  process or 18093 listener; `\U71\U71_Inkling_Owner` and `\U71\U71_Inkling_Soak` Ready/enabled.
- Continuous telemetry (`work/r8_dflash2/journal/telemetry.jsonl`, 20 s, PID 2540):
  141 samples 2026-12-21T00:07:06 -> 2026-12-21T01:01:05, production
  healthy 107; 34
  unavailable samples correspond only to the intentional bounded maintenance window
  2026-12-21T00:37:24 -> 2026-12-21T00:51:46;
  outside it all samples production-healthy. Telemetry GPU used min/max [130, 14957]
  MiB, min free 1217 MiB, max temp 83 C,
  min available RAM 38.54 GiB.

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
