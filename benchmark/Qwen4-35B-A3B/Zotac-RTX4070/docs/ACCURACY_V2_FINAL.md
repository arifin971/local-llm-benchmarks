# ACCURACY-FIRST FINAL RECOVERY V2 — FINAL REPORT (2026-12-15)

No premature PASS is claimed. The sealed GSQ IQ3_XXS Strata winner was preserved throughout
(restored after every Poly session; final health 200 on 8080, deployed config SHA-256
`84BB5063…7682F`, autostart Ready). **No deployment replacement was made** and none is
recommended without owner approval. GitHub v1.0.0 is unchanged; v1.1.0 (below) is additive.

## Mission disposition

| # | Item | Disposition |
|---|---|---|
| 1 | Reconcile NInfer/Basalt RB6 vs original logs | DONE — `ACCURACY_V2_RECONCILIATION.md`. RB6/RB7/RB8 = GSQ IQ3_S @200K (34.5/33.5/33.3 tok/s, RAM 4.358/6.132/6.093, all FAIL), never UD-IQ4_XS. NInfer: never acquired/measured (1,944 B HF tree listing only). No historical Q4 route meets 40-55 tok/s with ≥6 GiB. |
| 2 | Host RAM diagnosis + clean baseline after reboot | Diagnosis DONE; reboot NOT executed (no autologon configured — a reboot strands the winner until manual logon; recorded as pending explicit owner word). Per-session LOAD baselines logged (14.4-17.7 GiB after winner stop). |
| 3 | Bounded Poly UD-IQ4_XS ≥7 GiB, 180K start (≥156K floor), embedded MTP vs DFlash2 | EXECUTED, RAM-FAILING — see §B. Both drafters abort ~6.95 GiB; testing stopped per stop rule (no sweep). |
| 4 | GSQ IQ3_XXS Poly control recovery | DONE — exact missing artifact was the ISTA shard-1 GGUF (15,537,914,144 B); re-downloaded, SHA-256 `6C9EDD5E…5B033` verified vs upstream LFS oid; Q8 table linked as shard 2; setup exit 0. Control carrier + V2 accuracy under bound: PASS (§C). |
| 5 | Surviving Q3/Q4 on corrected validators, identical unseen workloads | DONE — suite_v2 (COD2/SQL2/RET2/FE2), validators self-tested on known-good solutions before use. Winner 4/4; GSQ Poly 4/4; UD Poly did not survive the RAM gate (no gate-compliant accuracy run). |
| 6 | Q3 execution-backed + one bounded self-repair; raw vs assisted separate | DONE — Q3 raw: V2 4/4 + COD3 1/1 + RQ08 1/1. Self-repair never triggered (no raw failure in either attempt); assisted accuracy = raw accuracy; repair delta UNMEASURED (§D). |
| 7 | No exhaustive sweeps / no recycled failures / stop RAM-failing configs | Followed — bounded Poly stopped after the two structural variants (nvfp4 embedded + DFlash2); pool-size micro-steps explicitly rejected as sweep-by-inches (§B). |
| 8 | GitHub v1.1.0: corrected docs + runners + sanitized fixtures + raw summaries; v1.0.0 preserved | DONE via additive commit/tag v1.1.0 on `arifin971/local-llm-benchmarks` (see §F). |

## A. Host RAM degradation (item 2)

3.0 days uptime at V2 start (boot 2026-12-12 18:33), no autologon; pagefile peak 25.6 GiB;
free RAM with winner up swings 1.7-12.8 GiB (desktop apps: Chrome/Claude/ChatGPT/OpenCode +
winner cache). Poly LOAD phases (winner stopped) start at 14.4-17.7 GiB, then prefill consumes
~9-10 GiB in the first ~35K tokens on UD-IQ4_XS (expert arena 17.45 GB class) — a process-driven
decline (mmap PLE touched pages + expert file residency + KV staging), with the host baseline
setting the remaining headroom. The GSQ arena (12.11 GB class) declines less and stays ≥7 GiB.
A rebooted clean baseline remains the missing condition for a UD pilot; it was not executed
because no autologon is configured and the mission's reboot requires explicit owner word in-session.

## B. Bounded PolyStrata UD-IQ4_XS (item 3) — RAM-FAILING, stopped

Gate: available RAM ≥7.0 GiB throughout (LOAD + carrier + tasks), 180K actual prompt first.

| Variant (all `--vram-pool`, mmap PLE, threads 16) | Result |
|---|---|
| kv q8_0, `--ram-experts-mib 6144`, tiers 180K/170K/160K | Abort 6.876 / 6.817 / 6.869 GiB in early prefill |
| kv q8_0, `--ram-experts-mib 4096` (+threads 16 retry) | Abort 6.792 / 6.898 GiB |
| kv nvfp4, `--ram-experts-mib 2048 --pool-uncached`, embedded MTP | Abort **6.957 GiB @ ~38K/180K tokens** (LOAD min 16.47) |
| kv nvfp4, `--ram-experts-mib 2048 --pool-uncached`, genuine DFlash2 (`--dflash2`) | Abort **6.949 GiB @ ~36K/180K tokens** (LOAD min 16.16) |

Diagnosis: the first-35K-token decline is ~9.3 GiB and still steep at abort; the expert pool
(≥2 GiB cap) is a minority of it — the binding term is file-backed residency (mmap'd PLE table
pages + expert reads) that `--pool-uncached` only partially addresses (experts, not PLE).
`--ple-direct` is the structural alternative but stalls on Windows (issue #685, never used).
Drafter choice (embedded MTP vs genuine DFlash2) does not move the host-RAM trajectory.
Per the stop rule, no further UD variants (smaller pools / lower tiers) were attempted:
trajectory extrapolation breaches 7.0 GiB under every tested bound on this host state.
Unbounded historical Poly UD accuracy (RQ08 3/3, RD01 pass, C1 0/2, RF05 pass; session RAM min
0.465 GiB) is preserved in prior evidence but is **not** gate-compliant and is excluded from §C.

## C. Identical unseen-workload comparison (item 5) — survivors only

suite_v2 prompts/validators: `C:\StrataData\benchmarks\QWEN4_IQ4XS_FOUR_ARM_20261210T012639Z\r6_selection_20261210\suite_v2\`
(COD2 execution tests; SQL2 sqlite row-set vs reference query; RET2 179,982-token retrieval,
early/mid/late markers; FE2 single-file app, Playwright checks). Validators passed known-good
synthetic solutions before any model run.

| Config | COD2 | SQL2 | FE2 | RET2 | RAM evidence | Context / speed notes |
|---|---|---|---|---|---|---|
| Sealed GSQ IQ3_XXS Strata (deployed winner) | PASS (gen 18.0, degraded host) | PASS (18.3) | PASS (107.5) | PASS (74.0; prefill 2739.3) | Session min 2.53 GiB with winner up on degraded host (incumbent reference, ungated; qualification-era ≥7.6 GiB) | Server 224K; tasks ≤180K |
| GSQ IQ3_XXS PolyStrata bounded (nvfp4, 2048 MiB uncached, embedded MTP) | PASS (122.7) | PASS (142.5) | PASS (180.7) | PASS (100.3) | **Full-session min 7.029 GiB** (LOAD 16.32; carrier-only session min 7.562) | max-context 200000; carrier gen 93.1-124.5, prefill ~3137 |
| UD-IQ4_XS PolyStrata bounded (both drafters) | NOT RUN (carrier abort) | NOT RUN | NOT RUN | NOT RUN | FAIL 6.949-6.957 GiB | — |

Accuracy is **tied 4/4** between winner configurations at n=1/task — no Q4 superiority is
demonstrated (and UD-IQ4_XS has no gate-compliant accuracy evidence at all). GSQ Poly's RAM
margin above the gate is 0.029 GiB (~30 MiB) in the accuracy session — compliant but fragile;
it is an engine-transfer control, not an adoption candidate, without sustained qualification.

## D. Q3 self-repair (item 6) — raw vs assisted

- Raw Q3 (deployed winner, execution-backed, this session): suite_v2 **4/4**; COD3 strict-spec
  coding **pass** (gen 104.1); RQ08 (180K-context recovery task) **strict pass** (gen 71.8).
- Bounded self-repair: exactly one repair generation was authorized per failed task (feedback =
  failed check names only, no expected answers). **No raw failure occurred** in COD3 or RQ08,
  so no repair generation was consumed. Assisted accuracy = raw accuracy (6/6 execution-backed
  checks this session); the repair delta is **unmeasured**, not zero — stated plainly so a
  future failure-triggered attempt can measure it.

## E. Ranking and recommendation (accuracy → RAM ≥7 GiB → context → speed)

1. **Sealed GSQ IQ3_XXS Strata MTP2 (deployed) — RETAIN.** Only config with full qualification
   evidence (retained PASS era, diagnostic 119/120, V2 4/4 + COD3/RQ08 passes, 224K server).
   No challenger demonstrates superior accuracy; UD Q4 fails the RAM gate under every bound.
2. **GSQ IQ3_XXS PolyStrata bounded — control only.** V2 4/4, RAM-pass by ~30 MiB, faster short
   prompts; same weights as winner, so it isolates engine transfer, not model quality. Not a
   deployment candidate without sustained-900 s + margin.
3. **UD-IQ4_XS PolyStrata bounded — accuracy candidate, host-blocked.** Best unbounded accuracy
   hints (RQ08 3/3) but gate-failing on this host state; requires the rebooted clean baseline
   (owner-authorized) plus a ≥7 GiB-throughout pilot before any accuracy claim can be tested.
4. **UD-IQ4_XS Strata MB5 (historical)** — RAM-compliant historically (11.157 GiB) at 29.459
   tok/s; dominated. **Basalt UD-IQ4_XS** — RAM-catastrophic (2.8 GiB). **NInfer** — NOT_RUN/
   never acquired; excluded from ranking.

No deployment change was made. Any future adoption requires: owner-authorized reboot baseline,
≥7 GiB demonstrated throughout a sustained run, repeated accuracy at n≥12 interleaved vs the
sealed winner, and explicit owner approval.

## F. Publication (item 8)

GitHub `arifin971/local-llm-benchmarks`: v1.0.0 preserved byte-identical (tag untouched);
v1.1.0 adds this report, path-parameterized runners (`run_v2_session.py` lineage +
`validate_v2.py` / frontend validators), sanitized suite_v2 fixtures, and raw measurement
summaries (session `summary.json` files). Executed-script SHA-256 values are recorded in the
v1.1.0 results manifest; no weights, binaries, secrets, or private paths are published.

Provenance (runs dir): `V2_WINNER_20261215T152728Z`, `V2_SELFREPAIR_20261215T153242Z`,
`V2_RQ08_SELFREPAIR_20261215T153312Z`, `V2_POLY_UD_NVFP4_2048_20261215T153457Z`,
`V2_POLY_UD_NVFP4_2048_DFLASH2_20261215T153724Z`, `V2_POLY_GSQ_NVFP4_2048_20261215T153946Z`,
`V2_POLY_GSQ_NVFP4_2048_ACC_20261215T154248Z`; evidence outputs `V2_*.out.txt` alongside this file.
Independent challenges: **BLOCKED on credits/quota** — see `ACCURACY_V2_CHALLENGE_BLOCKED.md`
(every route attempted: free-tier quota exhausted; OpenRouter harness request 256K tokens vs
affordable 61K-124K; browser chat "Insufficient credits"). No MiMo/DeepSeek verdict was obtained
and none is fabricated; §E is provisional pending those challenges. Any sustained BLOCKING
finding when they run amends §E in a v1.1.1 addendum (v1.1.0 preserved).
