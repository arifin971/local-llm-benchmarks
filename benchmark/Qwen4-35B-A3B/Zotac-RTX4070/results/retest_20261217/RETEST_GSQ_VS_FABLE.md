# GSQ IQ3_XXS vs Fable IQ4_XS - v1.9.0 retest record

Fable is the saved v1.8.0 B1 run. GSQ is a fresh 2026-12-17 retest on the sealed
224K/q4_0/MTP2 Strata configuration. Both ran the identical 20 prompts at
temperature 0, high effort and 180,040-180,680 actual prompt tokens.

| Metric | GSQ IQ3_XXS | Fable IQ4_XS |
|---|---|---|
| Coding raw / assisted | 14/15 / 15/15 | 14/15 / 15/15 |
| Frontend raw / corrected | 5/5 / 5/5 | 4/5 / 5/5 |
| Matched-20 strict raw | 19/20 | 18/20 |
| Matched-20 strict assisted | 20/20 | 19/20 |
| **Matched-20 corrected raw** | **19/20** | **19/20** |
| **Matched-20 corrected assisted** | **20/20** | **20/20** |
| Fresh v2 | 3/4 | 4/4 |
| Hard H1/H2 | 2/2 | 2/2 |
| Retrieval corrected | pass | pass |
| Generation median | 130.2 tok/s | 118.5 tok/s |
| Prefill median | 2,965.7 tok/s | 3,378.3 tok/s |
| Draft acceptance | 77.3% | 86.9% |
| Minimum available RAM | 1.286 GiB | 6.703 GiB |

## Corrections

- Fable RF04 failed only because the original validator required a product under a hard-coded
  $10. B1's cheapest authored product was $12.25; the corrected data-derived filter passes.
- GSQ RF04 passed the original filter only because its cheapest authored product was $8.99.
  The corrected filter also passes. This is not an accuracy advantage.
- Fable retrieval passes after stripping the optional `EARLY_CODE=`/`LATE_CODE=` label prefix.
- GSQ retrieval passes after manually re-scoring the saved response; the runner crashed with
  `NameError: name '_re' is not defined`.
- GSQ FE2 is a genuine failure (TV Intelligence Monitor instead of Plant Care Tracker).
- Fable RQ05 is a genuine coding failure, repaired on its bounded retry.

## Limits

- B1 did not complete a 900-second retained-history test or long-duration soak.
- B1's 6.703 GiB is above the 6.0 GiB campaign floor but below the 7.0 GiB preferred gate;
  its summary records `gate_pass=false`.
- No GSQ PolyStrata comparison was completed.
- The engines and configurations differ; RAM and speed are as-deployed, not normalized.
- This 20-task result is not a universal accuracy ranking.
