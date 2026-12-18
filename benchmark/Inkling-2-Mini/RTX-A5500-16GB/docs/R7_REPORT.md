# R7 - Basalt-Ampere vs Basaltere v2.1 (sm_86) and Inkling DFlash2 screening

Additive to R6.1/R6/R5 in this directory. No previous files overwritten; previous commits preserved.
Window: 2026-12-19 01:33:37-02:33:37 (+04). Production was not promoted automatically and remains
Basalt-Ampere v0.7.2-ampere.1 on 127.0.0.1:8080, alias `inkling-2-mini-iq3s-200k`, pack SHA-256
`DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526`.

## 1. Outcome

| Candidate | Verdict | Evidence |
|---|---|---|
| **A - Basalt-Ampere v0.7.2-ampere.1** (current production) | **BENCHMARKED - PASS** | 3/3 cold validators PASS (C8, SY8, SQ8), 6/6 HTTP 200, 0 failures. Cold engine median **78.9 tok/s**, request median **73.54 tok/s**, TTFT median **122.2 s**, prefill **1,638 tok/s**, DSpark acceptance **71%**, draft length **3.9**. Cached continuation TTFT median **0.8 s**, request median **51.73 tok/s**, 199,999 tokens reused. Experts: hit >= 99.9%, PCIe max 0.0%. GPU: min free VRAM **1,285 MiB**, max temp **83 deg C** (p95 82), min available RAM **38.37 GiB**. |
| **B - Basaltere v2.1 (latest sm_86 release)** | **NOT BENCHMARKED - NEGATIVE** | Release archive has no `uv.lock` (serve refuses to start). After copying `uv.lock`/`pyproject.toml` from the v2.1 source commit, the binary still refuses the pack: it was built with `BASALT_MODELS=qwen4exp` only and omits `inkling2`. No other release asset exists; no CMake/MSVC toolchain installed to rebuild in-window. No B performance numbers exist and none are inferred. |
| **C - Genuine Inkling 2 Mini DFlash2** | **NOT TESTED - BLOCKED / NEGATIVE** | Basaltere supports DFlash2 only as a converter step (`--checkpoint INKLING2_DIR --dflash2 DIR`) requiring a `DFlash2DraftModel` BF16 checkpoint dir (`config.json` + `model.safetensors`) and building a new pack with `dflash2.*` replacing `dspark.*`. The existing sealed pack carries DSpark and must be reused as-is. Local `dflash2.safetensors` is Strata-quantized (`format=strata-dflash2-q1`, `.q/.s` tensors, no `config.json`), not a convertible `DFlash2DraftModel` directory. Repacking/requantizing or downloading a new checkpoint is out of scope. |

**Winner / promotion:** none. Candidate A remains the production engine unchanged.

## 2. Matched conditions

- Reused existing sealed pack `Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt` (12,838,863,837 bytes, SHA-256 above).
  SHA-256 and mtime verified identical before and after both maintenance windows; zero writes to the pack.
- No requantization, no pack rebuild, no model downloads.
- Config: `kv nvfp4`, `max-context 237568`, `spec 8`, `vram-reserve-mib 1536`, `reasoning-effort max`,
  `max_tokens 32768`, `temperature 0`, exact **200,000-token** prompts (C8 coding, SY8 reasoning/synthesis,
  SQ8 retrieval/SQL), each followed by a matched cached continuation in the same session.
- Grader: existing R5/R6 `work/bench2.py` execution validators (`extract` + task validators).
- Engine run on isolated port 18093 while production was stopped inside serial maintenance windows.
- Telemetry: continuous 1 s nvidia-smi sampling (VRAM used/free, temp, SM/mem clocks, power, throttle bits)
  plus `psutil` available RAM; engine `done` lines for request-level decode, prefill, TTFT, accepted-draft
  (`acc`, `dl`), expert cache (`hit`) and PCIe share; `/metrics` snapshot; internal engine log.
- Standing owner rules honored: no visible console windows anywhere (hidden/no-window subprocess creation);
  production stopped via `inkling_ctl_basalt.py stop` and restarted only through scheduled task
  `\U71\U71_Inkling_Owner` -> hidden wrapper -> `ensure`.

## 3. Candidate A - Basalt-Ampere v0.7.2-ampere.1 (benchmarked)

Engine binary SHA-256 `2609A64D8B6042887488F6A7E3E1602391EE5265408748C7CC9CE622F7F62296`.
Boot 10.6 s (qualified ready at 01:43:34); 6 requests (3 cold + 3 cached), all HTTP 200.

| Request | Prompt tokens | Output | Finish | TTFT | Request tok/s | Engine tok/s | Prefill tok/s | acc % | dl | hit % | PCIe % | Grade |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| C8_cold (coding) | 200,000 | 3,189 | stop | 115.2 s | 73.54 | 78.9 | 1,751 | 71 | 3.9 | 100.0 | 0.0 | **PASS** |
| C8_cached | 502 (199,999 cached) | 477 | stop | 0.8 s | 50.48 | 51.2 | - | 50 | 2.3 | 99.9 | 0.0 | HTTP 200 |
| SY8_cold (reasoning) | 200,000 | 954 | stop | 122.2 s | 82.64 | 83.7 | 1,638 | 78 | 4.5 | 99.9 | 0.0 | **PASS** |
| SY8_cached | 31 (199,999 cached) | 669 | stop | 0.3 s | 80.86 | 81.3 | - | 78 | 4.4 | 100.0 | 0.0 | HTTP 200 |
| SQ8_cold (retrieval/SQL) | 200,000 | 1,359 | stop | 122.4 s | 60.00 | 60.4 | 1,635 | 59 | 2.7 | 100.0 | 0.0 | **PASS** |
| SQ8_cached | 106 (199,999 cached) | 467 | stop | 0.9 s | 51.73 | 52.2 | - | 57 | 2.5 | 100.0 | 0.0 | HTTP 200 |

- All cold prompts reported exactly 200,000 prompt tokens; all outputs ended by stop (budget 32,768 never hit).
- **Accepted-draft telemetry:** cold `acc` 59-78% (median 71%), `dl` 2.7-4.5 (median 3.9); cached `acc` 50-78%.
- **Correctness vs HTTP:** 3/3 cold answers pass validators (C8, SY8, SQ8); cached continuations are prefix-cache
  checks (199,999 reused tokens, 0.3-0.9 s TTFT versus 115-122 s cold) and were not re-graded.
- **Repetition check:** answer duplicated-long-line share 0.0 on all six responses. Reasoning duplicate share is
  0.0 for SY8/SQ8 and 0.40 for C8_cold: 14 unique long code lines each appear exactly twice in planning
  (e.g. `for k, v in item.items():`, `if ch == "-" and out and out[-1] == "-":`), benign code inspection
  repetition, not loop degeneration; disclosed as a negative observation even though the answer passes.
- **Expert residency / no SSD streaming:** engine log shows `VRAM reserve: 1536 MiB (--vram-reserve-mib)`,
  `drafter: DSpark, 3 layers reading target visits 5, 23, 41 ... 0.43 GiB on the GPU`, `KV pool: 3458 MiB,
  237568 positions`, and elastic spill copying all 812 host-staged experts back to the card (2.22 GiB).
  Serving telemetry: expert hit 99.9-100.0%, routed experts over PCIe 0.0% on every request; no SSD path.
  Startup placement replanned once (`963 MiB short ... replanning fixed experts (1/3)`) as in R6.1.
- **Resource envelope (443 samples across the A window):** peak used VRAM 14,889 MiB, min free 1,285 MiB; temp max 83 deg C,
  p95 82, mean 77.2; min available RAM 38.37 GiB; peak power 181.81 W; max SM 1,912 MHz, mem 7,801 MHz;
  non-idle throttle bits only `0x4` (SW power cap; no thermal/hardware slowdown bits).
- **Caveat (bounded run):** decode throughput is measured on three exact-200K cold requests plus three cached
  continuations in one window; it is not a repeat of R6's 1,625 s sustained soak. C8 decode is lower than SY8
  (78.9 vs 83.7 engine tok/s), consistent with output/task mix.

## 4. Candidate B - Basaltere v2.1 (negative result)

Checked repository `https://github.com/ArminWylin/Basaltere`; latest release tag `v2.1` (published
2026-12-18), title "Basaltere v2.1 - Spec 8 Decode, 524K NVFP4 KV & Inkling 2 Mini (sm_86)".
Source commit `86e7ee176a1ccf9a8fe51672e0d0de02b057b33b`. Only release asset:
`basaltere-v2.1-win64-sm86.zip` (78,086,850 bytes, SHA-256
`6c57cc5be859fcb6802bda466659e731ea62ad567500d878c60ac0677f86267e`). Binary `basalt.exe`
SHA-256 `31617811210c21123f2f7510a75102853a59a986e98cda7c5e3dcdfda77171b8`, reports `v0.8.0`; static
audit confirms 127/127 ELF cubins are `sm_86` (0 non-sm_86), and source has `src/models/inkling2/` plus
`dflash2.*` files.

Actual execution results (authoritative over release notes):

1. **Packaging defect:** extracted archive is missing `uv.lock`. `basalt serve` refused to start:
   `basalt serve: error: ...\uv.lock cannot be read ([Errno 2] No such file or directory ...): download Basalt again`.
   Mitigated locally by copying `uv.lock` and `pyproject.toml` from the v2.1 source clone; Python 3.12
   packages already matched all 9 pins exactly (numpy 2.5.3, jinja2 3.1.6, markupsafe 3.0.3,
   regex 2026.9.10, pyyaml 6.0.3, tqdm 4.70.1, pillow 12.3.0, pypdf 7.0.1, psutil 7.2.2).
2. **Architecture omitted from the shipped binary:** after passing dependency checks, the server refused the
   unchanged pack:
   `architecture is 'inkling2', a Basalt model this build left out (built with BASALT_MODELS=qwen4exp); rebuild with cmake -DBASALT_MODELS="qwen4exp;inkling2" to load it`.
   The v2.1 release therefore does **not** load Inkling 2 Mini despite its title and despite having the source
   files. This is the decisive compatibility negative for candidate B.
3. **Cannot rebuild in-window:** `cmake`, `ninja` and `cl.exe` are absent; Visual Studio install only has
   Installer/Shared (no VC C++ build tools / `vcvars64.bat`); CUDA 13.2 `nvcc.exe` exists but no host C++
   compiler. Installing a toolchain is outside this campaign's scope. No throughput, accuracy or telemetry
   numbers were produced for B and none should be attributed to it.

## 5. Candidate C - Genuine Inkling DFlash2 (blocked / negative)

- Basaltere's Inkling2 converter (`tools/convert/checkpoint_inkling2.py: Dflash2`) accepts a directory with
  `config.json` `architectures == ["DFlash2DraftModel"]` and BF16 `model.safetensors`, embeds it as `dflash2.*`
  in a newly converted pack in place of `dspark.*` (`--checkpoint INKLING2_DIR --out MODEL.basalt --dflash2 DIR`).
- The sealed production pack already contains the DSpark drafter (`dspark.*`); R7 requires reusing it as-is
  with no requantization/rebuild. Adding DFlash2 would mean rebuilding a new pack from the official checkpoint.
- Local `models\A_IQ3S\dflash2.safetensors` (551,600,700 bytes) is a Strata-quantized file
  (`format=strata-dflash2-q1`, `variant=mix`, 121 tensors using `.q`/`.s` layout, hidden 2304 / vocab 200058
  geometry), with no `config.json`; it is not a Basaltere `DFlash2DraftModel` BF16 directory.
- Additionally B cannot load `inkling2` at all in its released form. C is therefore recorded as blocked/not
  tested; it was not benchmarked and makes no performance claim.

## 6. Maintenance windows and production restoration

| Window | Time (+04) | Actions | Result |
|---|---|---|---|
| 1 | 01:42:36-01:56:29 | Disabled owner task, controller stop (`inkling_ctl_basalt.py stop`, ports released), ran A (01:43:24-01:51:26), attempted B (failed at missing `uv.lock` 01:55:27), re-enabled + started `\U71\U71_Inkling_Owner` | A complete 0 failures; prod ready in 12.1 s after trigger; `verify_production.py` 10/10 PASS |
| 2 | 02:01:58-02:04:33 | Repeated stop; ran B after copying `uv.lock` (refused `inkling2` at 02:03:09); restored via scheduled task | Prod ready in 16.2 s; `verify_production.py` 10/10 PASS; soak sample 02:04:22 local: healthy, chat_ok |

Two windows were used instead of one because B failed first on a release packaging defect and then on an
architecture omission; production was down about 13 minutes in window 1 and about 2 minutes in window 2, and was
restored and verified after each window.

- Pack SHA-256 and mtime unchanged after both windows.
- Production config `prod\basalt_config_prod.json`, launcher/router files, Claude Code shortcuts/provider
  profiles, bridges and rollback assets were not modified; no promotion performed.
- Live post-restore snapshot: health `ok / loaded / identity_verified`, `inkling-2-mini-iq3s-200k`, context
  237,568; router `fusion-v10.3-inkling-tokenrouter` healthy; `\U71\U71_Inkling_Owner` Ready,
  `\U71\U71_Inkling_Soak` Ready; soak persisted at 02:04:22.

## 7. Artifacts (all additive)

- `results/r7_benchmark_A.json` - candidate A request table, medians, GPU/RAM/thermal telemetry, engine log facts.
- `results/r7_basaltere_negative.json` + `results/r7_basaltere_load_error.log` - candidate B negative evidence.
- `results/r7_compatibility.json` - A/B/C compatibility matrix, cubin audit, DFlash2 path analysis.
- `results/r7_production_restore.json` - verify 10/10, soak samples, live snapshot, preserved file hashes.
- `config/r7-isolated-benchmark-18093.json` - sanitized isolated-port config used for A (and B attempt).
- Local sealed bundle: `evidence\R7_EVIDENCE_20261219.zip` (per-request responses/answers/reasoning, engine and
  server logs, gpu samples, scripts). Not committed to the public repo.

## 8. Bottom line

R7 produced a clean exact-200K baseline measurement of production A (78.9 engine / 73.54 request tok/s cold,
3/3 accuracy, full expert cache with zero PCIe/SSD traffic, 1,285 MiB minimum VRAM headroom, 83 deg C max)
and two documented negatives: the only Basaltere v2.1 sm86 release cannot load `inkling2`, and genuine Inkling
DFlash2 cannot be attached to the existing sealed pack without a rebuild. Production stays on
Basalt-Ampere v0.7.2-ampere.1. Practical follow-up only if desired: build Basaltere from source with
`cmake -DBASALT_MODELS="qwen4exp;inkling2"` on a machine with CUDA host toolchain, or wait for an upstream
sm86 release that actually registers `inkling2`.
