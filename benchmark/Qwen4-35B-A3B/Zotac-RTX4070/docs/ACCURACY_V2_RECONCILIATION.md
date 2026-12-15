# ACCURACY-FIRST V2 — HISTORICAL Q4 RECONCILIATION AGAINST ORIGINAL LOGS (2026-12-15)

Scope: reconcile contradictory historical claims about NInfer and Basalt RB6 on UD-IQ4_XS
against the original matrix/log lines. Sources (full paths):
- `C:\StrataData\benchmarks\QWEN4_IQ4XS_FOUR_ARM_20261210T012639Z\r6_selection_20261210\FINAL_MATRIX_R9.md` (R9 matrix; gates line 3, columns line 6)
- `C:\StrataData\benchmarks\QWEN4_IQ4XS_FOUR_ARM_20261210T012639Z\r6_selection_20261210\evidence\Q4_BASALT_LEGS.out.txt` (fresh UD-IQ4_XS Basalt carriers 2026-12-14)
- `C:\StrataData\benchmarks\QWEN4_IQ4XS_FOUR_ARM_20261210T012639Z\r6_selection_20261210\evidence\ninfer_table_hf_tree.json` (1,944 B HF tree listing only)

## 1. Basalt "RB6" — identity correction

Claim examined: "Basalt RB6 (on UD-IQ4_XS) achieved ~40-55 tok/s at ≥6 GiB" (implied by some summaries).

Original log rows (FINAL_MATRIX_R9.md lines 41-43) — all three RB variants are **GSQ IQ3_S**,
Basalt ada.6, k8v4, spec0, Q8_0 PLE (pin 537fac73), accepted context 200K(210433):

| Variant | Min RAM (GiB avail) | Gen tok/s (n=1) | Latency s | Verdict |
|---|---|---|---|---|
| RB6 | 4.358 | 34.5 | 338.8 | FAIL_MEASURED |
| RB7 | 6.132 | 33.5 | 338.5 | FAIL_MEASURED |
| RB8 | 6.093 | 33.3 | 346.3 | FAIL_MEASURED |

No RB6/7/8 row exists for UD-IQ4_XS in the R9 matrix. Line 137 explicitly records
"UD-IQ3_S/SG-IQ3_S | Basalt ada.6 | RB6/7/8 + int8 variants + tiers | NOT_RUN" — i.e. the
RB variant family was measured once (on GSQ IQ3_S @200K) and never transferred to UD-IQ4_XS
or to the UD-IQ3_S models. **Verdict: the claim is UNSUPPORTED; RB6-on-IQ4_XS was never run
in the historical campaign.** The nearest Basalt 40-55 tok/s rows are different configs:
GSQ IQ3_S ada.4 k8v4 49.8 tok/s @ RAM 6.926 (line 38, FAIL_MEASURED on speed gate ≥60) and
GSQ IQ3_XXS ada.6 k8v4 51.4 tok/s @ RAM 8.964 (line 45/53, FAIL_MEASURED on speed) — both Q3
models, both spec0 (no draft), both below the then-current ≥60 sustained gate.

Fresh UD-IQ4_XS Basalt legs (this campaign, Q4_BASALT_LEGS.out.txt) are the only IQ4_XS Basalt
measurements: carrier @180K genwin **56.846** tok/s (SSE pred 87.5) but sampler **RAM_ABORT
min 2.795 GiB**; carrier @100K genwin **63.056** (SSE 88.8) with **min 2.918 GiB**. Speed is
real; RAM is catastrophic. Neither meets ≥7 GiB (nor the older ≥6 GiB) at any context.

## 2. NInfer — never acquired, never measured

FINAL_MATRIX_R9.md line 155: "All Q3 | NInfer | any | NOT_RUN | pack not acquired; official
24GB target distinguished from actual load (R6 Q4 executed on 12GB)". The only NInfer artifact
in evidence is `ninfer_table_hf_tree.json` (a 1,944-byte HuggingFace tree listing — an inventory
fetch, not a pack download). No NInfer run directory, server log, speed, or accuracy row exists
anywhere in the campaign. **Verdict: every NInfer performance/capability claim for this host is
UNVERIFIABLE/NOT_RUN.** NInfer remains an untested hypothesis, not evidence; it cannot be ranked.

## 3. Corrected historical Q4 (UD-IQ4_XS) table — the only measured routes

| Route (UD-IQ4_XS) | Context | Min RAM GiB | Gen tok/s | Source |
|---|---|---|---|---|
| Strata spec2 native (MB5) | 180K | 11.157 | 29.459 (n=2) | FINAL_MATRIX_R9 line 65 |
| llama.cpp SPEC2 draft-mtp | 200K | 5.123 | 40.268 (n=1) | line 81 |
| llama.cpp SPEC2 draft-mtp | 190K | 5.364 | 43.34 (n=1) | line 82 |
| llama.cpp SPEC2 draft-mtp | 150K | 5.304 | 38.08 (n=1) | line 83 |
| Basalt ada.6 k8v4 spec0 (fresh) | 180K | 2.795 (abort) | 56.846 | Q4_BASALT_LEGS |
| Basalt ada.6 k8v4 spec0 (fresh) | 100K | 2.918 (abort) | 63.056 | Q4_BASALT_LEGS |
| PolyStrata unbounded (fresh session) | 180K tier | 0.465 (session min) | 105.7-142.3 short/mid | POLY_ACC session |
| PolyStrata bounded 6144/4096 MiB | 180/170/160K | aborts 6.79-6.90 | no genwin (prefill abort) | RAMF_POLY sessions |

**No historical Q4 configuration satisfies 40-55 tok/s AND ≥6 GiB simultaneously.** The
40-55 tok/s band exists only at RAM 5.1-5.4 GiB (llama) or 2.8 GiB (Basalt). The
RAM-compliant historical Q4 (Strata MB5) runs at 29.459 tok/s. Any earlier summary implying
otherwise conflated (a) GSQ-IQ3_S RB6 rows with UD-IQ4_XS, (b) Basalt SSE `predicted_per_second`
(87.5/88.8) with measured gen-window speed, or (c) NInfer inventory with measurement.

## 4. Host RAM degradation (diagnosis, reboot status)

Measured 2026-12-15: uptime 3.0 days (last boot 2026-12-12 18:33), no autologon configured
(Winlogon AutoAdminLogon/DefaultUserName empty), pagefile peak 25.6 GiB historically,
commit limit 57.82 GiB. Free RAM swings 1.7-12.8 GiB depending on winner cache state and
desktop apps (Chrome ~2.9 GiB across processes, Claude, ChatGPT, OpenCode). The Poly bounded
carriers start at 14.4-17.7 GiB free (LOAD phase) and lose ~9-10 GiB during the first ~14K
prefill tokens — a process-driven decline (expert pool + mmap PLE touched pages + KV staging),
not a static host shortage; the host baseline determines how much headroom remains when the
decline starts. A reboot was NOT executed in V2 (no autologon → winner would strand until
manual logon; the mission's "owner-authorized reboot" is recorded as pending explicit owner
word). V2 conclusions are therefore labeled with host state per session; the clean-baseline
Poly pilot remains conditional on a rebooted/clean host demonstrating ≥7 GiB throughout.
