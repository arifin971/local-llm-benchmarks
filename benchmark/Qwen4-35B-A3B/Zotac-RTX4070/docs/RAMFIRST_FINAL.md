# RAM-FIRST FINALIZATION — Q3 vs Q4 FINAL COMPARISON (2026-12-15)

Objective: higher coding/reasoning accuracy with Q4 while preserving ≥7 GiB available RAM;
speed secondary. Sealed GSQ IQ3_XXS winner preserved and restored after every test session
(final: health 200 on 8080, deployed config SHA-256 `84BB5063…7682F`, autostart Ready, 8081 down).
No deployment change was made. Host state caveat: by mission day the desktop ran at
~1.7–2.9 GiB free RAM with the winner up (fresh carrier task-min 2.93 GiB, gen 24.9 tok/s vs
105–113 tok/s healthy) — RAM-gate outcomes below are on this degraded host and are labeled as such.

## A. Historical recovery (40–55 tok/s @ ≥6 GiB?)
No prior Q4 configuration achieved 40–55 tok/s with ≥6 GiB RAM on this host:
- llama.cpp UD-IQ4_XS SPEC2 carriers: 43.34 tok/s @190K (RAM 5.364 FAIL), 40.268 @200K (5.123 FAIL), 38.08 @150K (5.304 FAIL).
- Strata MB5 UD-IQ4_XS spec2 CW: 29.459 tok/s, RAM 11.157 GiB — best **RAM-compliant** historical Q4.
- Basalt RB6-class variants were measured on IQ3-class models, never on UD-IQ4_XS; NInfer was never acquired (NOT_RUN).
Basalt UD-IQ4_XS (this campaign, k8v4): genwin 56.846 @180K / 63.056 @100K but RAM abort at 2.795/2.918 GiB.

## B. PolyStrata memory diagnosis & bounded fix
Unbounded Poly UD-IQ4_XS accuracy session sampler minimum fell to **0.465 GiB** (experts held in RAM + mmap/PLE file cache + KV on a 32 GB host already carrying ~7 GiB of desktop apps).
Bounded variants (`--ram-experts-mib 6144 --vram-pool`, then `4096 --threads 16`, kv q8_0, mmap PLE):
- 180K / 170K / 160K tiers all aborted at **6.79–6.88 GiB** during early prefill (just under the 7.0 gate; floor is host-baseline-dominated, tier-insensitive).
- Tighter 4096 MiB bound: abort at 6.792 GiB. No tier completed a carrier under the ≥7 GiB rule on this host state.
Memory controls verified in source: `--ram-experts-mib` (bounded hot-expert RAM, others via file cache/SSD), `--vram-pool`, `--kv-resident`, `--stage-mib/--stage-ring/--stage-next`, `--threads`, `--expert-swaps`; Windows P-core pinning does **not** exist (spin-wait only).

## C. Quick benchmark (1 screen/carrier + accuracy on survivors; fresh where stated)
| Config | RAM ≥7 GiB? | Accuracy evidence | Context | Speed evidence |
|---|---|---|---|---|
| 1. Sealed GSQ IQ3_XXS Strata (deployed) | Fresh-carrier task min 2.93 GiB **FAIL on degraded host** (qualification-era pass: session mins 7.1–13.2) | RQ08 repeats 8/12 deployed-warm; fresh set RQ08 1/3, C1 2/2, RD01 pass; RF05 pass / RF04 fail (fresh gens, fixed validator) | 224K server, 180K tasks | Healthy-era gen ~105–113 tok/s; degraded fresh carrier 24.9 tok/s |
| 2. GSQ IQ3_XXS PolyStrata | NOT RUN — source GSQ shard absent locally (only `.part` remnants; stock control already extensive) | — | — | — |
| 3. UD-IQ4_XS PolyStrata (unbounded, prior session) | Session min 0.465 GiB **FAIL** | RQ08 3/3, RD01 pass, C1 retrieval 0/2, RF05 build+Playwright PASS | 180K | Gen 105.7–142.3 tok/s, prefill ~3000–3350 tok/s (healthy host phases) |
| 3b. UD-IQ4_XS PolyStrata bounded (4096–6144 MiB experts) | Aborts at 6.79–6.88 GiB **FAIL (<7 by ≤0.2)** on degraded host | Not reached (carrier abort) | 180K/170K/160K attempted | Carrier aborted in early prefill (no genwin) |
| 4. UD-IQ4_XS Strata MB5 (historical best RAM-compliant) | Historical PASS 11.157 GiB (fresh rerun not done; host now degraded) | Subset 15/15 hybrid (historical); matched-20 coding/SQL 15/15 (this campaign, slow session) | 180K | CW 29.459 tok/s historical; this campaign 8.6–16.7 tok/s cold |
| 4b. UD-IQ4_XS Basalt-Ada k8v4 (historical RB-class) | FAIL 2.795/2.918 GiB | Matched-20 frontend 4/5 (prior campaign) | 180K/100K | Genwin 56.8/63.1 tok/s (prior campaign) |

## D. Ranking (RAM → accuracy → context → speed) and recommendation
1. **Sealed GSQ IQ3_XXS Strata (deployed)** — only config with full qualification evidence
   (retained PASS, diagnostic 119/120, sustained ~105 tok/s healthy). RAMFAILED only on today's degraded host.
2. **PolyStrata UD-IQ4_XS bounded** — best accuracy/speed evidence (RQ08 3/3, RF05 pass, gen 105–142)
   but **RAM-gate failing on this host** (6.8 GiB floor vs 7.0 gate; unbounded session collapsed to 0.47 GiB).
   On a clean host (desktop apps closed / fresh boot) it is the credible Q4 candidate; needs a clean-host pilot.
3. **Strata UD-IQ4_XS MB5** — RAM-compliant historically, accuracy strong (15/15 coding/SQL matched set),
   speed 17–29 tok/s class — dominated by Poly on speed, by winner on everything else.
4. **Basalt-Ada UD-IQ4_XS** — fastest non-Poly Q4 generation but catastrophic RAM (2.8 GiB). Rejected.
**Exact recommended configuration (retain):** sealed baseline — prefill 4096, effective min-p 0.5,
kv q4_0, resident 20480, max-context 224000, MTP2 blk40-iq3_xxs, Q8 PLE, effort high/thinking on
(deployed config `84BB5063…7682F`). **Optional pilot candidate (owner-approved clean-host test only):**
PolyStrata UD-IQ4_XS, `--ple-mmap --kv q8_0 --vram-pool --ram-experts-mib 6144 --max-context 262144`,
embedded MTP (or proven DFlash2), 180K tier — must demonstrate ≥7 GiB task-phase minima on a clean host
plus retained-900 s before any deployment consideration. No automatic deployment was performed.

Limitations: single-carrier screens are not sustained qualifications; host degradation confounds
all fresh RAM/speed readings today; accuracy samples remain small (RQ08 winner pass rate ~55–67%
across all runs; Q4 RQ08 3/3 + matched-set wins are n≤3 per cell). Provenance: sessions
`RAMF_WINNER_20261215T113259Z`, `RAMF_POLY_20261215T120820Z`, `RAMF_POLY_20261215T121324Z`,
`POLY_ACC_20261215T103741Z`, `REC_Q4XS_SESSION_20261214T171818Z` (runs dir).
