# FINAL5 - five-candidate accuracy-first comparison (v1.8.0)

Date: 2026-12-17. Campaign: 2026-12-15 to 2026-12-17. Host: DESKTOP-9LQHMSJ, RTX 4070 12 GB,
32 GB RAM. Status: complete for all five candidates. **No deployment; the sealed winner is retained.**

## 1. Bottom line

* **Corrected (diagnostic) matched-20 leader: C1, B2 at 20/20.** Strict scores (as recorded) are reported separately below.
* **Strict matched-20 leader: Winner, C1, B2 at 19/20.**
* **Candidates clearing the >=6.0 GiB deployment gate: Winner, B1.**
* **Best deployable challenger: B1** - 19/20 corrected, 18/20 strict, 6.703 GiB floor, 118.5 tok/s, 180K context, hard 2/2, fresh 4/4, retrieval pass.
* The accuracy leader and the deployable leader are not the same candidate. The ranking keeps accuracy
  first and reports the RAM gate separately; it does not promote a candidate that fails RAM.
* MTP8 output parity is confirmed: true no-speculation and spec-on outputs are 99.85% identical and
  both pass the hard multi-file task; speculation is 1.9x faster end-to-end (14.9 s vs 28.2 s).

## 2. What this release adds

v1.6.0 (C2) and v1.7.0 (C1) are preserved unchanged. v1.8.0 adds the completed B1, B2 and A
measurements, the hard H1/H2 add-on for all five candidates, the true no-speculation parity control,
the higher-precision PLE probe, the corrected RF04 validator re-scores, and this single comparison.
No tagged document was edited; corrections are in `FINAL5_HARNESS_ADDENDUM.md`.

## 3. Method

All candidates ran the same matched suite on the same host with one GPU executor at a time and the
winner restored between runs:

* 15 coding/SQL tasks (RQ01-RQ12, RD01-RD03) + 5 frontend tasks (RF01-RF05).
* Prompt = task spec + the 180K-token ledger + the spec repeated as the authoritative task.
* `temperature 0`, `reasoning_effort high`, `max_tokens` 8192 (coding) / 9216 (frontend).
* Engine: `--window 8 --mtp-window 8`, `--kv nvfp4`, `--threads 4`, `--vram-reserve 256`,
  `--ram-experts-mib 1024`, `--stage-mib 512`, `--prompt-batch 1024`, `--ple direct`,
  `STRATA_PLE_CACHE_ROWS=262144`, context 192000, tier 180000.
* Strict = exactly what the harness recorded. Diagnostic = re-scored only where the original check
  is demonstrably invalid (RF04's hard-coded $10 price filter; retrieval's label prefix). Genuine
  failures stay failures in both columns.
* RAM: 4.0 GiB discovery guard for the campaign; the three completed full runs used 3.0 GiB. A/B2's
  frontend block was measured at a disclosed 2.5 GiB diagnostic guard after the engine's own
  3072 MiB host-RAM floor was identified (section 10). Qualification always uses the full-suite
  floor and the 6.0 GiB gate, never the diagnostic guard.

## 4. Accuracy

| Candidate | Quant | Coding strict | Frontend strict / diag | Matched strict raw/assisted | Matched diag raw/assisted | Retrieval | Fresh v2 | H1/H2 |
|---|---|---|---|---|---|---|---|---|
| Winner | GSQ RCO IQ3_XXS | 15/15 | 4/5 / 4/5 | 19/20 / 20/20 | 19/20 / 20/20 | not measured (sealed) | not measured (sealed) | not measured (sealed) |
| C1 | DeepSeek IQ4_XS | 15/15 | 4/5 / 5/5 | 19/20 / 19/20 | 20/20 / 20/20 | fail | 3/4 | 1/2 |
| B2 | Fable Q4_K_M | 15/15 | 4/5 / 5/5 | 19/20 / 19/20 | 20/20 / 20/20 | not measured (frontend-only) | not measured | 1/2 |
| B1 | Fable IQ4_XS | 14/15 | 4/5 / 5/5 | 18/20 / 19/20 | 19/20 / 20/20 | pass | 4/4 | 2/2 |
| A | original UD-IQ4_XS (MTP8) | 14/15 | 4/5 / 4/5 | 18/20 / 19/20 | 18/20 / 19/20 | not measured (frontend-only) | not measured | 2/2 |
| C2 | DeepSeek Q4_K_M | 14/15 | 4/5 / 4/5 | 18/20 / 19/20 | 18/20 / 19/20 | pass | 3/4 | 2/2 |

Assisted = one bounded self-repair attempt on the first failed coding task and on RF04. The winner is
the frozen qualification-era reference (not re-run in this campaign); its RF04 failure is a genuine
`search_no_match_empty` bug that its repair fixed.

## 5. Memory and speed

| Candidate | Context | Qualification floor GiB (180K) | FE diagnostic floor GiB | Gen median tok/s | Prefill median tok/s | Draft accept |
|---|---|---|---|---|---|---|
| Winner | 224K server / 180K measured | 7.605 | same run | 105.2 | 2739.0 | - |
| C1 | 180K (192K ctx) | 4.763 | same run | 116.5 | 3345.6 | 85.3% |
| B2 | 180K (192K ctx), frontend-only run | 3.954 | 2.934 | 103.0 | 3015.8 | 86.4% |
| B1 | 180K (192K ctx) | 6.703 | same run | 118.5 | 3378.3 | 86.0% |
| A | 180K (192K ctx), frontend-only run | 3.930 | 2.870 | 105.8 | 3247.2 | 84.1% |
| C2 | 180K (192K ctx) | 3.179 | same run | 123.5 | 3147.3 | 86.4% |

Floors are the minimum available physical RAM seen during the run; higher is better. A and B2 had
no completed full tier: their 180K attempts aborted at RF01 at 3.930 / 3.954 GiB under the 4.0 guard.
Their frontend accuracy was measured in a separate frontend-only run at the 2.5 GiB diagnostic guard
(section 10); that lower floor is not a qualification number.

## 6. Strict versus diagnostic

* **RF04 price filter.** The original validator filtered to a hard-coded `Max price=10` and required
  at least one row, although the prompt never requires a product under $10 and the catalogue is
  model-authored. The corrected validator derives the threshold from the rendered data. B1, C1 and
  B2 failed raw *only* on that check and pass the corrected one. C2, A and the winner also fail the
  corrected check for a genuine reason - after a search with no matches their table still shows
  rows (`search_no_match_empty`).
* **Retrieval labels.** The harness compared the marker with `==`; B1 and C2 returned the correct
  value with the ledger's `EARLY_CODE=` / `LATE_CODE=` prefix. Both pass diagnostically. C1 returned
  empty visible output and remains a failure; the 256-token budget was a harness under-provision and
  the prompt now uses 1024 tokens with high-effort thinking still enabled.
* **C2 RD01** is a genuine deep-context contamination failure: the generated Python contained
  `LATE_CODE=COBALT-3N8P-62VF` as an expression (`SyntaxError: invalid decimal literal`). It is not
  a sandbox or policy artefact.
* **A RQ08 at 180K** is a genuine coding failure that the bounded self-repair fixed. It is counted as
  14/15 strict and 15/15 assisted; the 170K and 160K repeats were 15/15 raw.

## 7. Supplementary probes

* **Fresh v2 suite** (COD2 parse/debug, SQL2 window query, FE2 frontend, RET2 retrieval): B1 4/4;
  C1 3/4 (COD2 `parse_cents('$1,234.56')`); C2 3/4 (COD2 no fenced code block). A and B2 did not
  run the fresh suite because their full sessions aborted at RF01 before the extras.
* **Hard add-on** (H1 multi-file interval/ledger/median library with hidden tests; H2 window SQL):
  B1 2/2, C2 2/2, A 2/2, C1 1/2 (H1 `ImportError: cannot import name 'settle'` - its
  `calc/ledger.py` block was empty), B2 1/2 (H1 pass; H2 `OperationalError: no such column: o.id`).
* **RQ08 repeat** (coding): B1 and C2 pass on the repeat; no candidate showed a repeat-only collapse.

## 8. MTP8 output parity

Focused control on B1 with the same H1 prompt, temperature 0:

| Control | Drafts accepted | Completion | End-to-end | Gen window | H1 |
|---|---|---|---|---|---|
| spec on (MTP + lookup) | 415/454 | 534 | **14.9 s** | 64.1 tok/s | PASS |
| MTP block off, lookup on | 317/344 | 528 | 26.3 s | 72.0 tok/s | PASS |
| true no-speculation (`--window 1 --lookup 0 --no-draft`) | **0/0** | 541 | 28.2 s | 60.6 tok/s | PASS |

Spec-on and true-no-spec text is 99.85% similar and both pass all 14 H1 checks. The first control
was not a valid baseline: `--no-draft` removes the MTP block but leaves the engine's default
`--lookup 3` accelerator on, which is why it still accepted 317 drafts. Speculation is therefore
output-preserving on this task and 1.9x faster end-to-end.

## 9. Higher-precision PLE probe

B1 was re-run once with the higher-precision `Qwen4-35B-A3B-UD-Q6_K_XL` PLE table instead of the
UD-IQ4_XS table it borrows. On the same H1 prompt both pass all checks; generation is 66.1 vs 64.1
tok/s (one sample, within noise), drafts 399/425 vs 415/454, and the single-task host floor is
11.292 vs 11.269 GiB. No accuracy signal was detected on the only probe, so the Q6 table was not
adopted. No Q8 PLE file was available locally; a Q8 pair is the only remaining precision step and
was not downloaded. This is a trade-off observation, not a capability verdict.

## 10. Memory qualification and the engine floor

Every A/B2 full-suite abort occurred during RF01 at a floor that tracked the configured guard
(4.0 -> 3.95-3.99; 3.0 -> 2.95-2.99). The engine log shows why:

```
strata-poly: host RAM recovered after engine trim: 2988 -> 5095 MiB (floor 3072 MiB)
strata-poly: host RAM recovered after engine trim: 2827 -> 3154 MiB (floor 3072 MiB)
```

The engine targets 3072 MiB of free host RAM and trims its caches to recover. The sampler aborts
after 2 s below its guard, so any guard at or above 3072 MiB trips on the dip before the engine's
recovery. At the disclosed 2.5 GiB diagnostic guard the frontend phase completed all five tasks at
a **stable 2.870 GiB** (A) and **2.934 GiB** (B2), unchanged across tasks - the decline is bounded,
not a leak. Qualification still uses the full-suite floors: A 3.930 GiB, B2 3.954 GiB, both below
4.0 and far below the 6.0 deployment gate.

## 11. Ranking

Accuracy first, then RAM, context and speed. Strict and corrected scores are kept separate.

**Strict (as recorded) order:**

1. **Winner** - 19/20 raw, 20/20 assisted, 7.605 GiB, 105.2 tok/s.
2. **C1** - 19/20 raw, 19/20 assisted, 4.763 GiB, 116.5 tok/s.
3. **B2** - 19/20 raw, 19/20 assisted, 3.954 GiB, 103.0 tok/s.
4. **B1** - 18/20 raw, 19/20 assisted, 6.703 GiB, 118.5 tok/s.
5. **A** - 18/20 raw, 19/20 assisted, 3.930 GiB, 105.8 tok/s.
6. **C2** - 18/20 raw, 19/20 assisted, 3.179 GiB, 123.5 tok/s.

**Corrected (diagnostic) order:**

1. **C1** - 20/20 raw, 20/20 assisted, 4.763 GiB, 116.5 tok/s.
2. **B2** - 20/20 raw, 20/20 assisted, 3.954 GiB, 103.0 tok/s.
3. **Winner** - 19/20 raw, 20/20 assisted, 7.605 GiB, 105.2 tok/s.
4. **B1** - 19/20 raw, 20/20 assisted, 6.703 GiB, 118.5 tok/s.
5. **A** - 18/20 raw, 19/20 assisted, 3.930 GiB, 105.8 tok/s.
6. **C2** - 18/20 raw, 19/20 assisted, 3.179 GiB, 123.5 tok/s.

**Deployment filter (>=6.0 GiB):** the winner (7.605 GiB) and B1 (6.703 GiB) are the only candidates
that qualify. C1 leads the corrected table but fails the gate by 1.24 GiB; B2 ties the corrected
table but fails by 2.05 GiB and has a genuine H2 failure. Neither accuracy leader is deployable.

## 12. Limitations and not measured

* A's 180K coding phase scored 14/15; RQ08 failed and the bounded self-repair passed. The 170K and
  160K repeats were 15/15 raw. The 14/15 is used conservatively for the 180K row.
* A and B2 did not run the fresh v2 suite or the deep retrieval extra: their full sessions aborted at
  RF01 before the extras. Their frontend was measured in an isolated run at 180K.
* The winner was not re-run; its 19/20 / 20/20 and 7.605 GiB are the sealed qualification reference.
* Model-specific expert profiles and higher-precision KV were not re-tested in FINAL5. All candidates
  used the same UD-IQ4_XS profile and nvfp4 KV, so the comparison is controlled; the profile is a
  placement hint (41x256 use-count histogram), not weights.
* A and B2 frontend runs used a 2.5 GiB diagnostic guard, below the engine's 3072 MiB floor. This is
  disclosed and cannot improve their qualification status; both already failed at 4.0 GiB.
* MiMo/DeepSeek external audits remain quota-blocked and are off the critical path.

## 13. Provenance

* Consolidated data: `evidence/FINAL5_CONSOLIDATED.json`.
* Strict/diagnostic record: `evidence/FINAL5_STRICT_VS_DIAGNOSTIC.json`.
* Corrected RF04 validator: `runs/frontend_validate_one_v2.cjs`.
* Hard scorer: `suite_hard/score_hard.py`.
* Model SHA-256: Fable IQ4_XS `0B038013...816F`; DeepSeek IQ4_XS `5FF90B9B...168D`;
  Fable Q4_K_M `A4190E24...F00D`; DeepSeek Q4_K_M `EB755858...7B5F`.
* B1 config SHA-256 `9C21E9CB...13E6`; winner config `84BB5063...7682F`.

## 14. Decision

**No deployment.** No `DEPLOY WINNER` instruction was given, and the sealed GSQ IQ3_XXS winner
remains on 8080 with a 200 health response. If a deployment decision is requested later, the evidence
supports exactly two candidates on RAM and speed: the winner and B1. C1 and B2 lead the corrected
accuracy table but fail the gate; A and C2 fail it as well.
