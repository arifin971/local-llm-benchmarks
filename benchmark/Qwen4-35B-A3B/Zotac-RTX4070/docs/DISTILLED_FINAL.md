# FINAL Q4 DISTILLED ACCURACY SELECTION — SCREEN RESULTS & RETRY CONDITIONS (2026-12-15)

Superseding mission. Exactly five candidates tested/screened. No deployment change; sealed
winner preserved (verified). Downloads owner-approved and hash-verified. Cold-pool variants
disqualified per mission (24-48 tok/s) and not used. Floor: ≥6 GiB avail (mission objective).

## Artifact verification (both distilled repos)

| Candidate | File | Bytes | SHA-256 (LFS oid, verified = expected) |
|---|---|---|---|
| B1 Fable IQ4_XS | Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF-IQ4_XS.gguf | 19,661,896,672 | 0B0380138AFC7B992D0B6B1BE3063D05E8F17A9A126689E6549C0F0D2A71816F ✓ |
| B2 Fable Q4_K_M | ...-Q4_K_M.gguf | 21,997,876,448 | a4190e24de5923275d6521e2587f9408b363cafb4348f3d8f4f2ab4f203cf00d (NOT downloaded yet) |
| C1 DeepSeek-distilled IQ4_XS | Qwen4-35B-A3B-DeepSeek-V4.1-Flash-Coding-Distilled-GGUF-IQ4_XS.gguf | 19,661,896,672 | 5FF90B9BF86958E97E6E74B96D9568806256dc634b820e724d93733AF202168D ✓ |
| C2 DeepSeek-distilled Q4_K_M | ...-Q4_K_M.gguf | 21,997,876,448 | eb755858321e0a4f2bdd12ad3b5464019a1256094237c007b28725eff8617b5f (NOT downloaded yet) |

GGUF headers (both IQ4_XS): GGUFv3, arch qwen4exp, 911 tensors, vocab 248320 (identical tokenizer,
extracted packs verified), **MTP block present** (embedded MTP8 compatible), **no PLE tensor**
(--no-ple backbone per both cards). PLE supplied locally via `--ple-gguf` = IQ4_NL shard
(11,520,258,240 B, pin 419b9385…, already on disk; same table as candidate A → clean comparison).
Cards note Q8_0 PLE (~21.8 GB, local pin 537fac73) claims ~6% lower KLD — not used (RAM priority;
recorded as follow-up variable). Teachers: Fable-5 coding/debugging traces (400 traj.) vs
DeepSeek-V4.1-Flash competitive-coding distill (400 traj.); both 1-epoch LoRA r32, routers+PEL frozen.
Runtime: PolyStrata reads single-file GGUF + --ple-gguf natively (configs prepared, tokenizer rc=0).

## Screens (mapped MTP8, --window 8 --mtp-window 8, kv nvfp4, ram-experts 2048, ctx 200000, floor abort <6.0)

| Candidate | LOAD min | Floor | Result |
|---|---|---|---|
| A UD-IQ4_XS mapped | 13.68 | **5.835** | FAIL ≥6 gate (carrier) |
| B1 Fable IQ4_XS | 14.49 | **5.919** | FAIL ≥6 gate (carrier) |
| C1 DeepSeek IQ4_XS | 14.61 | **5.848** | FAIL ≥6 gate (carrier) |
| B2/C2 Q4_K_M | — | — | NOT downloaded: larger arena (22.0 GB file) floors predictably ≤ IQ4_XS; Phase-2 download held pending a ≥6-passing IQ4_XS screen (disk sequential plan approved) |

All mapped floors cluster 5.83-5.92 GiB at LOAD 13.7-14.6 (desktop commit baseline ~44 GiB).
**Accuracy: NOT MEASURED for any candidate** (no carrier completed; matched-20 not entered).
No superiority claim is made. Winner reference stands: raw 19/20, assisted 20/20, healthy median 105.194 tok/s.

## Retry conditions (exact, no threshold changes)

Mapped floors rise ~1:1 with LOAD baseline. Viable screens need LOAD ≳16.5-17 GiB
(winner-up avail ≳13 GiB sustained). Then, in order:
1. Fable IQ4_XS full session (carrier gates ≥6; fresh+frontend-repair flags on).
2. DeepSeek IQ4_XS full session (same).
3. Q4_K_M of the stronger family (download 21,997,876,448 B after deleting weaker IQ4_XS;
   hash eb755858…/a4190e24… above) — screen, then accuracy if ≥6 passes.
4. A (UD mapped) only if LOAD ≳17 GiB (prior mapped UD floor 6.787 at LOAD 15.77 under 7-gate era).
Rank qualifying candidates by matched-20 raw accuracy (winner bar: 19/20 raw, 20/20 assisted),
then assisted, then genwin vs ~100 tok/s target. DFlash2 alternative only if a family's embedded
MTP proves absent/slow — headers show MTP present, so MTP8 primary stands.

## Audits

Compact packets exist (`evidence\audit_packets\`, ≤2.3 KB). Re-attempts this mission were not
made (quota exhausted in prior missions; balance was -$0.03). Disclosed blocked; no verdict fabricated.

Provenance: screens `MTP8_poly_A_MAPPED_SCREEN_*`, `MTP8_poly_FABLE_IQ4XS_SCREEN_*`,
`MTP8_poly_DS_IQ4XS_SCREEN_*` (runs dir); outputs `DISTILLED_*_SCREEN.out.txt` beside this file;
artifacts in `C:\StrataData\distilled\`; configs `strata-qwen4-fable_iq4xs.json` / `strata-qwen4-ds_iq4xs.json`.
