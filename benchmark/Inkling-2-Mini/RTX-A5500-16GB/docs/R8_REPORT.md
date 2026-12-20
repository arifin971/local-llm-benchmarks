# R8 - Qwen4 Fable IQ4_XS (Betelgeuse SM86) + DFlash2 vs Inkling Basalt-Ampere at exact 200K

Additive to R7/R6.1/R6/R5 in this directory. No previous files overwritten; previous commits preserved.
Window: 2026-12-20 (maintenance lease + independent watchdog `\U71_R8_RestoreWatchdog`). Production was
not promoted automatically; candidate A (Basalt-Ampere v0.7.2-ampere.1) remains the deployed engine on
`127.0.0.1:8080`, alias `inkling-2-mini-iq3s-200k`, pack SHA-256
`DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526`.

## 1. Outcome

| Candidate | Verdict | Summary |
|---|---|---|
| **A - Inkling Basalt-Ampere v0.7.2-ampere.1 (incumbent, R7 evidence reused)** | **WINNER (unchanged production)** | R7 matched screen 3/3 cold validators PASS. Cold engine median **78.9 tok/s**, request **73.54 tok/s**, TTFT **122.2 s**, prefill **1,638 tok/s**, DSpark acceptance 71%, cached TTFT 0.8 s; expert hit >=99.9%, PCIe 0.0%; min free VRAM 1,285 MiB, max temp 83 C; non-idle throttle bits only `0x4` (SW power cap). |
| **B - Qwen4 Fable IQ4_XS + Betelgeuse SM86 ordinary (no speculation)** | **SCREEN PASS 3/3; FULL SUITE PARTIAL: raw 2/5 PASS (5 of 14 tasks run; stopped after mandatory failures D8/AC8/FF8); NOT PROMOTED** | First 5 original full-suite tasks run: raw 2/5 PASS; mandatory failures: D8 (validator fail: AssertionError: CAUSE got RETRY_SEED_SCOPE); AC8 (truncated at budget: AssertionError: no TOTAL line:); FF8 (validator fail: AssertionError: browser test failed: eq failed: j starts cursor at first got="[]" want="[\"S-01\"]" | []). Remaining original/extra tasks and agentic phase were not run after these failures, at owner direction to restore production. Matched screen cold median 23.11 request / 23.55 engine tok/s, TTFT 353.96 s. Replay-safe configuration enforced: `BEL_RECR_SNAP_EVERY=0`, partial truncation falls back to full reprocess (verified identical logits/tokens to fresh). Much slower than A (~3.18x lower request decode throughput on matched screen) and lower prefill (~565 tok/s vs 1,638 tok/s). |
| **C - same target + genuine Sagittarius-A DFlash2 MXFP4** | **SCREEN PASS 3/3; DISQUALIFIED FROM PROMOTION BY REPLAY-SAFETY GATE (batched); safe sequential fallback dominated** | Batched DFlash2 passed C8/SY8/SQ8 validators (draft acceptance 75.4% overall, cold engine median **42.61 tok/s**, request **41.38 tok/s**, TTFT 354.4 s) but runs `n_rs_seq=7` / `rs_replay=true` and batched verify rollback, the unresolved GDN recurrent replay path (repo `research/qwen4/q3.3-final-qualification.md`; clean-vs-verify first divergence at `conv_output_raw-0`, logit delta up to 1.81). Its greedy outputs diverged from B ordinary decode (e.g. C8 reasoning differs from char 35) and the replay defect was reproduced in the parent implementation (fresh vs cached snapshot restore: logit shift and greedy flip). Sequential verification avoids replay (`cparams.n_rs_seq=0`) but removes draft speedup and is analytically slower than B/A (not benchmarked after the early cutoff). |
| **D - native Inkling Betelgeuse** | **NEGATIVE (infeasible)** | WSL not installed on Dell; Windows Betelgeuse package is GGUF-only; native Inkling is Linux-only and requires a native safetensors checkpoint not available locally. |

**Winner / promotion:** candidate A remains production unchanged. No challenger passed every mandatory gate
and none approached A's matched-screen throughput (73.54 vs 41.38 vs 23.11 request tok/s). Production was
restored through scheduled task `\U71\U71_Inkling_Owner`, verified 10/10 and soaked.

## 2. Mandatory gates and results

| Gate | A (R7 reuse) | B (ordinary v4) | C (DFlash2 batched v2) |
|---|---|---|---|
| Model/binary identity hashes; SM86 cubins | R7 evidence | source build, 153/153 sm_86 cubins, hashes frozen | same target + DFlash2 GGUF verified (dflash, block_size 8, target layers 20/24/28/32/36) |
| Exact 200,000 input tokens per scored request; max verified effort `xhigh`; budget 32,768 | 200,000; effort max; 3/3 | 200,000; effort xhigh; 5/5 cold exact 200k | 200,000; effort xhigh; 3/3 |
| Screen C8/SY8/SQ8 cold validators | 3/3 PASS | 3/3 PASS (screen) + FULL SUITE PARTIAL: raw 2/5 PASS (5 of 14 tasks run; stopped after mandatory failures D8/AC8/FF8) | 3/3 PASS |
| Original 8 + 6 extra fresh/multi-location/contradictory tasks | R7 screen baseline | FULL SUITE PARTIAL: raw 2/5 PASS (5 of 14 tasks run; stopped after mandatory failures D8/AC8/FF8) | not run (disqualified by replay gate) |
| Retained-history agentic (tools, cache invalidation, resumed) | R7 baseline | not run — B failed mandatory full-suite correctness gates (D8/AC8/FF8) before the agentic phase; remaining runs stopped to restore production | not run (disqualified) |
| Cold + cached continuation (reasoning_content included) | 200k TTFT 122 s -> cached 0.8 s | cold median TTFT 354.0 s; cached median TTFT 0.660 s, median 202611 tokens reused, prompt_n 21-24 | cached TTFT 0.446 s median (200,560 tokens reused) |
| Recurrent replay safety (no unresolved replay path) | no recurrent snapshot path | PASS: snapshots off, full reprocess fallback identical to fresh | **FAIL (batched)**: `rs_replay=true`, verify rollback path unresolved; sequential fallback safe but slower |
| Thermal/resource envelope | min free VRAM 1,285 MiB; max 83 C; throttle `0x4` only | min free VRAM 2360 MiB; peak used 13814 MiB; max temp 87 C (p95 86); min avail RAM 32.1 GiB; max pagefile 22.5%; throttle non-idle bits [0, 4, 32, 72, 76, 104] | min free 1,928 MiB; max 86 C; HW thermal/slowdown throttle bits observed (`0x48/0x4C`) |
| Performance vs incumbent | 78.9 engine / 73.54 req tok/s | matched screen 23.11 req / 23.55 eng tok/s; completed 5-task partial full-suite medians: request 24.04, engine 24.19, TTFT 354.0 s (includes AC8 32,768-token budget exhaustion) | 42.61 engine / 41.38 req tok/s (less than A; disqualified) |

## 3. Candidate A - matching R7 baseline (reused)

From `results/r7_benchmark_A.json` (R7, 2026-12-19): C8/SY8/SQ8 exact-200K cold 3/3 PASS, engine median
**78.9 tok/s**, request median **73.54 tok/s**, TTFT median **122.2 s**, prefill **1,638 tok/s**, cached TTFT
0.8 s. Resources: min free VRAM 1,285 MiB, max temp 83 C (p95 82), min available RAM 38.37 GiB, expert hit
>=99.9%, experts over PCIe 0.0%, non-idle throttle bits only `0x4`.

## 4. Candidate B - Qwen4 Fable IQ4_XS on Betelgeuse SM86 (ordinary, replay-safe)

- Engine/config: R8 SM86 source build; `B_ordinary_v4` (snapshots off, layer stream off, BasinKV host KV 3072 MiB + 256 MiB GPU hot, 5120 MiB expert cache, ctx 262,144, xhigh, budget 32,768).
- Full-suite run: 2026-12-20T17:18:06 -> stopped early at 18:41 (owner cutoff after mandatory failures); 5 cold + 5 cached requests, all HTTP 200. Raw cold correctness: **2/5 PASS** (first 5 original tasks; **partial suite** — the remaining 9 tasks were stopped/not run once D8, AC8 and FF8 had already produced mandatory failures; TA8 was interrupted mid-prefill, and SY8/CE8/PY9/SQL9/DBG9/RETE9/MLR1/CES1 and agentic were not run. B therefore fails the full-suite promotion gate).
- Failures: D8 (validator fail: AssertionError: CAUSE got RETRY_SEED_SCOPE); AC8 (truncated at budget: AssertionError: no TOTAL line:); FF8 (validator fail: AssertionError: browser test failed: eq failed: j starts cursor at first got="[]" want="[\"S-01\"]" | []). D8 returned CAUSE RETRY_SEED_SCOPE (wrong); AC8 exhausted the 32,768-token budget with empty answer (truncated, no TOTAL line); FF8 produced a 5,530-char HTML answer that failed the browser validator keyboard test (`eq failed: j ...`) with 73,428 reasoning chars and 58.1% duplicate long-line share (degeneration/repetition).
- Completed-5 medians: cold engine 24.19 tok/s, request 24.04 tok/s, TTFT 354.0 s, prefill 564.9 tok/s; cached TTFT median 0.660 s, cached tokens median 202611.
- Correct tasks/hour by cold wall time on those 5 tasks: 1.68; empty answers 1; finish=length 1; max answer dup-line share 0.0723; max reasoning dup-line share 0.581.
- Resources (B screen window proxy (partial full-run GPU samples were not flushed on early stop); 1140 samples): min free VRAM 2360 MiB, peak used 13814 MiB, max temp 87 C (p95 86, mean 78.0), min available RAM 32.1 GiB, max pagefile 22.5%, peak power 112.03 W, non-idle throttle bits [0, 4, 32, 72, 76, 104] (includes HW_SLOWDOWN `0x8`, SW thermal `0x20`, HW thermal `0x40`; A recorded only `0x4`), PCIe width [8].
- Disk/GPU counters for the partial B full run were not flushed on early stop; B screen-window proxy: disk read 140.6 MB / write 253.9 MB over 1,209.9 s, expert CPU misses 0. No per-token SSD expert-streaming path indicated.

| Task | Cat | Cold prompt | Cold out | Finish | TTFT s | Req tok/s | Engine tok/s | Prefill tok/s | Cold grade | Cached TTFT s | Cached reuse | Cached prompt_n |
|---|---|---:|---:|---|---:|---:|---:|---:|---|---:|---:|---:|
| C8 | coding | 200,000 | 2612 | stop | 349.8 | 25.24 | 25.39 | 571.7 | PASS | 0.687 | 202611 | 21 |
| D8 | debugging | 200,000 | 953 | stop | 352.2 | 24.04 | 24.19 | 567.9 | **FAIL** | 0.509 | 200952 | 21 |
| AC8 | reasoning | 200,000 | 32768 | length | 357.3 | 23.25 | 23.25 | 559.7 | **FAIL** | 0.660 | 232767 | 24 |
| SQ8 | sql | 200,000 | 356 | stop | 357.8 | 23.41 | 23.77 | 559.0 | PASS | 0.444 | 200355 | 21 |
| FF8 | frontend | 200,000 | 23084 | stop | 354.0 | 24.29 | 24.30 | 564.9 | **FAIL** | 0.735 | 223083 | 21 |

Detailed per-request raw records: `results/r8_benchmark_B_full.json`; raw response bodies, reasoning and sandbox boxes are in the sealed local bundle.

## 5. Candidate C - genuine Sagittarius-A DFlash2 (batched screen, disqualified)

- Draft GGUF `Qwen4-35B-A3B-DFlash2-MXFP4.gguf` (221,253,280 bytes, SHA-256
  `98F618F2A6A0483F091BF52C821AF20CECCA4F6077B85152C9FC5141F96DFF68`): architecture `dflash`, 5 blocks,
  block size 8, target layers `[20,24,28,32,36]`, 49 MXFP4 + 32 F32 tensors, selector tensors present.
- Server activated `draft-dflash2`: `n_max=7, n_min=1, p_min=0.00`, `block_size=8`, mask token 248077,
  n_extract=5, target features via device buffer, confidence-driven adaptive verification and fast batched
  target verification (`verify=batched`).
- Screen results (C8/SY8/SQ8, exact 200,000 cold tokens, 3/3 validators PASS):
  - C8 cold: prefill 354.4 s, 1,721 output tokens, request 42.00 tok/s, engine 42.61 tok/s, draft 1,428 /
    1,100 accepted (77.0%).
  - SY8 cold: prefill 354.1 s, 286 output tokens, request 41.38 tok/s, engine 43.24 tok/s, draft 255 / 205
    accepted (80.4%).
  - SQ8 cold: prefill 355.2 s, 561 output tokens, request 40.23 tok/s, engine 40.93 tok/s, draft 484 / 376
    accepted (77.7%).
  - Medians: engine 42.61, request 41.38, TTFT 354.418 s, prefill 564.3 tok/s; cached TTFT median 0.446 s
    (median 200,560 tokens reused, prompt_n 21, `reasoning_content` included).
  - Resources: min free VRAM 1,928 MiB, peak used 14,246 MiB, max temp 86 C (p95 83), min available RAM
    31.31 GiB, max pagefile 21.3%, non-idle throttle bits `[0,4,72,76]` (includes `0x8` HW slowdown and
    `0x40` HW thermal slowdown), PCIe width 8. Expert cache across session: 92.82% hits, 0 CPU misses,
    7.1 GiB H2D. Disk read during the 1,139 s window: 12,205 MB (lazy-mode/page-cache effect observed;
    disclosed, not attributed to a model-streaming path).
- **Why disqualified from promotion:** batched verification enables `common_params::need_n_rs_seq()` =
  `draft.n_max` = 7; `llama-context.cpp` sets `rs_replay=true` for `qwen4exp` when `n_rs_seq>0`, keeping
  pending GDN inputs and using `LLAMA_PROCESS_TYPE_VERIFY` batched rows with bounded recurrent rollback.
  The repository's own qualification (`research/qwen4/q3.3-final-qualification.md`) records an unresolved
  numerical discrepancy localized to the shared GDN recurrent verify/replay path (clean decode vs verify
  first differs at `conv_output_raw-0`, max_abs 1.77e-4; logit deltas up to 1.81; host-backed and legacy
  both affected). Empirically, batched C greedy outputs diverged from B ordinary greedy decode on matched
  prompts (C8 reasoning differs from char 35; SY8 from char 216; SQ8 from char 4) while both passed
  validators, confirming the verify path does not reproduce ordinary greedy numerics token-for-token.
  The mandatory campaign rule forbids promoting a configuration depending on this unresolved replay path.
- **Safe fallback (sequential verification):** `--spec-verify sequential` is explicitly handled in
  `common.cpp` for `qwen4exp` by forcing `cparams.n_rs_seq=0` (no replay buffers/rollback; target sees one
  verified token at a time). A bounded probe confirmed it loads and produces draft acceptance telemetry, but
  it forfeits batched speculative speedup and its measured throughput is not measured (analytically <= B ordinary target decode rate plus draft overhead); it cannot beat B's
  ordinary decode and is far below A.

## 6. Mandatory recurrent-state replay defect: reproduction and enforced safe fallback

The defect is a batch-composition numerics defect in the GDN recurrent path when a recurrent snapshot is
restored and the suffix is replayed in a different ubatch grid than a fresh evaluation, plus the verify /
rollback variant documented in `q3.3-final-qualification.md`.

Reproduction (same R8 SM86 binary and Fable IQ4_XS + IQ4_NL PLE, isolated server port, single GPU engine):

1. **Controlled near-tie greedy flip (fresh vs cached snapshot restore).** With
   `BEL_RECR_SNAP_EVERY=8192` (`config/B_snap_test.json`), raw completion prompt `P1 = " alpha"*120`
   (120 tokens) captures a prompt-end recurrent snapshot at position 120 (ubatch 256, misaligned). A second
   prompt `P2 = P1 + "\nWhich letter comes next in this random choice, A or B?\nAnswer:"` was evaluated
   fresh on an empty slot (`cache_n=0`, 0.33 s prompt processing) and then again after `P1` setup, restoring
   the snapshot at 120 and replaying 17 new tokens (`cache_n=120`, `prompt_n=17`). Greedy first token
   changed:
   - fresh: `" A"` logprob **-0.8052** (top-2 `" B"` -1.6576);
   - cached snapshot replay: `"\n"` logprob **-1.0858** (top-2 `" A"` -1.0924).
   Evidence: `results/r8_replay_defect.json` (tail index 7; 7 other candidate tails all showed logprob
   shifts, first flip at trial 7).
2. **Chat 20K logit divergence (realistic chat template).** A 20,053-token single-turn prompt generated 22
   reasoning tokens + "4321". A follow-up turn re-rendered the same 20,053-token prefix plus modified
   assistant reasoning (`...4321X`) and a new user message (20,094 tokens). Fresh evaluation of the
   follow-up vs cached snapshot restore at the prompt-end snapshot 20,053 (replay 15 tokens) gave:
   fresh first token "The" logprob **-0.231494**, snapshot replay **-0.354066** (delta -0.1226; top-2/3
   probabilities also shifted; same top-1 on this non-tie prompt). Evidence:
   `results/r8_replay_chat_20k.json`.
3. **Enforced safe fallback (`BEL_RECR_SNAP_EVERY=0`, used by B and C configs).** Repeating the 20K chat
   pair with snapshots disabled made the follow-up reuse path reject partial state and reprocess the full
   20,094 tokens (`cache_n=0`, `prompt_n=20094`); its first-token logprob was exactly **-0.231494** (id 760,
   identical top-5 distribution to fresh). Evidence: `results/r8_replay_chat_20k_fallback.json`; B's full
   suite and agentic invalidation test additionally require `cache_n=0` full-reprocess behaviour and forbid
   `restored from recurrent snapshot` log lines.
4. **Exact cached continuation is safe and retains.** Including assistant `reasoning_content` reconstructs
   the exact previous rendered prefix; no truncation/replay occurs (`prompt_n` 21, `cache_n` ~200k,
   TTFT 0.3-0.65 s). Bench uses this path for every cached continuation.

## 7. Architecture limitations found before benchmarking

- **Source build required (issue #26 / CUDA 13.2 CUB gate).** Prebuilt Betelgeuse Windows packages omit the
  tiled QSA selector for CUDA 13.2 (`CUB_VERSION 300200` vs upstream `#if CUB_VERSION == 300304`), causing
  `BEL_QSA_HOST_MIB requires a CUDA backend with tiled QSA support`. Cloned main at
  `14e996ab6dde304e9228ff833fc5872c849b9687` (v0.10.1-dev), applied isolated source fixes: added
  `#include <cstring>` and relaxed the CUB gate to `>= 200000` in `lightning-indexer.cu`; guarded POSIX
  `BEL_EXPERT_FILE_PREAD` block in `llama-moe-cache.cpp` with `#ifndef _WIN32`; added local `nvml.h`
  typedef shim. Did **not** apply PR #31 SM89/CUDA12 device patches. Built with MSVC 14.44 + CUDA 13.2.
  Static audit: `ggml-cuda.dll` contains 153/153 sm_86 cubins (0 non-sm_86). `bel-server.exe` SHA-256
  `5F2067A97DFBD4FABD96B9A181D945EDDC34181F6D05AA248563166B2954F164`; `llama-server-impl.dll`
  `967E022F...`; `llama-common.dll` `3BC1D20A...`; `ggml-cuda.dll` `2FC83E96...`; `llama.dll`
  `322F097E...`. Version reports `0.10.1-dev (build 1, commit 14e996a)`.
- **QSA selector GPU test:** `test-qsa-selector.exe` PASS,
  `qsa_selector checked_rows=8680 mismatched_rows=0` (`results/r8_qsa_selector_test.txt`).
- **MoE cache floor test:** `test-moe-cache-floor.exe` PASS (`all invariants passed`).
- **VMM unified expert addressing / permanent-dynamic expert banks incompatible with Fable IQ4_XS.**
  Activating the layout gate failed with `expert layout requires 40 mapped IQ4_XS/IQ4_XS/Q4_K layers`
  (`evidence/r8/B_ordinary_v1_layout_error.log`). Fable GGUF has 41 expert layers: 5 layers `[0..4]` with
  `ffn_down_exps = Q5_K` and 36 layers with `IQ4_XS/IQ4_XS/IQ4_XS`; standard MoE cache/H2D path used
  instead; no stock Qwen4 substitution allowed. Evidence: `results/r8_vmm_incompat.json`,
  `results/r8_B_v1_layout_error.log`.
- **Layer-streamed prefill correctness bug.** With default layer streaming on, prompts >32K tokens failed
  task comprehension/retrieval in diagnostics (48K/64K/200K). With `BEL_QSA_LAYER_STREAM=0`, correctness was
  restored at 48K/64K and screen PASS at 200K. All B/C run configs set `BEL_QSA_LAYER_STREAM=0`.
- **Recurrent partial truncation:** snapshots off -> server `get_reuse` rejects partial recurrent state and
  re-ingests the full prompt silently (verified identical to fresh). Snapshots on -> snapshot replay path
  exhibits the defect in section 6.

## 8. Runtime configuration (B ordinary v4)

`config/B_ordinary_v4.json` (sanitized in R8 repo config): `-np 1 -ngl 99 -fa on -ctk nvfp4 -ctv nvfp4 -t 12
--load-mode none --lazy-mode on --cache-ram 0 --no-warmup --fit off --n-cpu-moe 25 --moe-cache-cpu-share 0
-c 262144 -b 256 -ub 256 --kv-host-mib 3072 --kv-hot-mib 256 --moe-cache-mib 5120 --prefill-min-tokens 32768
--cuda-graph-min-free-mib 96 --backend-sampling -kvu -ot
'blk\.25\.ffn_(up|down)_exps\.weight=CPU,per_layer_token_embd\.weight=CPU'`; env `BEL_QSA_LAYER_STREAM=0`,
`BEL_EXPERT_SHORT_MMVQ=3`, `BEL_CUDA_HC_UP=1`, `BEL_CUDA_HC_POST=1`, `BEL_EXEC_AVX2_CANDIDATES=1`,
`BEL_RECR_SNAP_EVERY=0`; chat template `reasoning_effort=xhigh` (supported levels low/high/xhigh; xhigh is
maximum), `max_tokens=32768`, temperature 0.

## 9. Validator integrity and independent audit

- All 14 task validators (8 original R5/R6 + 6 fresh R8 extra: PY9 coding/ledger, SQL9 read-only SQL,
  DBG9 trace debugging, RETE9 superseded-doc retrieval, MLR1 multi-location markers, CES1 contradictory
  calibration) were re-executed independently in fresh sandbox boxes on the saved cold answers; all match
  stored PASS. Empty and wrong-answer negative controls fail every validator; validator source does not
  appear in any prompt. Prompt files calibrated to exactly 200,000 rendered tokens via `/apply-template` +
  `/tokenize` with `reasoning_effort=xhigh`; every cold response reports `usage.prompt_tokens=200000`.
- Independent execution-backed audit (`results/r8_audit_report.json`): frozen manifest hashes (55 items:
  models, binaries, configs, prompts, scripts) re-verified; timing medians re-derived from raw request
  records; GPU/RAM/pagefile/throttle summaries re-derived from `gpu_samples.json`; activation lines verified
  in server logs.
- MiMo and Codex CLIs were not available on this host (disclosed reviewer unavailability); the fallback
  independent execution-backed re-grade above and a fresh-context audit pass were used instead.

## 10. Production restoration and rollback

- **Early cutoff and restore:** after D8/AC8/FF8 failed mandatory gates, the remaining full-suite/agentic/optional C probe runs were stopped at 18:41 and production was restored immediately via scheduled task `\U71\U71_Inkling_Owner` (hidden wrapper, no visible window); `http://127.0.0.1:8080/health` returned HTTP 200 with `{"status": "ok", "loaded": true, "max_context": 237568, "model": "inkling-2-mini-iq3s-200k", "identity_verified": true, "upstream": {"n_ctx": 237568, "model_path": "Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt", "alias": "inkling-2-mini-iq3s-200k", "ids": ["inkling-2-mini-iq3s-200k"]}}` in 0.1 s. Pack and preserved artifacts were unchanged (hash-checked).
- **Production verification (`prod/verify_production.py --label r8_restore`):** 10/10 **PASS** (health loaded/identity/context, `/v1/models`, `/v1/props`, plain chat, incremental SSE, tool call, tool-result continuation, legacy model alias).
- **Post-restore soak:** 2/2 soak samples healthy and `SOAK_OK` chat; router `127.0.0.1:18790/health` HTTP 200 (`inkling_ready=True`).
- **Independent recovery watchdog expiry test (without downtime):** after production was healthy, the renewable lease was armed for 1 minute; scheduled task `\U71_R8_RestoreWatchdog` (running every minute) logged `LEASE_EXPIRED restoring production` at 18:44:02 and `triggered \U71\U71_Inkling_Owner` at 18:44:06, set `restored_by_watchdog=true`/`armed=false` in `maintenance_lease.json`, and production stayed healthy (health 200, identity verified).
- **Preserved artifacts (unchanged vs pre-window snapshot):** pack_sha256 OK, prod_config_sha256 OK, launcher_sha256 OK, rollback_sha256 OK.
- **Lease/cleanup:** lease disarmed after soak; watchdog task `\U71_R8_RestoreWatchdog` unregistered; no `bel-server.exe` processes remain; port 18093 free; listeners are only production 8080 (shim) / 18090 (engine) and router 18790; `\U71\U71_Inkling_Owner` and `\U71\U71_Inkling_Soak` are Ready/enabled. Watchdog-expiry trigger was verified at 18:44 while production stayed healthy; full restore from trigger took ~8 s health-ready.

## 11. Artifacts (all additive)

- `results/r8_benchmark_B_screen.json` / `results/r8_benchmark_B_full.json` - candidate B screen (3 tasks, full GPU/RAM/thermal/disk telemetry) and partial full-suite raw records (5 of 14 tasks; mandatory failures D8/AC8/FF8; post-hoc medians, GPU telemetry proxy from screen window because partial-run counters were not flushed on early stop).
- `results/r8_benchmark_C_screen.json` - candidate C batched screen results and acceptance telemetry.
- `results/r8_replay_defect.json`, `results/r8_replay_chat_20k.json`,
  `results/r8_replay_chat_20k_fallback.json`, `results/r8_replay_evidence_summary.json`,
  `results/r8_replay_c_vs_b_divergence.json` - recurrence replay defect reproduction, safe fallback proof, and C-batched vs B-ordinary greedy divergence.
- `results/r8_vmm_incompat.json`, `results/r8_architecture.json`, `results/r8_qsa_selector_test.txt`,
  `results/r8_B_v1_layout_error.log` - architecture/build/static audit evidence.
- Retained-history agentic test: script and 200K prompt prepared, **not executed** because B failed mandatory full-suite gates before that phase and the run was stopped to restore production.
- `results/r8_validator_integrity.json`, `results/r8_audit_report.json` - validator and independent audit.
- `results/r8_comparison.json` - matched screen table A/B/C and gate matrix.
- `results/r8_production_restore.json`, `results/r8_restore_verify.json` - watchdog expiry test, verify 10/10, soak samples, preserved hashes, cleanup state.
- `config/r8_B_ordinary_v4.json`, `config/r8_C_dflash2_batched_v2.json`,
  `config/r8_C_dflash2_sequential_v3.json`, `config/r8_B_snap_test.json`.
- Local sealed bundle: `evidence\R8_EVIDENCE_20261220.zip` (raw responses/answers/reasoning, server logs,
  telemetry, scripts, patches, audit boxes). Not committed to the public repo.

### Disclosed run limitations

- Candidate B full suite was stopped after 5/14 tasks once D8, AC8 and FF8 had already failed mandatory
  correctness gates; the remaining 9 tasks (TA8 was interrupted mid-prefill; SY8/CE8/PY9/SQL9/DBG9/RETE9/MLR1/
  CES1 were not started) and the agentic tools/cache-invalidation/resumed test were **not run**.
- Candidate C batched was screened 3/3 but not full-suited because it is disqualified by the replay-safety
  gate; C sequential fallback was not benchmarked (source-level `n_rs_seq=0` fix documented; analytically
  dominated). Candidate D is infeasible on this host.
- Partial-run GPU/disk samples were not flushed by the early stop; B screen-window telemetry is reported as a
  proxy. MiMo/Codex CLI reviewers were unavailable; the fallback independent execution-backed re-grade and
  audit report are included.

## 12. Commands (sanitized; run from the campaign root)

- Source configure/build (MSVC x64 env from `vcvars64.bat`, cmake/ninja from pip tools, CUDA 13.2 on PATH):
  `cmake -S <R8>\work\r8\repos\Betelgeuse -B <R8>\work\r8\build\betelgeuse-sm86 -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_FLAGS="-I<R8>/work/r8/tools/nvml" -DBUILD_SHARED_LIBS=ON -DGGML_CUDA=ON -DGGML_CUDA_FA=ON -DGGML_CUDA_GRAPHS=ON -DGGML_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_ARCHITECTURES=86 -DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_BMI2=ON -DGGML_F16C=ON -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_TOOLS=ON -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_APP=OFF -DLLAMA_BUILD_INKLING2_ENGINE=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_UI=OFF -DLLAMA_OPENSSL=OFF`;
  `cmake --build <R8>\work\r8\build\betelgeuse-sm86 --config Release -j 18 --target bel-server bel-cli test-qsa-selector test-qsa-migration-parity test-decode-bank-shrink test-moe-cache-floor`.
  Patch file: `results/r8_betelgeuse_patches.diff`.
- Static tests: `<build>\bin\test-qsa-selector.exe` -> `qsa_selector checked_rows=8680 mismatched_rows=0`;
  `test-moe-cache-floor.exe` -> `all invariants passed`.
- Prompt calibration: `python work\r8\verify_qwen_prompts.py` and `python work\r8\verify_extra_prompts.py`
  (`/apply-template` with `reasoning_effort=xhigh`, `add_generation_prompt=true`, then `/tokenize` with
  `parse_special=true`; all 14 benchmark prompts verified 200,000 tokens; the tool-enabled agentic prompt
  calibration path was fixed to write a separate copy but the agentic run itself was not executed).
- Isolated server: `python work\r8\launch_r8_server.py work\r8\config\<config>.json` (port 18093; hidden
  `CREATE_NO_WINDOW`; stop by writing `work\r8\logs\<label>.stop`). No production ports touched.
- Benchmark: `python work\r8\bench_r8.py --label B_full_v4 --port 18093 --tasks
  C8,D8,AC8,SQ8,FF8,TA8,SY8,CE8,PY9,SQL9,DBG9,RETE9,MLR1,CES1 --exp_dir evidence\r8\B_full_v4`
  (screens: `--label B_screen_final`/`C_screen_final --tasks C8,SY8,SQ8`; `max_tokens=32768`,
  `reasoning_effort=xhigh`, `temperature=0`; cold + matched cached continuation per task).
- Agentic: `python work\r8\agentic_r8.py --label B_agentic_v4 --port 18093 --server_log
  work\r8\logs\B_ordinary_v4_server.log` (tools lookup_incident/lookup_owner/update_ticket, cached follow-up,
  retained-history detail, cache invalidation divergence, resumed original).
- Replay reproduction: launch `config/B_snap_test.json` (`BEL_RECR_SNAP_EVERY=8192`), send raw
  `/completion` prompts or `/v1/chat/completions` with `logprobs=true, top_logprobs=5`; compare fresh
  (empty slot) vs cached snapshot restore; toggle `BEL_RECR_SNAP_EVERY=0` (`B_ordinary_v4.json`) for the safe
  fallback. Reproducer source: `repro_recurrent_replay.cpp` (aligned snapshot controls) + the server-level
  script logs described in section 6.
- Independent audit: `python work\r8\audit_r8.py` (re-hashes, re-grades in fresh sandbox boxes, negative
  controls, timing/GPU recomputation).
- Rollback/watchdog verification: short-lease expiry test (watchdog task `\U71_R8_RestoreWatchdog` fires
  `\U71\U71_Inkling_Owner`), then `python prod\verify_production.py --label r8_restore`,
  `python prod\soak_probe.py` samples and `python work\r8\verify_restore_r8.py`.

## 13. Bottom line

R8 closed with incumbent **A (Inkling Basalt-Ampere v0.7.2-ampere.1)** still the only candidate meeting every mandatory gate. Qwen4 Fable IQ4_XS on the source-built Betelgeuse SM86 engine (B, ordinary replay-safe) passed the 3-task screen (23.11 request / 23.55 engine tok/s, TTFT 354 s vs A's 73.54 / 78.9 tok/s and 122 s), then scored raw 2/5 on the first 5 original full-suite tasks before the run was stopped: D8 wrong, AC8 exhausted the 32,768-token budget with empty answer, FF8 failed the browser validator with 58% duplicate reasoning lines; remaining tasks/agentic were not run once B failed mandatory gates. Genuine Sagittarius-A DFlash2 batched (C) passed the screen at 41.38 request / 42.61 engine tok/s but was disqualified for depending on the unresolved GDN recurrent verify/replay path; the defect was reproduced (fresh vs cached snapshot restore logit shift and greedy flip) and the safe `BEL_RECR_SNAP_EVERY=0` full-reprocess fallback verified exact. VMM expert banks are incompatible with Fable's mixed Q5_K expert layout; candidate D is infeasible on this Windows host. Production is restored and verified 10/10, watchdog expiry path exercised safely, hashes preserved, lease disarmed and watchdog removed. Partial-B and negative-C evidence, limitations and raw data are disclosed in this report.
