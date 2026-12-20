# R8 SM86 DFlash2 shortlist profiling gate - negative result (no implementation, DSpark8 retained)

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
  `a9e0d930aff45fe4e0ab9fe926a65cf43d31ea84` using existing C:\BuildTools + CUDA 13.2 + CMake/Ninja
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
| `norm_draft_pack` | 10.5 | 0.8% | unchanged by shortlist |
| **full-vocab Q8 head GEMM** | **1216.5** | **89.7%** | 200,058 rows -> 32,768 shortlist rows (ratio 0.1638) |
| `sel_h` BF16 GEMM | 15.4 | 1.1% | unchanged |
| `dflash2_top16` | 96.5 | 7.1% | 49 -> 8 chunks (ratio 0.1633) |
| `dflash2_select` | 16.6 | 1.2% | shortlist/fallback; small |
| **Head stage total** | **1355.5** | 100% | **2.88% of 47,130 us decode window (absolute ceiling)** |
| Draft block pass total | 4064.8 | - | 5 layers + head (graphs off for profiling) |

- Projection: shortlist Q8 GEMM ~199.3 us (saving ~1017.2 us)
  and top16 ~15.8 us (saving ~80.7 us); total realistic
  saving ~1098.0 us/window = **2.33% overall decode speedup**. Absolute
  ceiling if the whole head stage were zero-cost = **2.88%**.

## 3. Comparison against archived DSpark8 baseline and pre-registered gate

| Metric | Value |
|---|---:|
| Archived DSpark8 C8 engine tok/s (prior matched run) | 80.5 |
| Archived DSpark8 C8 request tok/s | 74.72 |
| Prior full-vocab DFlash2 C8 engine tok/s (same pack/200K) | 78.0 |
| Pre-registered per-task gate (>=1.05x baseline) | 84.53 tok/s |
| Speedup needed from prior full-vocab DFlash2 to gate | **+8.37%** |
| Speedup needed just to match ungated DSpark8 baseline | +3.21% |
| Projected engine tok/s at realistic shortlist saving | 79.82 |
| Projected engine tok/s at theoretical head-free ceiling | 80.24 |
| Gate result | **FAIL before implementation** |

- Therefore the profiling precondition ("confirm profiling establishes sufficient acceleration
  potential") is **not met**. Shortlist implementation, parity/shortlist validation, matched 200K
  candidate screen, and deployment were all skipped per the stop rule.

## 4. Production preservation and restore

- Maintenance window stopped production via `prod/inkling_ctl_basalt.py stop` at 01:54:25 after
  disabling repeating owner/soak tasks; restored via scheduled task `\U71\U71_Inkling_Owner` and
  health-ready in 17.3 s at 01:58:46.
- Post-restore verification: `verify_production.py --label r8_shortlist_restore` **10/10 PASS**;
  soak samples 2/2 healthy/SOAK_OK; router HTTP 200 `inkling_ready=true`.
- Preserved unchanged vs pre-window snapshot: production pack `DB26E45E...C526`, DFlash2 pack
  `66DC7334...3DE02`, production config, controller, health shim, launcher, rollback script, engine
  binary `2609A64D...F62296`. No production pack/config/wrapper changes; no deployment.
- Lease disarmed; `\U71_R8Shortlist_RestoreWatchdog` unregistered; listeners only 8080/18090/18790;
  no candidate processes; `\U71\U71_Inkling_Owner` and `\U71\U71_Inkling_Soak` Ready.
- Continuous telemetry (`work/r8_shortlist/journal/telemetry.jsonl`, 20 s, PID stopped at closeout):
  63 samples 2026-12-21T01:40:09 -> 2026-12-21T02:04:15,
  46 healthy, 10
  planned maintenance-unavailable samples (['2026-12-21T01:54:21', '2026-12-21T01:58:16']), and
  7 4 s telemetry health timeouts during the
  parallel `-j16` compile (['2026-12-21T01:41:38', '2026-12-21T01:44:18']) while the production
  process stayed up and answered longer-timeout checks; healthy immediately outside those intervals.
  GPU temp max 77 C, min free VRAM 1387 MiB,
  min available RAM 39.89 GiB.

## 5. Artifacts and outcome

- **Winner:** DSpark8 incumbent retained; production endpoint 8080 / alias `inkling-2-mini-iq3s-200k`
  / context 237,568 unchanged.
- **Not implemented:** no SM86 shortlist patch, no SM100 guard removal/spoofing, no candidate binary,
  no candidate 200K benchmark, no deployment.
- **Published additively:** source profiling patch, build commands, profiling config, raw profile
  JSON, analysis, restore evidence, telemetry/journal snapshot, and this report on branch
  `dell-inkling-2-mini-r5`.
- **Sealed evidence:** `<R8>/evidence/R8_SHORTLIST_EVIDENCE_20261221.zip` (SHA-256 sidecar).
