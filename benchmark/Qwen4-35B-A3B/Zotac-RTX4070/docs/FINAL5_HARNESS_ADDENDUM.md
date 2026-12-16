# FINAL5 harness addendum — validator defects, strict vs diagnostic, and control corrections (2026-12-17)

Scope: the FINAL5 candidate campaign measured four distilled candidates against the sealed
winner on the matched r11-recovery 20-task suite (15 coding + 5 frontend) plus the fresh v2
suite, the deep-context retrieval extra and the hard H1/H2 add-on. Two defects in the original
scoring harness were found after the C1 and C2 releases. This addendum records them, the
corrected checks, the resulting strict-versus-diagnostic scores for all five candidates, and
two control corrections found while completing the campaign.

This document **does not modify** `C1_VS_WINNER.md` or `C2_VS_WINNER.md`. Those files are tagged
(v1.6.0 / v1.7.0) and their recorded SHA-256 values stand. The corrections live here and in the
consolidated report only.

Scoring rule used throughout:

* **Strict** = exactly what the harness recorded during the run. Frozen, never rewritten.
* **Diagnostic** = the same run re-scored with a corrected check, and only where the original
  check is demonstrably invalid. Genuine model failures stay failures in both columns.

## 1. RF04 `price_filter` required a product cheaper than $10 that the task never asks for

`frontend_validate_one.cjs` (SHA-256 `5D372B96114C0B71D6DA8FE19D99B36DC06BB01B79E5A87D1B865A1C262865A2`)
fills the "Max price" input with the literal `10` and then requires the table to still show at
least one row and every visible price to be ≤ 10.01:

```js
await fillByPlaceholder('Max price', '10');
const prices = ... // parse prices from visible rows
checks.price_filter = prices.length >= 1 && prices.every((v) => v <= 10.01);
```

The RF04 prompt only says that prices are numbers like `19.99`, that at least six products must be
shown, and that a max-price filter must work. It never requires a product under $10, and the product
dataset is authored by the model under test. Any valid dataset whose cheapest item costs more than
$10 therefore fails the check no matter how correct the filter is. This is unsatisfiable by
construction, not a model failure.

Corrected check (`frontend_validate_one_v2.cjs`, SHA-256
`DDA25C841D95661689D2E9F734C9889414D100C7C472C63028F309FC5AF5CE94`): derive the threshold from
the rendered data.

1. read the baseline prices and take the cheapest;
2. filter to `cheapest − 1.00` → expect **zero** rows (`price_filter_excludes`);
3. filter to `cheapest` → expect **≥ 1** row, every row ≤ `cheapest`, and fewer rows than baseline
   (`price_filter`, `price_filter_narrows`);
4. clear the filter → the baseline row count returns (`price_restore`).

Re-scored against the saved RF04 responses (CPU only, no model re-run):

| Candidate | Baseline rows | Cheapest | price_filter v2 | Failing check(s) |
|---|---|---|---|---|
| B1 Fable IQ4_XS | 8 | 12.25 | **PASS** | — |
| C1 DeepSeek IQ4_XS | 8 | 12.00 | **PASS** | — |
| B2 Fable Q4_K_M | 8 | 12.00 | **PASS** | — |
| C2 DeepSeek Q4_K_M | 8 | 12.00 | **FAIL** | `search_no_match_empty` (price filter itself passes) |
| A original UD-IQ4_XS | 8 | 12.00 | **FAIL** | `search_no_match_empty` (price filter itself passes) |

C2 and A fail for the same genuine reason: after typing a search term that matches nothing, their
table still shows rows. The winner's raw RF04 failure is the same genuine `search_no_match_empty`
bug; it fails the corrected check as well, so its 19/20 does not change. All datasets had distinct
prices, so the uniform-price edge case of the corrected check was not exercised.

## 2. Deep-context retrieval compared the marker value with a literal `==`

The harness asked for `{"early": ..., "late": ...}` and compared each field with `==` against
`EMBER-7Q4M-91XK` / `COBALT-3N8P-62VF`. Two candidates returned the value with the ledger's label
prefix attached:

```json
{"early": "EARLY_CODE=EMBER-7Q4M-91XK", "late": "LATE_CODE=COBALT-3N8P-62VF"}
```

That is the correct marker, correctly retrieved from a 180K-token ledger; the strict comparator
scored it as a failure. The corrected comparison strips an optional `EARLY_CODE=` / `LATE_CODE=`
prefix, and the prompt now asks explicitly for the bare value. The output budget was also raised
from 256 to 1024 tokens while keeping `reasoning_effort: high`: at 256 tokens a reasoning model can
spend the whole budget in `reasoning_content` and never emit the answer, which is a harness
under-provision, not a retrieval failure.

| Candidate | Returned | Strict | Diagnostic | Basis |
|---|---|---|---|---|
| B1 | `EARLY_CODE=…`, `LATE_CODE=…` | fail | **pass** | label prefix only |
| C2 | `EARLY_CODE=…`, `LATE_CODE=…` | fail | **pass** | label prefix only |
| C1 | empty visible text, `finish_reason=length` at 256 | fail | **fail (unmeasured)** | no saved answer to re-score; the 256-token budget is the documented harness defect, so this is not a capability verdict |
| A, B2 | not run | — | — | full sessions aborted at RF01 before the extras |

## 3. Audit: C2's RD01 was context contamination, not a policy rejection

An earlier note described C2's RD01 result as a sandbox/policy rejection. The saved artefact
`runs\MTP8_poly_C2_FULL_UNGATED_20261216T135417Z\scoring\RD01\result.json` shows
`status: BLOCKED` with `syntax:SyntaxError('invalid decimal literal', ... 'LATE_CODE=COBALT-3N8P-62VF')`.
The generated code echoed the ledger's late marker into a Python expression, which is a genuine
deep-context contamination failure by the model. It remains a failure; it is not a harness or
sandbox artefact.

## 4. Strict versus diagnostic totals (matched 20 = 15 coding + 5 frontend)

| Candidate | Strict raw | Strict assisted | Diagnostic raw | Diagnostic assisted | Change |
|---|---|---|---|---|---|
| Winner GSQ IQ3_XXS | 19/20 | 20/20 | 19/20 | 20/20 | none (RF04 search bug real; repair passed) |
| C1 DeepSeek IQ4_XS | 19/20 | 19/20 | **20/20** | **20/20** | RF04 v2 pass |
| B2 Fable Q4_K_M | 19/20 | 19/20 | **20/20** | **20/20** | RF04 v2 pass |
| B1 Fable IQ4_XS | 18/20 | 19/20 | **19/20** | **20/20** | RF04 v2 pass |
| A original UD-IQ4_XS | 18/20 | 19/20 | 18/20 | 19/20 | none (RF04 search bug real); RQ08 repaired |
| C2 DeepSeek Q4_K_M | 18/20 | 19/20 | 18/20 | 19/20 | none (RF04 search bug real); RD01 repaired |

Assisted means one self-repair attempt on a single failed coding task and the RF04 one-attempt
repair for the frontend. B1's RQ05 is a genuine bug (`counts[host] += 1` before initialisation →
`KeyError: 'a'`), repaired on the retry. C2 repaired RD01 (contamination syntax error). C1 needed
no coding repair (15/15 raw). A's 180K coding run scored 14/15: RQ08 failed and the bounded
self-repair passed; the 170K and 160K repeats were 15/15 raw. B2's 180K coding run was 15/15.

The retrieval extra is reported separately from the 20 and does not change the totals above.

## 5. Control corrections found while completing the campaign

### 5.1 `--no-draft` is not a non-speculative baseline

The first parity control launched B1 with `--no-draft`. The engine log confirms the MTP block was
not loaded (no `MTP window 8` line), but the request still reported **317 of 344 drafts accepted**
and decoded 528 tokens in 26.3 s. The engine has a second accelerator, `--lookup` (n-gram
continuation, default 3), which `--no-draft` does not disable.

A true control requires `--window 1 --lookup 0 --no-draft`. Re-run on the same H1 prompt:

| Control | Drafts accepted | Completion | End-to-end | Gen window | H1 |
|---|---|---|---|---|---|
| spec on (MTP + lookup) | 415/454 | 534 | **14.9 s** | 64.1 tok/s | PASS |
| MTP block off, lookup on | 317/344 | 528 | 26.3 s | 72.0 tok/s | PASS |
| true no-speculation | **0/0** | 541 | 28.2 s | 60.6 tok/s | PASS |

Spec-on and true-no-spec text is 99.85% identical (sequence similarity), and both pass all 14 H1
checks. Speculation is therefore output-preserving on this task and 1.9x faster end-to-end. The
MTP-block-off run differs more in prose (87.9% similarity) despite passing H1, which is why it
cannot be used as the parity baseline.

### 5.2 The RAM guard was above the engine's own host-RAM floor

Every full-suite abort for A and B2 occurred during RF01 at a floor that tracked the configured
guard almost exactly (4.0 -> 3.95-3.99; 3.0 -> 2.95-2.99). The engine log explains it:

```
strata-poly: host RAM recovered after engine trim: 2988 -> 5095 MiB (floor 3072 MiB)
strata-poly: host RAM recovered after engine trim: 2827 -> 3154 MiB (floor 3072 MiB)
```

The engine targets 3072 MiB of free host RAM and trims its caches to recover when a transient dip
goes below that. The external sampler aborts after 2 s below its guard, so any guard at or above
3072 MiB trips on the dip *before* the engine's recovery, and no tier can ever pass. The decline is
controlled (the engine recovers), not an uncontrolled leak.

For accuracy measurement only, A and B2's frontend phase was therefore re-run with a disclosed
**2.5 GiB diagnostic guard**, 0.5 GiB below the engine's own 3072 MiB floor. Both completed all
five frontend tasks at a flat floor — **2.870 GiB** (A) and **2.934 GiB** (B2) — with no further
decline across tasks, confirming the dip is bounded. Their qualification status is unchanged: both
had already failed the 4.0 GiB discovery guard during RF01 (A 3.930, B2 3.954), and neither
approaches the 6.0 GiB deployment gate.

## 6. Provenance

| Artefact | Path | SHA-256 |
|---|---|---|
| Original RF04 validator | `...\runs\frontend_validate_one.cjs` | `5D372B96…865A2` |
| Corrected RF04 validator | `...\runs\frontend_validate_one_v2.cjs` | `DDA25C84…5CE94` |
| Strict/diagnostic record | `...\evidence\FINAL5_STRICT_VS_DIAGNOSTIC.json` | `0E7482F6…32A12` |
| Consolidated record | `...\evidence\FINAL5_CONSOLIDATED.json` | `F1E1524F…429C0` |
| Hard scorer | `...\suite_hard\score_hard.py` | `76B60AE2…172304` |

All re-scores above were produced from the saved model responses on the CPU; no candidate was
re-run for the corrections.
