# Benchmark Methodology and Measured Comparison

## Methodology principles

- **Accuracy first**, then sampler-minimum RAM (accept ≥6 GiB available, reject ≤5 GiB),
  then sustained generation speed. A single cold carrier is never quoted as sustained.
- **Actual context is measured**, not nominal: server-reported `prompt_tokens` per request
  (authoring targets overshoot/undershoot by ~10%; e.g. a nominal-180K suite measured
  163,177 median prompt tokens and is labeled “~180K nominal / 163K actual” wherever quoted).
- **Cold/warm separation:** generation speed uses the engine gen-window
  (`predicted_per_second`); cached-prompt warm repeats are reported separately and never
  pooled into a headline median.
- **Evaluator integrity:** frozen historical scores are preserved byte-for-byte. Corrected-
  evaluator re-scores of saved responses are reported as *diagnostics*, never merged into
  historical tallies. SQL extraction, Python policy (benign `setdefault`), and one
  argument-order ambiguity (JS rate-limiter task) were corrected in a separate evaluator
  copy; swings are itemized below.
- **Retained protocol (current):** multi-turn client-resent history grown past the tier,
  then ≥900 s of timed operation with substantive rotating turns; the run **stops
  immediately** on RAM breach (<6 GiB) or server failure, and dead-server polling time is
  never counted as survival.
- **Frontend acceptance:** materialized project files must pass `npm install`,
  `npm run build`, and Playwright functional checks (desktop + mobile screenshots,
  console/page errors) before a frontend pass is recorded. Screenshots were captured for
  external visual assessment where operator vision was unavailable.

## Headline results for the sealed winner (GSQ-RCO IQ3_XXS MTP2)

| Measurement | Result |
|---|---|
| Frozen 120-task suite (historical evaluator, preserved) | 111/120 (primary 75/80, challenge 36/40) — missed the 76/80 primary gate by 1 |
| Corrected-evaluator functional diagnostic (same saved responses) | **119/120 (primary 79/80, challenge 40/40)** — SQL extractor healed 15/16 failed SQL records across both finalists; still fails MB7-P31. *Diagnostic, not fresh qualification.* |
| Unseen recovery set (12 coding/SQL, corrected evaluator) | 11/12 strict (fails business-days task, a borderline/nondeterministic item) |
| Debugging set (3 tasks) | 3/3 |
| Frontend set (5 tasks, build + Playwright) | 2/5 validated passes in the original run (RF02 landing, RF03 inventory); RF05 later passed in optimization generations — generation variance is material; fixed-validator re-score of the original generations is 3/5 (RF01 KPI artifact resolved; RF04/RF05-original still fail) |
| Sustained carriers (5 distinct @ ~180K actual) | median **105.194 tok/s** (77.112 cold first, then 104.7–110.2) |
| Retained (180K tier in 224K server, immediate-stop protocol) | **PASS 901.8 s** strict-argv run (455/455 turns OK, finals pass, min RAM 7.605 GiB). Repeatability limited: earlier attempts included a 733.5 s breach-stop and a co-resident collapse — see Limitations |

## Comparison against the paired finalist (GSQ-RCO IQ3_S, original MTP3)

| Dimension | IQ3_XXS MTP2 (winner) | IQ3_S MTP3 |
|---|---|---|
| Corrected diagnostic | 119/120 (79/80) | 119/120 (79/80) — tie |
| Recovery-12 | 11/12 | Not measured (session RAM-guard aborts, min 5.2–5.6 GiB) |
| Sustained carriers @ ~180K | median 105.194 tok/s (n=5) | attempt medians 37.6 / 48.9 tok/s (only 1 of 8 carriers >60) |
| Retained (matched 224K protocol) | PASS 901.8 s | FAIL both attempts (~25 s, RAM breach at `depth_synthesis`) |
| Frontend validated | 2/5 recorded (3/5 validator-corrected re-score) | Not measured (generations never ran; RAM gate) |

## Q4 challenger (UD-IQ4_XS) — accuracy advantage, operational rejection

A single-challenger matched comparison (20 tasks: 15 coding/SQL + 5 frontend, ~180K actual):

- **Accuracy: Q4 19/20 vs winner 16/20 recorded (17/20 validator-corrected)** (coding/SQL 15/15 vs 14/15; frontend 4/5 vs 2/5;
  paired discordants 3–0 to Q4). The accuracy advantage is real on this set.
- **Speed:** Strata ladder 64K–180K and KV/residency/spec combos: **13.4–20.0 tok/s**
  (best 100K tier 20.028). Basalt-Ada (ada.6, k8v4): 56.846 tok/s gen-window @180K and
  63.056 @100K (SSE predicted 87.5/88.8) — still below the 90 tok/s target.
- **RAM:** Strata legs pass (≥9.9 GiB sampler minima); **Basalt fails at ~2.8 GiB** available.
- **DFlash2:** no positive engine-level activation evidence was captured in any claimed
  DFlash2 run (argv shows MTP sidecar `--spec 6`, no `--draft dflash2`, no dflash engine-log
  lines). DFlash2 is **unproven** on this build/host and no DFlash2 speed claim is made.
- **Disposition:** operationally rejected for this host/build despite the accuracy edge;
  no configuration met sustained 90+ tok/s with RAM ≥6 GiB, so qualification (5-request +
  900 s retained) was not entered. The sealed Q3 winner was retained.

## Notes on speculative-decoding claims

Historical “DFlash2” labeled runs in earlier campaigns are proven only as MTP-sidecar
spec6 from captured argv/logs. All sealed-winner measurements in this release use the
MTP2 configuration above with identity-argv verification (`--mtp <sidecar> --spec 2`, no
`--draft` flag).
