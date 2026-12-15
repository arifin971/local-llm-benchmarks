# MTP8 / ERNESTAS CONFIGURATION AUDIT — PolyStrata poly.14 (2026-12-15)

## 1. "Ernestas's complete configuration" — provenance verdict: NOT FOUND

Exact searches performed 2026-12-15:
- Local repo `C:\StrataData\polystrata\repo14` (case-insensitive `Ernestas`): **0 matches**.
- GitHub issue search `repo:simplexai-labs/PolyStrata Ernestas` (API): **total_count 0**.
- Web search "Ernestas PolyStrata Qwen4 MTP8": no Ernestas-authored config surfaced (nearest
  community config is zgsndzq's issue #667, an upstream-Strata tuning post the maintainer
  explicitly notes uses upstream flags, not strata-poly MTP).

Verdict: **UNVERIFIABLE attribution.** No Ernestas configuration exists in the local tree or
indexed GitHub. This audit therefore verifies the *equivalent MTP8 semantics* from primary
sources (engine `--help` on this host, `terminal/data/settings-register.json`, and this
campaign's measured draft-acceptance timings) and does not fabricate an attribution.
If the owner supplies the Ernestas config text/URL, it will be diffed against §2 flag-by-flag.

## 2. MTP8 semantics (embedded MTP, strata-poly) — verified from primary sources

- `--window N`: "the most tokens that go through the model at once while an answer is written:
  the one that is known and guesses at the ones after it" (engine `--help`, this host).
  Default 8 on Qwen4-class builds.
- `--mtp-window N`: "MTP draft block window size (1..--window; **default: 8 on Qwen4 when
  --window>=8, else 4**; also STRATA_POLY_MTP_WINDOW; **4 = legacy rollback**)" (engine `--help`;
  settings-register `STRATA_POLY_MTP_WINDOW`, `engine/src/poly/main.cpp`).
- **MTP8 configuration = `--window 8 --mtp-window 8`** (explicit; identical to defaults on Qwen4,
  stated explicitly so the run config is self-documenting and audit-checkable in captured argv).
- Confidence threshold (embedded MTP): cumulative confidence cutoff, rollback switch
  `STRATA_POLY_MTP_CUM` ("0: roll back MTP cumulative confidence cutoff (**default auto: ON when
  mtp_window > 4**; =1 forces ON; engine/src/poly/guesses.hpp)"), threshold multiplier
  `STRATA_POLY_MTP_CUM_SCALE` (default **1.0**, `guesses.hpp`). So MTP8 (window 8 > 4) has the
  cumulative-confidence cutoff **ON by default** at scale 1.0. Neither env is set in this
  campaign's configs (defaults apply); captured argv + server log are the verification record.
- Accepted draft tokens: per-request `timings.draft_n_accepted / draft_n` (SSE), recorded per
  task in this mission's summaries. Prior measured baselines (embedded MTP, window default):
  GSQ Poly carrier 767/929 (82.6%), GSQ Poly accuracy-session carrier 605/847 (71.4%);
  R1 UD-IQ4_XS drafts 375/482, 370/453. MTP8 legs in this mission report the same fields —
  activation is verified from timings, not assumed.

## 3. DMTP — investigated separately (distinct mechanism)

- `--dmtp DIR`: "opt-in Qwen4 DMTP cascade drafter directory (config.json + model.safetensors;
  **co-loads with native MTP**; also STRATA_POLY_DMTP_DIR; **strictly opt-in**)" (engine `--help`).
- `--dmtp-conf-cut F`: "DMTP cumulative confidence cutoff base in [0,1] (**default auto = 0.35
  with 0.65x adaptive scale**; 0 or off = disabled)" — this 0.35 belongs to **DMTP**, not to
  embedded MTP8's `STRATA_POLY_MTP_CUM` cutoff. Conflating the two is the error this audit avoids.
- `--dmtp-weights`: auto (nvfp4 on sm_120+, **q8 on sm_80/89** — this host is sm_89, so q8).
- DMTP requires local drafter weights (Piggy12/Qwen4-35B-A3B-dmtp or equivalent). This mission
  prohibits additional model-weight downloads and no DMTP weights exist locally
  (`C:\StrataData\polystrata\` contains only the DFlash2 drafter dir). **DMTP: audit-only,
  NOT enabled in any MTP8 leg.** Enabling it would be a separate owner-approved step.

## 4. What the MTP8 legs in this mission actually run (verification checklist)

Captured per session: patched argv (summary `args`), server log, per-task
`draft_accepted/draft_n`, genwin/prefill. Required for an MTP8 claim: `--window 8` AND
`--mtp-window 8` present, no `--dmtp`, no `--dflash2`/`--draft-model`, `draft_n > 0`.
Runner: `run_mtp8_session.py` (poly mode enforces exactly this argv construction).
