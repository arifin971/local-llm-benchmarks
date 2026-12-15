# Q4 POLYSTRATA MTP8 FINAL ACCURACY COMPARISON — REPORT & OWNER DECISION MEMO (2026-12-15)

Superseding mission. No deployment change; sealed GSQ IQ3_XXS Strata MTP2 winner preserved
(verified at closeout). No reboot, no desktop termination, no autologon change, no new downloads.

## Reference (existing, not re-run)

- Q3 winner raw matched-20: **19/20** (coding 15/15, frontend 4/5 RF04 fail); assisted **20/20**
  (RF04 one-attempt repair PASS). Healthy-era generation median 105.194 tok/s.
- Prior-mission evidence read: `MTP8_FINAL.md`, `RAM_AUDIT_MTP8.md`, `MTP8_AUDIT.md`,
  `ACCURACY_V2_FINAL.md`, `POLYSTRATA_FINAL_PROPOSAL.md`.

## Primary candidate: UD-IQ4_XS PolyStrata MTP8 — accuracy NOT MEASURED (RAM-blocked)

Bounded config from existing Poly setup (`--kv nvfp4 --vram-pool --ram-experts-mib 2048
--pool-uncached --threads 16 --max-context 200000 --window 8 --mtp-window 8`, PLE mmap).
Ernestas audit carried from `MTP8_AUDIT.md`: no Ernestas config found anywhere (recorded
UNVERIFIABLE); MTP8 semantics verified from engine help/register (window 8 default on Qwen4,
mtp-window 8, cumulative-confidence cutoff auto-ON window>4, scale 1.0; DMTP separate/opt-in,
weights absent, never enabled). Dynamic window = engine default 8 with explicit flags;
effective argv recorded per session summary; acceptance cannot be measured (no generation).

RAM outcomes (whole-session avail minima; abort = stop immediately):

| Attempt | LOAD | Floor | Tier |
|---|---|---|---|
| 7 GiB-gate era carrier (prior mission) | 15.77 | 6.787 (abort trigger) | 180K |
| 5 GiB floor, pool 2048 | 14.05 | **4.849 / 4.664 / 4.628** | 180K/170K/160K all breach |
| 5 GiB floor, pool 1024 | 14.74 | **4.813** | 180K breach |

Process telemetry: engine WS 0.94→10.79 GiB (+9.9) during prefill, commit 85% at abort.
No genwin (prefill aborts); ~100 tok/s target NOT demonstrated for UD-MTP8 in any bounded run.
No accuracy claim is made for UD-IQ4_XS.

## Engine control: GSQ IQ3_XXS PolyStrata MTP8 — partial (2 coding tasks strict-pass)

Same bounded MTP8 args on GSQ weights (identical argv construction; `--window 8 --mtp-window 8`
present, no `--dmtp`, no `--dflash2`):

| Attempt | LOAD | Carrier | Tasks completed | Floor |
|---|---|---|---|---|
| Pool 2048 | 14.66 | genwin 83.7, prefill 2972.4, draft 676/915 (73.9%) | RQ01 PASS 109.3 tok/s, RQ02 PASS 105.0 tok/s | breach 4.987 at RQ03 |
| Pool 1024 | 13.25 | genwin 100.9, prefill 3102.4, draft 711/919 (77.4%) | RQ01 PASS 99.6 tok/s | breach 4.951 at RQ02 |

MTP8 activation verified (draft acceptance 74-77% in timings). Speeds on completed tasks meet the
~100 tok/s target. Matched-20 NOT completed (breach at task 2-3); RQ01/RQ02 strict passes (n=2)
do **not** establish superiority over the winner's 15/15 coding. C1/RQ08-repeat/fresh/frontend
legs were not reached in-session (runner order: coding → extras → frontend validation).

## Alternative: UD genuine DFlash2 — not run this mission

Prior bounded DFlash2 carrier (7 GiB gate) aborted 6.949 GiB, trajectory-identical to embedded
MTP: drafter choice does not move host-RAM floor. With UD-MTP8 blocked at 4.63-4.85 GiB under the
5 GiB floor, a DFlash2 leg cannot change the gate outcome; recorded as assessed-not-run.

## RAM policy outcome (§C)

Preferred 7-8 GiB: **no Poly leg meets it** on the current desktop. Experimental 5 GiB floor:
**also breached by every leg** (floors 4.63-4.99 GiB). Never-collapse protection worked in all
Poly sessions (immediate abort at floor; no 0.424-style collapse under Poly). Recorded per session:
avail (500 ms sampler), commit %, pagefile MB, VRAM MB (telemetry.csv) + engine WS/private
(proc_telemetry.csv). The ungated winner control session's 0.424 GiB dip remains on record from
the prior mission (deployed server, desktop-driven).

## Decision (§F) — exact trade-off returned for owner decision

**No candidate demonstrates superior accuracy.** UD-MTP8 accuracy is unmeasured; GSQ-MTP8 has
n=2 partial coding passes at ~100 tok/s. Selecting any Q4 candidate today would rest on
quantization intuition, which §D forbids. **Retain the sealed GSQ IQ3_XXS Strata MTP2 winner.**

Exact trade-off for owner decision on any future Poly accuracy attempt:
- Option A (quieter-desktop window): retry UD/GSQ MTP8 matched-20 when LOAD baseline ≳16-17 GiB
  (GSQ completed carriers at 7.03-7.56 GiB in prior sessions under such baselines). No policy change.
- Option B (lower experimental floor): authorize a floor of ≈4.5 GiB (below the observed
  4.63-4.99 breaches). Risk: commit was 85% at abort; desktop responsiveness during Poly sessions
  will degrade noticeably; never-collapse protection would sit ~4.5 GiB above the historical
  0.424 GiB collapse point, but margin to instability is thin and workload-dependent.
- Option C (accept current evidence): keep winner; Poly MTP8 remains an engine-transfer also-ran
  (GSQ partial passes, UD unmeasured) until host state or policy changes.

## Audits

Compact packets (≤2.3 KB, ≤900-word caps) built in `evidence\audit_packets\`. Execution attempts
this mission (sequential, packet-only): MiMo and DeepSeek free models both returned
"Free usage limit reached" (OpenRouter balance was -$0.03 at last check). **Independent challenges
NOT obtained; disclosed as blocked; this report's ranking is provisional.** Unblock: OpenRouter
top-up ≥$1 or OpenCode Go/quota reset → rerun packet challenges → addendum.

Provenance: sessions `MTP8_poly_UD_MTP8_FINAL_20261215T190908Z`, `MTP8_poly_GSQ_MTP8_FINAL_20261215T191158Z`,
`MTP8_poly_GSQ_MTP8_1024_20261215T191832Z`, `MTP8_poly_UD_MTP8_1024C_20261215T192429Z` (runs dir);
outputs `Q4FINAL_*.out.txt` beside this file; runner `run_mtp8_session.py`.
