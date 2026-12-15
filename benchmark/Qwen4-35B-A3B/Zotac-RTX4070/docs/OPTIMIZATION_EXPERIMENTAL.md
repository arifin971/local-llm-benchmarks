# EXPERIMENTAL — Adam-Inspired Prefill / Min-p Optimization Findings

> **Status: EXPERIMENTAL. None of this is in the sealed baseline.** The deployed
> configuration remains prefill 4096 with effective spec-min-p 0.5. Results below are
> isolated single-run measurements on the qualification host; accuracy differences are
> single samples and **no accuracy improvement or RAM causality is proven**.

## Prior art

Adam’s setup guide for the same model on a Turing RTX 2070 SUPER (8 GB, sm_75) documents a
tuned configuration with prefill 6144, KV int8, 131072 context, and environment flags
`STRATA_SM75_PERF/EXP`, `STRATA_BF16_TC` (claimed +18–24% prefill on Turing). Those
Turing-specific flags were **excluded** here (wrong architecture: host is Ada sm_89 with
its own default switch set), as were Adam’s context/KV/residency values.

## Isolated experiments (sealed invariants otherwise fixed)

Conditions: A = 4096/0.50 (baseline), B = 6144/0.50, C = 8192/0.50, D = 4096/0.65,
E = 4096/0.75, F = 8192 + tune 0.65. Measured on a 179,984-token carrier plus the
previously failed tasks (RQ08 business-days; RF01/RF04/RF05 frontend).

| Cond | Prefill tok/s | Gen tok/s | Draft accepted | Carrier elapsed s |
|---|---:|---:|---|---:|
| A 4096/0.50 | 2638.7 | 113.7 | 3556/4148 (85.7%) | 131.48 |
| B 6144/0.50 | 3152.1 | 140.4 | 3887/4581 (84.9%) | 107.32 |
| C 8192/0.50 | **3208.2** | **142.3** | 3876/4372 (88.7%) | 105.77 |
| D 4096/0.65 (launch arg) | 2575.6 | 131.8 | 3601/4071 (88.5%) | 123.94 |
| E 4096/0.75 (launch arg) | 2645.7 | 129.4 | 3442/3856 (89.3%) | 123.03 |
| F 8192 + tune 0.65 | 3142.4 | 128.8 | 3660/4076 (89.8%) | 110.86 |

Corrected reading: **C, not F, achieved the highest measured prefill** (and carrier
generation). F measured below C on both despite sharing prefill 8192 — session variance
dominates any min-p effect at n=1.

## Min-p applicability (source-verified)

- Launch-arg `--spec-min-p` is **ignored** for native-pack MTP on this build: the server
  template strips it and forces `GGUF_SPEC_MIN_P=0.5`. Conditions D/E as launched were
  therefore effective-0.5 replicates (their RQ08 split pass/fail demonstrates run-to-run
  nondeterminism at baseline, not a min-p effect).
- Per-request `sampling.strata_tune.spec_min_p` **does apply** (draft pool shrinks at
  0.65; probe RQ08 draft 821→626). At 0.65: RQ08 pass, carrier gen 131.1 tok/s.
  At 0.75: RQ08 fail, carrier gen 142.3 tok/s (deployed-warm server; not comparable
  head-to-head with cold-start A–C).
- The persistent route is config `sampling.strata_tune.spec_min_p`, used by F.

## Accuracy (previously failed tasks)

- RQ08: A fail, B pass, C not run (RAM guard), D′ (0.65/request) pass, E′ (0.75) fail,
  F-direct pass. Single samples flip at identical effective settings — **no proven
  accuracy improvement** for any setting.
- Frontend RF01/RF04/RF05 (build + Playwright, fixed validator): baseline A **2/3**, F **2/3**
  (RF01 passes in both once the KPI-text artifact is fixed; RF05 passes in both here; RF04
  search check still fails in both, price sub-check passes only in F). Equal counts; no proven improvement.

## RAM

All conditions (including baseline A) dipped below 6 GiB available during task phases on
the degraded experiment host (load phase ≈12 GiB in all; task-phase minima 2.2–6.6 GiB).
**No RAM causality is claimed** for prefill/min-p; dips track host state over the day.

## Bottom line

Prefill 6144/8192 is a genuine, architecture-independent prefill win worth considering
(+19–22% measured), with C (8192/0.50) the measured best. It is **not adopted** in v1.0.0:
retained-history was only verified at the sealed baseline, accuracy effects are
unproven at n=1, and min-p cannot be set persistently via launch args on this build.
Re-qualifying any variant requires retained re-verification plus repeated accuracy samples.

## Accuracy-recovery addendum (2026-12-15)

Independent MiMo/DeepSeek audits and focused repeated paired tests supersede the
single-sample readings above where they conflict:

- RQ08 repeats (n=12/arm, interleaved, deployed winner): base 8/12, per-request tune 0.65
  8/12, reasoning-budget 8192 7/12, budget 32768 7/12 — **no arm separates from baseline**;
  RD01 controls pass in all arms. Reasoning-budget enforcement shows no accuracy benefit
  (small-n 640/2048 probes were order-confounded and do not replicate at n=12).
- KV int8 (reload arm): RQ08 2/3, retrieval probe 1/2 — identical rates to q4_0 repeats,
  with generation collapsing to 8–22 tok/s. **No accuracy benefit; not adopted.**
- Persistent min-p via config `sampling.strata_tune` is behaviorally consistent with the
  per-request route (draft pools), but accuracy effect remains unproven at these samples.
- Corrected bottom line, unchanged: **C (8192/0.50) had the highest measured prefill;
  no accuracy improvement and no RAM causality is proven for any variant; baseline stands.**
