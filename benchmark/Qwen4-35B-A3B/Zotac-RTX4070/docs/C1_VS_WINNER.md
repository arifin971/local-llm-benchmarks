# C1 vs the deployed winner - complete measured comparison

**Date:** 2026-12-16
**Candidate:** C1 = Qwen4-35B-A3B-DeepSeek-V4.1-Flash-Coding-Distilled-GGUF-IQ4_XS
(PolyStrata mapped MTP8)
**Reference:** the deployed sealed winner = Qwen4-35B-A3B GSQ-RCO IQ3_XXS (Strata MTP2,
127.0.0.1:8080)
**Deployment:** none. The winner was stopped for the run, then restored and health-verified
after it.

C1 is the closest candidate measured so far: it **ties the winner's frozen raw accuracy**
(19/20) and is faster, but it still misses the >=6.0 GiB available-RAM gate. Unlike C2, the
gate failure is confined to the frontend block - every coding/SQL phase held 7.56-9.85 GiB -
which makes C1 the most promising basis for a future qualification attempt.

## Bottom line

| Question | Result |
|---|---|
| Raw matched-20 accuracy | **19/20** (reference **19/20**) - **tie** |
| Assisted accuracy (one-attempt repair) | **19/20** (reference **20/20**) - one task behind |
| Coding/SQL raw and assisted | **15/15 / 15/15** (reference 15/15) - **tie**; no coding repair was needed |
| Frontend raw | **4/5** (reference 4/5) - **tie**; RF04 fails only `price_filter` |
| Frontend assisted | **4/5** (reference 5/5) - the RF04 repair did not fix `price_filter` |
| Generation speed | **median 116.5 tok/s** over 20 tasks; **114.5** coding-only (reference **105.194**) - **+10.7%** |
| Prefill | **2,581.5 tok/s** cold carrier; **3,345.6 tok/s** warm task median (reference ~2,739 RET2 leg) |
| Task-only engine RAM | Private peak **15.72 GiB**; WorkingSet peak **18.22 GiB**; LOAD min available 22.345 GiB |
| >=6.0 GiB available-RAM gate | **FAILED - lowest 4.763 GiB** (RF04 repair); frontend block 5.049-6.716; **coding block 7.56-9.85 (pass)** |
| Qualifies for deployment | **No** - the gate is not met throughout, despite the raw accuracy tie |

The result is materially stronger than C2's: C1 matches the winner's coding accuracy at 15/15
raw (C2 needed a repair to reach 15/15), matches the winner's raw matched-20 score, and its
coding/SQL memory floors are comfortably above the gate. The remaining blockers are (a) the
frontend decode block, which pushes the floor to 5.05 GiB, and (b) the RF04 repair, which the
winner passed and C1 did not. No deployment change was made.

## 1. Systems compared

| | Winner (deployed, frozen reference) | C1 (this measurement) |
|---|---|---|
| Weights | GSQ-RCO IQ3_XXS native expert pack (Q3-class) | DeepSeek-V4.1-Flash-Coding-Distilled IQ4_XS, single-file GGUF, 19,661,896,672 B |
| Weight SHA-256 | pinned in winner release | 5FF90B9BF86958E97E6E74B96D9568806256DC634B820E724D93733AF202168D - **verified** |
| PLE | Q8 PLE file (pinned) | local IQ4_NL shard, 11,520,258,240 B, SHA-256 419B93856E79A6F2338160D98D3B6B75042C57786AF92C3010405B7B808DC4B4 - **verified** |
| Drafter | MTP sidecar, spec 2 (MTP2) | PolyStrata mapped MTP8 (`--window 8 --mtp-window 8`) |
| KV / residency / prefill | q4_0 / 20480 / 4096 | nvfp4 / 256 MiB VRAM reserve / prompt-batch 1024, stage 512 MiB, ram-experts 1024 MiB, pool-uncached |
| PLE mode | Q8 file | `--ple-direct` with `STRATA_PLE_CACHE_ROWS=262144` |
| Server context | 224,000 | 192,000 |
| Task tier | 180K accepted | 180,000 tier; actual prompts 180,044-180,680 tokens |
| Engine | Strata 0.1.79, CUDA | same |
| Config | `gsq-rco-iq3_xxs-224k.json` | `strata-qwen4-ds_iq4xs.json` (pre-run SHA-256 8747C9C49C231F7CA40CB8C5918298DA8862ED9CA1F28513BB8F898123AAAE13; the runner re-serializes the file on start/restore - post-run 9701923D26E314C900885418CC5A68E9A0111C3FD129BF46F1F66DFE8824E192, same semantic content; the exact run argv is in the session summary) |

Winner accuracy reference is the frozen qualification-era score (raw 19/20, assisted 20/20;
coding 15/15, frontend 4/5 raw -> 5/5 assisted) as recorded in `docs/Q4FINAL_REPORT.md`,
`docs/DISTILLED_FINAL.md` and `docs/FINAL5_REPORT.md`. For transparency, the same public repo
records a paired-mission re-run of the winner at 16/20 raw (17/20 validator-corrected;
`docs/BENCHMARKS.md`); the frozen bar remains 19/20 / 20/20.

## 2. Scorecard

### vs the deployed winner

| Dimension | Winner | C1 | Edge |
|---|---|---|---|
| Matched-20 raw | 19/20 | 19/20 | **Tie** |
| Matched-20 assisted | 20/20 | 19/20 | Winner +1 (RF04 repair) |
| Coding/SQL raw | 15/15 | 15/15 | **Tie** |
| Coding/SQL assisted | 15/15 | 15/15 | **Tie** |
| Frontend raw | 4/5 | 4/5 | **Tie** |
| Frontend assisted | 5/5 | 4/5 | Winner +1 (RF04 repair failed) |
| Generation median @ ~180K | 105.194 tok/s | 116.5 tok/s | **C1 +10.7%** |
| Prefill | ~2,739 tok/s (RET2 leg) | 2,581 cold / 3,346 warm | Mixed (see 4.2) |
| >=6.0 GiB gate | PASS (retained run min 7.605) | **FAIL (min 4.763)** | Winner |
| Server context | 224K | 192K | Winner (nominal) |
| Suite completion at 180K actual | Yes | Yes | Tie |
| Deployment | retained | not deployed | Winner |

### vs C2 (the other completed candidate)

| Dimension | C1 | C2 | Edge |
|---|---|---|---|
| Matched-20 raw | **19/20** | 18/20 | C1 |
| Matched-20 assisted | 19/20 | 19/20 | Tie |
| Coding/SQL raw | **15/15** | 14/15 | C1 |
| Coding/SQL assisted | 15/15 | 15/15 | Tie |
| Frontend raw | 4/5 | 4/5 | Tie |
| Generation median | 116.5 tok/s | **123.5 tok/s** | C2 (+6.0%) |
| Task-only WorkingSet peak | **18.22 GiB** | 20.19 GiB | C1 |
| Gate minimum | **4.763 GiB** | 3.179 GiB | C1 |
| Coding-block floor | **7.56 GiB** | 6.56 GiB | C1 |
| MTP8 draft acceptance | 85.3% | 86.4% | C2 (marginal) |

C1 is the accuracy and memory leader; C2 is the speed leader.

## 3. Accuracy

### 3.1 Matched-20

- C1 raw: **19/20** (coding 15/15, frontend 4/5) - **ties the winner's frozen raw score**.
- C1 assisted: **19/20** (coding 15/15, frontend 4/5). No coding repair was triggered; the
  only repair attempt was RF04, which failed.
- Reference bar: 19/20 raw, 20/20 assisted.

The entire assisted gap is one frontend repair: the winner's RF04 repair passed, C1's did not.
Coding is identical at 15/15 raw and assisted.

### 3.2 Coding/SQL - per task (15)

| Task | Category | Gen tok/s | Completion | Raw | Note |
|---|---|---|---|---|---|
| RQ01 | executable coding | 77.2 | 124 | PASS | harness rc=0 |
| RQ02 | executable coding | 93.0 | 130 | PASS | harness rc=0 |
| RQ03 | executable coding | 114.5 | 187 | PASS | harness rc=0 |
| RQ04 | executable multistep | 122.9 | 109 | PASS | harness rc=0 |
| RQ05 | executable multistep | 121.8 | 329 | PASS | policy v4 accepted |
| RQ06 | executable coding | 131.6 | 378 | PASS | policy v4 accepted |
| RQ07 | executable coding | 105.6 | 905 | PASS | policy v4 accepted |
| RQ08 | executable multistep | 110.0 | 921 | PASS | policy v4 accepted |
| RQ09 | executable multistep | 106.0 | 749 | PASS | harness rc=0 |
| RQ10 | executable coding | 139.1 | 388 | PASS | harness rc=0 |
| RQ11 | executable multistep | 114.3 | 937 | PASS | harness rc=0 |
| RQ12 | executable multistep | 118.6 | 564 | PASS | policy v4 accepted |
| RD01 | executable multistep | 122.1 | 173 | PASS | policy v4 accepted |
| RD02 | executable multistep | 106.0 | 219 | PASS | harness rc=0 |
| RD03 | executable multistep | 119.7 | 149 | PASS | harness rc=0 |

All fifteen executed and passed; no isolation-policy block occurred in this run (unlike C2's
RD01). Completion lengths are short (109-937 tokens), which is why the coding memory floors
stay high.

### 3.3 Frontend - per task (5), production build + Playwright

| Task | Gen tok/s | Completion | Build | Playwright | Failed checks |
|---|---|---|---|---|---|
| RF01 | 121.3 | 2,889 | rc=0 | **PASS** | - |
| RF02 | 104.0 | 2,063 | rc=0 | **PASS** | - |
| RF03 | 111.7 | 2,739 | rc=0 | **PASS** | - |
| RF04 | 130.5 | 3,169 | rc=0 | **FAIL** | `price_filter` (table left empty; `_prices=[]`) |
| RF05 | 127.5 | 2,008 | rc=0 | **PASS** | - |

Result: **4/5 raw**. All five projects passed `npm install` (rc=0) and `npm run build` (rc=0)
with zero console errors. RF04's raw generation passes `search_no_match_empty` (unlike C2's)
but fails the price filter, leaving the table empty.

One-attempt frontend repair: the runner generated a repair response for RF04 (genwin 111.1,
92.2 s). It was validated through the same pipeline and fails the same `price_filter` check, so
the assisted frontend result is **4/5**.

### 3.4 Retrieval and fresh suite

- **C1 deep-context retrieval (180K):** **fail** - the response hit the 256-token budget while
  still producing `reasoning_content` (`finish_reason: "length"`, `predicted_n: 256`,
  `visible` empty). The model spent the entire budget reasoning and never emitted the JSON
  answer. This is a genuine budget/behavior failure, not an extraction artifact.
- **RQ08 repeat:** **PASS** (same construction as the original, genwin 113.3). Unlike C2, no
  isolation-policy block occurred.
- **Fresh suite:** SQL2 **PASS** (single statement, inserts parsed, columns and ordered rows
  exact); RET2 **PASS** (all four markers exact); FE2 **PASS**; COD2 **FAIL** - a real
  functional bug: `parse_cents("$1,234.56")` raised `ValueError: invalid literal for int() with
  base 10: '$1234'` (comma stripped, dollar sign not).

## 4. Performance

### 4.1 Generation

Distribution over the matched 20 tasks (engine gen-window `predicted_per_second`):

| Statistic | All 20 | Coding/SQL 15 | Frontend 5 |
|---|---|---|---|
| Minimum | 77.2 | 77.2 | 104.0 |
| Median | **116.5** | **114.5** | 121.3 |
| Mean | 114.9 | 113.5 | 119.0 |
| Maximum | 139.1 | 139.1 | 130.5 |

Reference: the winner's healthy-era median is **105.194 tok/s**. C1 is **+10.7%** on the
all-task median and **+8.9%** on coding-only, comfortably above the 90 tok/s floor and inside
the 100-120 band.

Carrier: genwin 86.5 tok/s over 1,024 completion tokens; the suite then settles at 104-139
tok/s.

### 4.2 Prefill

- Cold carrier: **2,581.5 tok/s** (179,983-token prompt).
- Warm matched tasks: **3,257.6-3,385.1 tok/s**, median **3,345.6**.
- Reference: winner ~**2,739 tok/s** (RET2 leg). As with C2, this is not a controlled A/B
  (different prompt-batch/PLE modes); C1's warm prefill is higher, its cold carrier lower.

### 4.3 MTP8

- Flags: `--window 8 --mtp-window 8`; summary records `drafter=mtp8`.
- Draft acceptance: carrier 662/825 = **80.2%**; aggregate **14,257/16,714 = 85.3%**.
- The winner uses MTP2, so acceptance is not comparable; this is a C1 capability measurement.

## 5. Memory

### 5.1 Task-only engine RAM

Task-only RAM = the benchmark engine process's own counters from `proc_telemetry.csv`
(500 ms), not system-wide. The desktop's other applications held ~8-9 GiB throughout; per the
owner, nothing could be closed.

| Counter | C1 (this run) | Winner reference |
|---|---|---|
| Engine Private peak | **15.72 GiB** | 16.86 GiB (idle audit, 2026-12-15) |
| Engine WorkingSet peak | **18.22 GiB** (RF04 repair; frontend RF01-RF03 18.01-18.06) | 2.21 GiB idle audit; mapped pages sit in standby |
| Engine WorkingSet at coding plateau | 13.6-15.7 GiB | - |
| LOAD min available | **22.345 GiB** | - |
| Lowest available during tasks | **4.763 GiB** (RF04 repair) | 7.605 GiB retained-run minimum |

C1's private commit is **lower than the winner's** (15.72 vs 16.86 GiB), and its WorkingSet
peak is **2 GiB lower than C2's** (18.22 vs 20.19). The gate failure is still a working-set
residency effect, but it is much narrower than C2's.

### 5.2 Gate ladder (min available per phase, GiB)

| Phase | Completion tokens | Engine WS peak | Min available |
|---|---|---|---|
| LOAD | - | 1.20 | 22.345 |
| CARRIER | 1,024 | 13.858 | 9.667 |
| RQ01 | 124 | 13.736 | 9.812 |
| RQ02 | 130 | 13.621 | 9.850 |
| RQ03 | 187 | 13.704 | 9.738 |
| RQ04 | 109 | 13.645 | 9.720 |
| RQ05 | 329 | 13.933 | 9.387 |
| RQ06 | 378 | 14.125 | 9.027 |
| RQ07 | 905 | 15.445 | 7.870 |
| RQ08 | 921 | 15.379 | 7.780 |
| RQ09 | 749 | 15.528 | 7.927 |
| RQ10 | 388 | 14.078 | 8.224 |
| RQ11 | 937 | 15.654 | 7.561 |
| RQ12 | 564 | 14.316 | 8.758 |
| RD01 | 173 | 13.699 | 9.566 |
| RD02 | 219 | 14.015 | 9.174 |
| RD03 | 149 | 14.015 | 9.476 |
| **RF01** | **2,889** | **18.010** | **5.049** |
| RF02 | 2,063 | 17.556 | 5.831 |
| RF03 | 2,739 | 18.061 | 5.321 |
| RF04 | 3,169 | 18.061 | 5.668 |
| RF05 | 2,008 | 17.145 | 6.716 |
| C1 | - | 13.937 | 9.439 |
| RQ08 repeat | - | 17.076 | 6.334 |
| COD2 | - | 13.953 | 9.422 |
| SQL2 | - | 11.876 | 15.099 |
| FE2 | - | 12.245 | 11.082 |
| RET2 | - | 13.901 | 9.525 |
| **RF04 repair** | - | **18.216** | **4.763** |

The coding block is entirely above the gate: worst 7.561 GiB (RQ11), best 9.850 (RQ02). The
frontend block is where the floor breaks: 5.049-6.716, with the repair at 4.763. The pattern
tracks completion length: 2.0-3.2K-token frontend files climb the WorkingSet to ~18 GiB;
109-937-token coding answers stay at ~13.6-15.7 GiB.

### 5.3 Gate verdict

**FAILED.** The mission gate is >=6.0 GiB available throughout; C1's global minimum is
**4.763 GiB** (RF04 repair), with the frontend block at 5.049-6.716. The coding/SQL block
passes at 7.56-9.85. The runner's `floor_pass=true` refers to the 3.0 GiB crash guard, not the
mission gate; `gate_pass` (>=7.0) and `target8_pass` (>=8.0) are false. No threshold was
reduced.

## 6. Why the gate failed - and why C1 is closer than C2

1. `--ple direct` removed the prefill PLE ramp: LOAD 22.345 GiB, carrier floor 9.667 GiB, and
   the coding block stays above 7.5 GiB.
2. Decode-time residency still grows with completion length. C1's coding answers are short
   (109-937 tokens), so the coding block never leaves the safe zone. The frontend answers are
   2.0-3.2K tokens, which pushes the WorkingSet to ~18 GiB and the floor to ~5 GiB - the same
   law measured on C2, but starting from a ~2 GiB lower plateau.
3. C1's frontend deficit is only ~1.0 GiB (5.049 vs 6.0), versus C2's ~2.8 GiB (3.179 vs 6.0).
   A leaner stack (smaller PLE cache, stage/ram-experts reduction) has a realistic chance of
   lifting the frontend floor over 6.0; that is the recommended next qualification attempt.
   It is not claimed here - no such run exists yet.
4. The desktop's ~8-9 GiB of other applications is unchanged and, per the owner, not closable.

## 7. Exact configuration and method

Engine argv (captured in `summary.json`):

```
--model C:\StrataData\distilled\Qwen4-35B-A3B-DeepSeek-V4.1-Flash-Coding-Distilled-GGUF-IQ4_XS.gguf
--ple-gguf C:\StrataData\q4_challenger\modelpath\Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf
--max-context 192000 --expert-profile ...\expert-profile.txt
--vram-reserve-mib 256 --kv nvfp4 --threads 4 --vram-pool --ram-experts-mib 1024
--pool-uncached --prompt-batch 1024 --stage-mib 512 --window 8 --mtp-window 8 --ple-direct
```

Environment: `STRATA_PLE_CACHE_ROWS=262144`. Runner: `run_mtp8_session.py`, Poly mode,
`--fresh --frontend-repair`, task max-tokens 8192 / frontend 9216, RAM floor 3.0 (crash guard
only). Run order: load -> carrier (179,983 tokens) -> RQ01-RQ12 -> RD01-RD03 -> frontend
RF01-RF05 -> C1 -> RQ08 repeat -> fresh COD2/SQL2/FE2/RET2 -> frontend validation -> RF04
repair. The winner was stopped before the run and restored afterwards
(`WINNER_RESTORED ok=True model_id=qwen4-35b-a3b-gsq-rco-iq3_xxs`).

## 8. Disclosures and anomalies

- **Ungated measurement.** The mission's >=6.0 GiB gate is reported as **FAILED** (4.763 GiB).
  The 3.0 GiB crash guard was used so accuracy and speed could be measured; this is not a
  threshold reduction and not a qualification pass.
- **C1 retrieval.** Hit the 256-token budget while still in `reasoning_content`; no visible
  answer was emitted. Recorded as a fail. Unlike C2, this is not a label-format issue.
- **Frontend repair.** RF04's one-attempt repair failed the same `price_filter` check; the
  in-session validator (npm functional in this run) recorded 4/5 raw and 4/5 assisted.
- **COD2.** Failed on a real input-parsing bug (`$1,234.56`), not a format check.
- **Config hash.** The runner re-serializes the config file on start/restore; the pre-run
  SHA-256 is cited above, and the exact run argv is the authoritative record.
- **Hash provenance.** C1's weight SHA-256 was verified earlier
  (5FF90B9BF86958E97E6E74B96D9568806256DC634B820E724D93733AF202168D, 19,661,896,672 B);
  the PLE shard was hashed during the C2 closeout
  (419B93856E79A6F2338160D98D3B6B75042C57786AF92C3010405B7B808DC4B4, 11,520,258,240 B).
- **No deployment change.** The sealed winner remains deployed; no production switch was
  performed or proposed.

## 9. Decision

**C1 does not qualify under the strict gate**, but it is the strongest candidate measured:
raw accuracy ties the deployed winner (19/20), coding is 15/15 raw and assisted, speed is
+10.7%, and the coding memory block passes the gate. The disqualifier is the frontend decode
block (5.049 GiB minimum) and the RF04 repair (4/5 assisted vs the winner's 5/5). The deployed
sealed winner is retained.

Recommended next step (not executed here): a lean-stack gated C1 retry targeting the frontend
floor - the deficit is ~1 GiB, and the coding block already has 1.5-3.8 GiB of headroom. No
deployment decision should be made from the ungated numbers.

## 10. Evidence

Host evidence:

- Session: `C:\StrataData\benchmarks\QWEN4_IQ4XS_FOUR_ARM_20261210T012639Z\r6_selection_20261210\runs\MTP8_poly_C1_FULL_UNGATED_20261216T143702Z\`
  (`summary.json`, `scores.csv`, `telemetry.csv`, `proc_telemetry.csv`, `responses/`,
  `repair_RF04/`, `repeat_rq08/`).
- Run log: `...\r6_selection_20261210\evidence\FINAL5_C1_FULL_UNGATED.out.txt`.
- Frontend validation (4/5):
  `...\runs\frontend_validation\MTP8_poly_C1_FULL_UNGATED_20261216T143702Z_20261216T150421Z\validation_summary.json`.
- RF04 repair validation:
  `...\runs\frontend_validation\MTP8_poly_C1_FULL_UNGATED_20261216T143702ZFIX_20261216T150708Z\validation_summary.json`.

Published with this release (exact content copies; JSON content identical, line endings
normalized to LF for stable hashes):

- `results/final5_summaries/summary_ds_iq4xs_full_ungated.json` - curated comparison summary.
- `results/final5_summaries/session_summary_raw_ds_iq4xs_full_ungated.json` - exact copy of the
  session `summary.json`.
- `results/final5_summaries/scores_ds_iq4xs_full_ungated.csv` - exact copy of `scores.csv`.
- `results/final5_summaries/frontend_validation_ds_iq4xs_ungated.json` - exact copy of the 4/5
  validation summary.
- `results/final5_summaries/frontend_rf04_repair_ds_iq4xs_ungated.json` - exact copy of the
  repair validation summary (RF04 fails `price_filter`).
