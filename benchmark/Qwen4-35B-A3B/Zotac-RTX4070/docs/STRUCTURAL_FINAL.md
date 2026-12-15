# STRUCTURAL MEMORY RECOVERY — MEASURED RESULTS & TOMORROW'S DECISIVE CONFIGURATION (2026-12-15/16)

Amendment executed (GPU experiments resumed, no reboot, no desktop termination, no downloads,
no deployment change). Winner preserved/restored after every session; config hashes verified.

## Structural screens on UD-IQ4_XS (180K carrier, MTP8, floor abort <7.0 GiB)

Baseline mapped (prior): WS +9.9 GiB in prefill, floors 6.787 (LOAD 15.77) → 4.63 (LOAD 14.05);
decode ~90-118 tok/s short/mid when it ran. `--pool-uncached` is a **no-op on Windows**
(engine log: "unsupported on this platform (no O_DIRECT/F_NOCACHE)") — all prior "uncached"
results were mapped-mode results. Root cause is mapped file-backed residency in the engine process.

| Variant | LOAD | Carrier min | Carrier genwin/prefill | Task genwin | Verdict |
|---|---|---|---|---|---|
| A misapplied (env lost to shell quoting; max-ctx 188K only) | 13.54 | 6.999 abort | — | — | Invalid test, bug found & fixed (env-file) |
| A2: `STRATA_UNBUFFERED_LOAD=1` + `STRATA_COLD_POOL=1`, ctx188000 | 13.13 | **8.246 PASS** | 45.8 / 2092.6, drafts 378/431 | RQ01-03: 24.1-28.3 | RAM-compliant carrier; decode too slow; drift breach <7 at RQ04 (LOAD 12.09 session) |
| B: `STRATA_COLD_POOL=1` only, ctx188000 | 12.42 | **7.888 PASS** | 47.7 / 2194.3 | (full: 26.9-41.8 @160K) | Best balance; 180K tier breaches early in full session, 160K completes 8 tasks then drifts <7 |
| B continuation legs (160K) | 12.59 / 11.32 | 7.63 / breach 6.995 | 42.0 | RQ09 38.7, RQ10 33.8 | Desktop drift terminates legs after ~10 tasks |

Engine log proof (A2): `MTP window 8 (cumulative confidence threshold 0.46)`, nvfp4 KV 576 B/row,
4642/10496 experts in VRAM, pool-uncached unsupported warning. Ernestas config: NOT FOUND
(prior audit stands); MTP8 semantics otherwise verified. DMTP never enabled. `--ple-direct` on GSQ:
no #685 stall under bounded config, WS still grew (experts dominate) — not the UD lever.

## Accuracy measured (structural-B, 160K actual, corrected validators)

- **RQ01-RQ10: 10/10 STRICT PASS** (incl. RQ08 business-day reasoning, the winner's historical
  fail task in earlier sessions). Sessions: `MTP8_poly_UD_STRUCT_B_FULL_20261215T195316Z` (RQ01-08)
  + `MTP8_poly_UD_STRUCT_B_CONT_20261215T201405Z` (RQ09-10 merged scoring 10/10).
- Not reached: RQ11-RD03, RF01-05 frontend, fresh suite_v2, C1 (160K tier), self-repair (no coding
  failures to repair). Winner reference (prior mission): coding 15/15, frontend 4/5 raw → 20/20 assisted.
- **No superiority demonstrated:** UD subset is perfect but incomplete (10/15 coding, 0/5 frontend);
  winner coding is also 15/15. Speed: UD structural-B tasks 27-42 tok/s — **fails the ~100 tok/s
  target**; mapped mode meets speed but fails RAM on this desktop.

## Strongest structural solution + exact configuration for tomorrow's clean-host diagnostic

Tomorrow's clean host (fresh boot: LOAD baseline expected ≳18-20 GiB, commit baseline ~15 GiB)
changes the calculus: mapped-mode WS growth (+9.9 GiB) would floor at ~8-10 GiB — compliant AND fast.
Decisive sequence (single session each, abort <7.0 GiB, 180K actual first):

1. **Screen mapped (speed candidate):** UD Poly, `--kv nvfp4 --vram-pool --ram-experts-mib 2048
   --threads 16 --max-context 188000 --window 8 --mtp-window 8`, PLE mmap, NO env overrides
   (drop the no-op `--pool-uncached` or keep harmless — engine logs unsupported). Carrier + RQ01:
   proceed to full matched-20 only if cummin ≥7.0 after RQ01 and genwin ≥80.
2. **Fallback structural-B (RAM candidate):** same + `STRATA_COLD_POOL=1` env (config `"env"`),
   `--max-context 188000`. Carrier + RQ01 gate as above; expected genwin 30-45 tok/s.
3. Full run: RECOVERY20-15 + RF01-05 (build+Playwright) + C1 + RQ08-repeat + fresh COD2/SQL2/FE2/RET2,
   one-attempt repair per failed task, raw vs assisted separate, cold/warm genwin split by task order.
   Runner: `run_mtp8_session.py` poly mode (`--ram-floor 7.0 --fresh --frontend-repair`,
   `--env-file` for B; legs via `run_ud_continue.py` pattern if drift interrupts).
4. Deployment bar unchanged: ≥7 GiB whole-session (8 preferred) + ~100 tok/s + accuracy ≥ winner
   (19/20 raw) demonstrated. Anything less returns to owner with this memo's trade-off table.

## Audits

Compact packets rebuilt≤2.3 KB (`evidence\audit_packets\`); MiMo/DeepSeek free-model attempts again
returned quota-exhausted this mission — **not obtained, disclosed, nothing fabricated.**

Provenance: outputs `STRUCT_UD_*.out.txt` beside this file; sessions `MTP8_poly_UD_STRUCT_*` (runs dir).
