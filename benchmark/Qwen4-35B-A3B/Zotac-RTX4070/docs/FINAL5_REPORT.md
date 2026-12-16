# FINAL FIVE-CANDIDATE ACCURACY COMPLETION — SINGLE COMPARISON (2026-12-16)

All five candidates tested under identical conditions: PolyStrata mapped MTP8
(`--window 8 --mtp-window 8`, `--kv nvfp4 --vram-pool --ram-experts-mib 2048 --threads 16`,
PLE mmap, server ctx 200000, actual prompt 179,983 tok), abort <6.0 GiB avail throughout.
Cold-pool disqualified per mission and not used. No threshold reductions. No deployment change.

## Final comparison table

| Candidate | Accuracy (matched-20 raw/assisted) | Frontend | Retrieval | RAM min (LOAD) | Gen tok/s | Prefill tok/s | Context attempted | E2E latency | Exact configuration |
|---|---|---|---|---|---|---|---|---|---|
| A UD-IQ4_XS mapped | NOT MEASURED (carrier abort) | NOT MEASURED | NOT MEASURED | **5.835** screen (13.68); full tiers 5.890/5.595/5.638 (12.10) | — (abort in prefill) | — | 180K | aborted ~30-60 s | UD split GGUF + IQ4_NL PLE (shard2), config strata-qwen4-...-ud-iq4_xs.json + bounded args above |
| B1 Fable-5 IQ4_XS | NOT MEASURED | NOT MEASURED | NOT MEASURED | **5.919** screen (14.49); full tiers 5.932/5.778/5.850 (13.16) | — | — | 180K | aborted in prefill | Single-file GGUF SHA256 0B038013…9616F + local IQ4_NL --ple-gguf, config strata-qwen4-fable_iq4xs.json |
| C1 DeepSeek-distilled IQ4_XS | NOT MEASURED | NOT MEASURED | NOT MEASURED | **5.848** screen (14.61); full tiers 5.739/4.375/5.938 (13.61) | — | — | 180K | aborted in prefill | Single-file GGUF SHA256 5FF90B9B…681D + local IQ4_NL --ple-gguf, config strata-qwen4-ds_iq4xs.json |
| B2 Fable-5 Q4_K_M | NOT MEASURED | NOT MEASURED | NOT MEASURED | **5.771** (12.59) | — | — | 180K | aborted in prefill | Single-file GGUF SHA256 A4190E24…CF00D + local IQ4_NL --ple-gguf, config strata-qwen4-fable_q4km.json |
| C2 DeepSeek-distilled Q4_K_M | NOT MEASURED | NOT MEASURED | NOT MEASURED | **5.912** (12.81) | — | — | 180K | aborted in prefill | Single-file GGUF SHA256 EB755858…B5F + local IQ4_NL --ple-gguf, config strata-qwen4-ds_q4km.json |
| Ref: Sealed GSQ IQ3_XXS Strata MTP2 (deployed) | **19/20 raw, 20/20 assisted** | 4/5 raw → 5/5 assisted (RF04 repair) | RET2/C1-class pass in prior suites | qualification-era ≥7.6; degraded-session 0.424 recorded (ungated control) | healthy median **105.194** | ~2739 (RET2 leg) | 224K server / 180K tasks | ~90-330 s/task degraded | launch-gsq-rco-iq3_xxs-224k (prefill 4096, kv q4_0 res20480, spec2, MTP blk40, Q8 PLE) |

MTP8 activation: engine log `MTP window 8 (cumulative confidence threshold 0.46)` verified on
Poly legs that reached generation in prior missions (draft acceptance 74-89% there); in this
mission all five aborted during carrier prefill before generation, so no acceptance sample exists
for the distilled pair — headers verify MTP blocks present (911 tensors, blk.40), qwen4exp,
vocab 248320. PLE precision: IQ4_NL for all Q4 candidates (disclosed; Q8_0 PLE follow-up variable
per cards' ~6% KLD claim, not used under RAM priority). Ernestas config: NOT FOUND (prior audit).

## Decision

**No candidate qualifies** (≥6 GiB throughout AND ≥90 tok/s AND measured accuracy ≥ winner):
every mapped floor lands 5.74-5.93 GiB at LOAD 12.1-14.6 on the current desktop.
**Retain the sealed GSQ IQ3_XXS Strata MTP2 winner.** No automatic deployment.

Retry trigger (exact): when winner-up avail sustains ≳13 GiB (LOAD ≳16.5-17 GiB), rerun
B1 → C1 → B2 → C2 → A full sessions (runner + continuation-leg pattern already proven);
rank by matched-20 raw accuracy vs 19/20 bar, then assisted, then genwin vs 90-120 target.
Q4_K_M variants were screened on their own (not eliminated by sibling results).

Cleanup (owner-directed, during this mission): 61.7 GB freed by deleting disqualified
unique-data artifacts (duplicate PLE copy, PLE-Q4, Compact.strata, GSQ IQ3_S trunk,
GSQ-control shard1; hashes preserved in records). Winner/rollback/candidate-A/distilled
files untouched; winner health verified after.

Audits: compact packets rebuilt ≤2.3 KB; MiMo/DeepSeek attempts remain quota-blocked
(disclosed in prior reports; no verdict fabricated).

Provenance: sessions `MTP8_poly_A_MAPPED_*`, `MTP8_poly_FABLE_IQ4XS_*`, `MTP8_poly_DS_IQ4XS_*`,
`MTP8_poly_FABLE_Q4KM_SCREEN_*`, `MTP8_poly_DS_Q4KM_SCREEN_*` (runs dir); outputs `FINAL5_*.out.txt`
beside this file; artifacts `C:\StrataData\distilled\` (Q4_K_M pair present; IQ4_XS pair removed
under sequential-storage plan after hash/evidence preservation — re-downloadable by recorded SHA-256).
