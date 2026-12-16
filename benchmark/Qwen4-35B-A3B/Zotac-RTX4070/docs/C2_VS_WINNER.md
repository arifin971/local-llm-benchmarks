# C2 vs the deployed winner - complete measured comparison

**Date:** 2026-12-16
**Candidate:** C2 = Qwen4-35B-A3B-DeepSeek-V4.1-Flash-Coding-Distilled-GGUF-Q4_K_M
(PolyStrata mapped MTP8)
**Reference:** the deployed sealed winner = Qwen4-35B-A3B GSQ-RCO IQ3_XXS (Strata MTP2,
127.0.0.1:8080)
**Deployment:** none. The winner was stopped for the run, then restored and health-verified
after it.

This is the first Q4-class candidate in this campaign to complete the full matched 20-task
suite at ~180K actual context. The comparison covers accuracy (raw and assisted), generation
and prefill speed, task-only engine RAM, retrieval, the fresh suite, and frontend
build/Playwright validation. It is published as an additive release; v1.0.0-v1.5.0 are
untouched and no deployment change was made.

## Bottom line

| Question | Result |
|---|---|
| Raw matched-20 accuracy | **18/20** (reference **19/20**) - one task behind |
| Assisted accuracy (one-attempt repair) | **19/20** (reference **20/20**) - one task behind |
| Coding/SQL raw | **14/15** (reference 15/15); RD01 raw was blocked by the isolation policy before execution, repair PASS |
| Coding/SQL assisted | **15/15** (reference 15/15) - tie |
| Frontend raw | **4/5** (reference 4/5) - tie; RF04 fails 2 Playwright checks |
| Frontend assisted | **4/5** (reference 5/5) - the RF04 repair did not fix the 2 failures |
| Generation speed | **median 123.5 tok/s** over 20 tasks; **122.8** coding-only (reference **105.194**) - **+17.4%**, above the 90-120 target band |
| Prefill | **2,323.4 tok/s** cold carrier; **3,147.3 tok/s** warm task median (reference ~2,739 RET2 leg) |
| Task-only engine RAM | Private peak **15.65 GiB**; WorkingSet peak **20.19 GiB**; LOAD min available 21.087 GiB |
| >=6.0 GiB available-RAM gate | **FAILED - lowest 3.179 GiB at RQ08** (pre-RQ08 floor 6.564; frontend block 3.753-4.597) |
| Qualifies for deployment | **No** - one task below the accuracy bar and the RAM gate failed |

The performance result is real: C2 is faster than the deployed winner and is the first mapped
Q4-class candidate to finish the suite. The disqualifier is memory: the >=6.0 GiB gate was
breached by long decodes (RQ08 and the frontend block), exactly where the decode-residency law
predicted. No threshold was reduced; the run was measured ungated (3.0 GiB crash guard only)
so the accuracy and speed numbers the owner asked for could be produced.

## 1. Systems compared

| | Winner (deployed, frozen reference) | C2 (this measurement) |
|---|---|---|
| Weights | GSQ-RCO IQ3_XXS native expert pack (Q3-class) | DeepSeek-V4.1-Flash-Coding-Distilled Q4_K_M, single-file GGUF, 21,997,876,448 B |
| Weight SHA-256 | pinned in winner release | EB755858321E0A4F2BDD12AD3B5464019A1256094237C007B28725EFF8617B5F - **verified on disk** (21,997,876,448 B) |
| PLE | Q8 PLE file (pinned) | local IQ4_NL shard, 11,520,258,240 B, SHA-256 419B93856E79A6F2338160D98D3B6B75042C57786AF92C3010405B7B808DC4B4 - **verified on disk** |
| Drafter | MTP sidecar, spec 2 (MTP2) | PolyStrata mapped MTP8 (`--window 8 --mtp-window 8`) |
| KV / residency / prefill | q4_0 / 20480 / 4096 | nvfp4 / 256 MiB VRAM reserve / prompt-batch 1024, stage 512 MiB, ram-experts 1024 MiB, pool-uncached |
| PLE mode | Q8 file | `--ple-direct` with `STRATA_PLE_CACHE_ROWS=262144` |
| Server context | 224,000 | 192,000 |
| Task tier | 180K accepted | 180,000 tier; actual prompts 180,044-180,680 tokens |
| Engine | Strata 0.1.79, CUDA | same |
| Config | `gsq-rco-iq3_xxs-224k.json` SHA-256 84BB5063241851180D30BD1AEC3D0B2C7F2659C1040DD02231B0F71F33A7682F | `strata-qwen4-ds_q4km.json` SHA-256 D04E9E00FEC1B83BD6A69169E810DEA4E3A04E87B146810E28E52645C62E2DE6 |

Winner accuracy reference is the frozen qualification-era score (raw 19/20, assisted 20/20;
coding 15/15, frontend 4/5 raw -> 5/5 assisted) as recorded in
`docs/Q4FINAL_REPORT.md`, `docs/DISTILLED_FINAL.md` and `docs/FINAL5_REPORT.md`.

## 2. Scorecard

| Dimension | Winner | C2 | Edge |
|---|---|---|---|
| Matched-20 raw | 19/20 | 18/20 | Winner +1 |
| Matched-20 assisted | 20/20 | 19/20 | Winner +1 |
| Coding/SQL raw | 15/15 | 14/15 | Winner +1 (policy-block artifact; see 3.2) |
| Coding/SQL assisted | 15/15 | 15/15 | Tie |
| Frontend raw | 4/5 | 4/5 | Tie |
| Frontend assisted | 5/5 | 4/5 | Winner +1 (RF04 repair failed) |
| Generation median @ ~180K | 105.194 tok/s | 123.5 tok/s | **C2 +17.4%** |
| Prefill | ~2,739 tok/s (RET2 leg) | 2,323 cold / 3,147 warm | Mixed (see 4.2) |
| >=6.0 GiB gate | PASS (retained run min 7.605) | **FAIL (min 3.179)** | Winner |
| Server context | 224K | 192K | Winner (nominal) |
| Suite completion at 180K actual | Yes | Yes (first Q4-class in campaign) | Tie |
| Deployment | retained | not deployed | Winner |

## 3. Accuracy

### 3.1 Matched-20

- C2 raw: **18/20** (coding 14/15, frontend 4/5).
- C2 assisted (exactly one repair attempt per failure): **19/20** (coding 15/15, frontend 4/5).
- Reference bar: **19/20 raw, 20/20 assisted** (coding 15/15, frontend 4/5 -> 5/5).

For transparency: the same public repo also records a paired-mission re-run of the winner at
16/20 raw (17/20 validator-corrected; coding 14/15, frontend 2/5 -> 3/5) during the original Q4
challenger comparison (`docs/BENCHMARKS.md`). The frozen reference bar remains 19/20 / 20/20 -
frontend generation variance is material, which is why the frozen bar, not a single re-run, is
used for qualification. C2's 18/20 sits between the two winner measurements.

### 3.2 Coding/SQL - per task (15)

| Task | Category | Gen tok/s | Completion | Raw | Note |
|---|---|---|---|---|---|
| RQ01 | executable coding | 91.4 | 197 | PASS | harness rc=0 |
| RQ02 | executable coding | 106.4 | 113 | PASS | harness rc=0 |
| RQ03 | executable coding | 113.7 | 281 | PASS | harness rc=0 |
| RQ04 | executable multistep | 133.2 | 123 | PASS | harness rc=0 |
| RQ05 | executable multistep | 123.5 | 389 | PASS | policy v4 accepted |
| RQ06 | executable coding | 122.3 | 152 | PASS | policy v4 accepted |
| RQ07 | executable coding | 118.6 | 241 | PASS | policy v4 accepted |
| RQ08 | executable multistep | 125.9 | 2,478 | PASS | policy v4 accepted; gate dip 3.179 |
| RQ09 | executable multistep | 123.5 | 478 | PASS | harness rc=0 |
| RQ10 | executable coding | 122.8 | 503 | PASS | harness rc=0 |
| RQ11 | executable multistep | 126.1 | 840 | PASS | harness rc=0 |
| RQ12 | executable multistep | 119.8 | 480 | PASS | policy v4 accepted |
| RD01 | executable multistep | 140.6 | 294 | FAIL raw | `isolated=BLOCKED policy=` - blocked by isolation policy, never executed; one-attempt repair PASS (15/15 assisted) |
| RD02 | executable multistep | 130.7 | 196 | PASS | harness rc=0 |
| RD03 | executable multistep | 87.4 | 166 | PASS | harness rc=0 |

RD01's raw failure is a policy-classification artifact, not a functional failure: the response
was refused execution by the isolation policy (`isolated=BLOCKED`), so it is a lower bound on
raw coding accuracy. The single repair attempt - a new generation scored under the accepted
static policy v4 - passed. Recorded score remains 14/15 raw.

### 3.3 Frontend - per task (5), production build + Playwright

| Task | Gen tok/s | Completion | Build | Playwright | Failed checks |
|---|---|---|---|---|---|
| RF01 | 127.0 | 2,486 | rc=0 | **PASS** | - |
| RF02 | 119.9 | 2,682 | rc=0 | **PASS** | - |
| RF03 | 145.9 | 3,832 | rc=0 | **PASS** | - |
| RF04 | 131.9 | 1,962 | rc=0 | **FAIL** | `search_no_match_empty`, `price_filter` (table left empty; `_prices=[]`) |
| RF05 | 131.4 | 2,259 | rc=0 | **PASS** | - |

Result: **4/5 raw**. All five projects passed `npm install` (rc=0) and `npm run build` (rc=0)
with zero console errors; the failures are functional, not build, failures.

One-attempt frontend repair: the runner generated a repair response for RF04 (genwin 164.9,
72.2 s). It was validated through the same pipeline and fails the same two checks, so the
assisted frontend result is **4/5** (the winner's RF04 repair passed, 5/5).

Validator harness repair (disclosed): the in-session validation at 14:23:53Z never reached
Playwright - all five projects failed at `npm_install` in 0.0 s with `MODULE_NOT_FOUND` because
the local npm bootstrap (`npm-cli.js`) had been removed from the preparation host. The npm
10.9.2 package was restored from its cached tarball and the validator was re-run on the saved
responses (CPU-only; no model generation, same files). The corrected result is 4/5. The session
summary's `frontend_validation` field records the broken-harness 0/5; the corrected validation
JSON is published with this release.

### 3.4 Retrieval and fresh suite

- **C1 deep-context retrieval (180K):** strict **fail** by the runner's exact-equality check,
  but substantively correct. The model returned
  `{"early":"EARLY_CODE=EMBER-7Q4M-91XK","late":"LATE_CODE=COBALT-3N8P-62VF"}` - both codes
  verbatim and correct. The checker requires the bare code without the label prefix, so the
  recorded result is a **format-strict fail**, not a retrieval miss.
- **RET2 (fresh suite, 4 markers):** **PASS**, all four exact (`early`, `mid`, `late` included).
- **Fresh suite:** SQL2 **PASS** (single statement, inserts parsed, columns and ordered rows
  exact); FE2 **PASS**; RET2 **PASS**; COD2 **FAIL** (`no fenced code block` - response-format
  miss, not executed).
- **RQ08 repeat:** recorded **fail** with `isolated=BLOCKED policy=` - the same
  isolation-policy classification artifact as RD01. The original RQ08 response executed PASS
  under accepted policy v4. The repeat is recorded as-is and is not part of the 20.

## 4. Performance

### 4.1 Generation

Distribution over the matched 20 tasks (engine gen-window `predicted_per_second`):

| Statistic | All 20 | Coding/SQL 15 | Frontend 5 |
|---|---|---|---|
| Minimum | 87.4 | 87.4 | 119.9 |
| Median | **123.5** | **122.8** | 131.4 |
| Mean | 122.1 | 119.1 | 131.2 |
| Maximum | 145.9 | 140.6 | 145.9 |

Reference: the winner's healthy-era median is **105.194 tok/s** (5 distinct substantive
carriers @ ~180K; 77.112 cold first, then 104.7-110.2). C2 is **+17.4%** on the all-task median
and **+16.7%** on coding-only. Both medians are above the 90 tok/s target and at/above the top
of the 100-120 target band.

Carrier: genwin **87.3** tok/s over 1,024 completion tokens; the speed ramps with warm cache
and settles at 118-146 tok/s across the suite.

### 4.2 Prefill

- Cold carrier: **2,323.4 tok/s** (179,983-token prompt).
- Warm matched tasks: **3,047.4-3,175.1 tok/s**, median **3,147.3** (20 requests at
  180,044-180,680 tokens).
- Reference: winner ~**2,739 tok/s** (RET2 leg). C2's warm prefill is ~15% higher; its cold
  carrier is lower. The two are not a controlled A/B (prompt-batch 1024 vs 4096, different PLE
  modes), so this is reported as measured, not as a win.

### 4.3 MTP8

- Flags captured in argv: `--window 8 --mtp-window 8`; summary records `drafter=mtp8`.
- Draft acceptance: carrier 679/807 = **84.1%**; aggregate over all 21 measured requests
  **15,371/17,796 = 86.4%**.
- The deployed winner uses MTP2 (`--spec 2`), so its acceptance rate is not comparable to
  MTP8; this is a C2 capability measurement, not a same-drafter comparison.

## 5. Memory

### 5.1 Task-only engine RAM

Task-only RAM = the benchmark engine process's own counters from `proc_telemetry.csv`
(500 ms), not system-wide usage. The desktop's other applications held roughly 8-9 GiB
throughout; per the owner, nothing could be closed for these runs.

| Counter | C2 (this run) | Winner reference |
|---|---|---|
| Engine Private peak | **15.65 GiB** | 16.86 GiB (idle audit, 2026-12-15) |
| Engine WorkingSet peak | **20.19 GiB** (RF02, 2,682-token decode) | 2.21 GiB idle audit; mapped pages sit in standby |
| Engine WorkingSet at request plateau | 15.5-16.5 GiB | - |
| LOAD min available | **21.087 GiB** | - |
| Lowest available during tasks | **3.179 GiB** (RQ08) | 7.605 GiB retained-run minimum |

C2's **private commit is actually lower** than the winner's (15.65 vs 16.86 GiB); the gate
failure is a **working-set residency** effect - mapped model/PLE pages become process-resident
during long decodes and leave the available pool faster than Windows trims them. The winner's
mapped pages sit mostly in standby (which counts as available) at idle, which is why its
available-memory floor stays high.

### 5.2 Gate ladder (min available per phase, GiB)

| Phase | Completion tokens | Engine WS peak | Min available |
|---|---|---|---|
| LOAD | - | 1.67 | 21.087 |
| CARRIER | 1,024 | 16.485 | 6.573 |
| RQ01 | 197 | 15.981 | 6.945 |
| RQ02 | 113 | 15.717 | 7.150 |
| RQ03 | 281 | 16.104 | 6.853 |
| RQ04 | 123 | 15.734 | 7.249 |
| RQ05 | 389 | 16.544 | 6.564 |
| RQ06 | 152 | 15.839 | 7.141 |
| RQ07 | 241 | 15.953 | 6.963 |
| **RQ08** | **2,478** | **20.066** | **3.179** |
| RQ09 | 478 | 16.640 | 5.648 |
| RQ10 | 503 | 17.028 | 6.903 |
| RQ11 | 840 | 17.379 | 6.542 |
| RQ12 | 480 | 17.025 | 6.899 |
| RD01 | 294 | 16.335 | 7.720 |
| RD02 | 196 | 15.952 | 7.772 |
| RD03 | 166 | 16.021 | 7.883 |
| RF01 | 2,486 | 19.713 | 4.187 |
| RF02 | 2,682 | 20.186 | 3.753 |
| RF03 | 3,832 | 19.948 | 3.938 |
| RF04 | 1,962 | 19.468 | 4.597 |
| RF05 | 2,259 | 19.587 | 4.436 |
| C1 | - | 16.221 | 4.857 |
| RQ08 repeat | - | 19.891 | 4.117 |
| COD2 | - | 15.458 | 6.835 |
| SQL2 | - | 8.506 | 9.908 |
| FE2 | - | 14.131 | 9.615 |
| RET2 | - | 15.499 | 8.331 |
| RF04 repair | - | 17.271 | 6.380 |

The pattern is direct: short decodes (113-503 tokens) hold 6.5-7.9 GiB; long decodes
(1,962-3,832 tokens) push the engine WorkingSet to 19.5-20.2 GiB and the floor to 3.2-4.6 GiB.

### 5.3 The RQ08 event

RQ08 generated 2,478 tokens in 77.31 s at 125.9 tok/s. The engine WorkingSet rose to
20.066 GiB and available memory fell to **3.179 GiB**. Decomposition at that sample:
3.179 available + 20.066 engine WS + 8.495 other applications = 31.74 GiB. Windows recovered
after the request ended (RQ10 back to 6.903 GiB), and the session continued to completion. This
is the same decode-residency law measured in the gated attempt: monitored long decodes added
roughly +3.9 to +4.7 GiB over the 15.5-16.5 GiB request plateau, i.e. about 1.1-2.0 GiB per
1,000 completion tokens at these speeds.

### 5.4 Gate verdict

**FAILED.** The mission gate is >=6.0 GiB available throughout; the run's global minimum is
**3.179 GiB** (RQ08). The runner's `floor_pass=true` in the raw summary refers to the 3.0 GiB
crash guard used for this ungated measurement, not to the mission gate. `gate_pass` (>=7.0) and
`target8_pass` (>=8.0) are both false. No threshold was reduced and no policy change is
proposed.

## 6. Why the gate failed (mechanism)

1. `--ple direct` fixed the prefill ramp that killed every earlier mapped candidate: LOAD rose
   from ~16.4 GiB to 21.6-22.0 GiB and the carrier floor moved to 6.57 GiB. The PLE table no
   longer faults into the working set linearly with prefill.
2. It did not fix decode-time residency: every request plateaus at an engine WorkingSet of
   ~15.5-16.5 GiB, then grows monotonically with the number of generated tokens. At 1.1-2.0
   GiB per 1,000 completion tokens, a 2-4K-token answer reaches 19.5-20.2 GiB and consumes the
   remaining headroom.
3. Windows only trims that residency after the request ends (or below the gate), so the floor
   is set by the longest single answer in the phase, not by the average. The two failure
   clusters in this run are exactly the long-decode phases: RQ08 (2,478 tokens) and the five
   frontend files (1,962-3,832 tokens each).
4. On this host with the desktop's ~8-9 GiB of other applications (owner: nothing closable),
   the arithmetic cannot close: 15.5 GiB plateau + 4+ GiB decode growth + 8-9 GiB desktop +
   6 GiB gate > 32 GiB. That is why the gated attempt aborted at RQ08 in all three tiers and
   why this ungated run recorded 3.179 GiB at the same task.

## 7. Exact configuration and method

Engine argv (captured in `summary.json`):

```
--model C:\StrataData\distilled\Qwen4-35B-A3B-DeepSeek-V4.1-Flash-Coding-Distilled-GGUF-Q4_K_M.gguf
--ple-gguf C:\StrataData\q4_challenger\modelpath\Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf
--max-context 192000 --expert-profile ...\expert-profile.txt
--vram-reserve-mib 256 --kv nvfp4 --threads 4 --vram-pool --ram-experts-mib 1024
--pool-uncached --prompt-batch 1024 --stage-mib 512 --window 8 --mtp-window 8 --ple-direct
```

Environment: `STRATA_PLE_CACHE_ROWS=262144`. Runner: `run_mtp8_session.py`, Poly mode,
`--fresh --frontend-repair`, task max-tokens 8192 / frontend 9216 (original decode semantics),
RAM floor 3.0 (crash guard only; mission gate not enforced for this ungated measurement).

Run order: load -> carrier (179,983 tokens) -> RQ01-RQ12 -> RD01-RD03 -> RD01 repair ->
RF01-RF05 -> C1 -> RQ08 repeat -> fresh COD2/SQL2/FE2/RET2 -> frontend validation -> RF04
repair. The deployed winner was stopped before the run and restored afterwards
(`WINNER_RESTORED ok=True model_id=qwen4-35b-a3b-gsq-rco-iq3_xxs pid=5228`); health was
verified on 8080.

## 8. Disclosures and anomalies

- **Ungated measurement.** The mission's >=6.0 GiB gate is reported as **FAILED** (3.179 GiB).
  The run used a 3.0 GiB crash guard so accuracy and speed could be measured; this is not a
  threshold reduction and not a qualification pass.
- **Frontend harness repair.** The in-session validation hit a missing local npm bootstrap
  (`MODULE_NOT_FOUND`, 0.0 s) and never reached Playwright. npm 10.9.2 was restored and the
  validator re-run CPU-only on the saved responses: 4/5. The RF04 repair response was
  validated the same way and failed the same two checks.
- **RD01 / RQ08 repeat.** Both raw responses were blocked by the isolation-policy classifier
  (`isolated=BLOCKED policy=`) before execution. RD01's repair passed 15/15 assisted; RQ08's
  original response passed under policy v4. Recorded scores are reported as-is.
- **C1 retrieval.** Both codes were returned correctly with label prefixes; the runner's
  exact-equality check requires the bare codes, so it is recorded as a format-strict fail.
  RET2 passed all four exact markers.
- **COD2.** Failed the fenced-code-block format check; not executed.
- **Hash provenance (verified).** After the benchmark closed, C2's weight file was re-hashed on
  disk: SHA-256 **EB755858321E0A4F2BDD12AD3B5464019A1256094237C007B28725EFF8617B5F**, length
  21,997,876,448 B - exact match to the recorded LFS oid. The PLE shard was also hashed:
  SHA-256 **419B93856E79A6F2338160D98D3B6B75042C57786AF92C3010405B7B808DC4B4**, length
  11,520,258,240 B - matching the recorded upstream pin prefix. B1 and C1 IQ4_XS hashes were
  verified earlier (0B038013...816F and 5FF90B9B...168D).
- **No deployment change.** The winner remains the deployed model; no production switch was
  performed or proposed.

## 9. Decision

**C2 does not qualify.** It is the fastest mapped candidate measured on this host and the first
Q4-class candidate to complete the matched-20 at 180K actual context, but it is one task below
the frozen accuracy bar (18/20 raw / 19/20 assisted vs 19/20 / 20/20) and it breaches the
>=6.0 GiB available-RAM gate (3.179 GiB at RQ08). The deployed sealed winner is retained.

The only accuracy gap that survives repair is RF04's frontend repair (winner 5/5, C2 4/5);
coding is tied 15/15 assisted. Any future qualification attempt should target decode-time
residency, not prefill: without a way to bound working-set growth during long answers, the
gate cannot be met with the desktop's normal application load.

## 10. Evidence

Host evidence (not published as weights or binaries):

- Session: `C:\StrataData\benchmarks\QWEN4_IQ4XS_FOUR_ARM_20261210T012639Z\r6_selection_20261210\runs\MTP8_poly_C2_FULL_UNGATED_20261216T135417Z\`
  (`summary.json`, `scores.csv`, `telemetry.csv`, `proc_telemetry.csv`, `responses/`,
  `repair_RD01/`, `repair_RF04/`, `repeat_rq08/`).
- Run log: `...\r6_selection_20261210\evidence\FINAL5_C2_FULL_UNGATED.out.txt`.
- Corrected frontend validation:
  `...\runs\frontend_validation\MTP8_poly_C2_FULL_UNGATED_20261216T135417Z_RERUN_20261216T143233Z\validation_summary.json`.
- RF04 repair validation:
  `...\runs\frontend_validation\MTP8_C2_RF04FIX_RERUN_20261216T143518Z\validation_summary.json`.
- Probe ladder and gate arithmetic: `...\r6_selection_20261210\evidence\FINAL5_PROBE_LADDER.md`.

Published with this release (exact content copies; JSON content identical, line endings normalized by git):

- `results/final5_summaries/summary_ds_q4km_full_ungated.json` - curated comparison summary
  (includes per-task rows, gate ladder and evidence SHA-256 values).
- `results/final5_summaries/session_summary_raw_ds_q4km_full_ungated.json` - byte copy of the
  session `summary.json` (raw; frontend_validation field reflects the broken-npm harness).
- `results/final5_summaries/scores_ds_q4km_full_ungated.csv` - byte copy of `scores.csv`.
- `results/final5_summaries/frontend_validation_ds_q4km_ungated.json` - byte copy of the
  corrected 4/5 validation summary.
- `results/final5_summaries/frontend_rf04_repair_ds_q4km_ungated.json` - byte copy of the
  repair validation summary (RF04 fails the same two checks).
