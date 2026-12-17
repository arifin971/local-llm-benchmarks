# v1.10.0 — IPTV dual-model benchmark (corrected)

Additive release. `v1.9.0` and all earlier tags are preserved unchanged.

This entry publishes the corrected IPTV monitor v6.4 plus the Qwen3-VL-2B +
Nanbeige4.3-3B evaluation on `DESKTOP-9LQHMSJ`. It is a measurement record,
not a production deployment.

## Headline verdict

* **Pair-only functional qualification.** The two CPU models pass their own
  parser/policy, v6.3 defect, zero-byte, prompt and private replay suites.
* **Three-model 8 GiB gate: FAIL.** The requested four-player run left
  **1,497 MiB (1.46 GiB)** free. The earlier lighter run without players left
  **5,782 MiB (5.65 GiB)**. Both are below the original **8 GiB** requirement,
  which was not lowered.
* No production model was deployed or switched. Qwen4 on `127.0.0.1:8080`
  was never restarted or unloaded.

## Accuracy

| Run | Q4 | Q3 |
|---|---:|---:|
| 4 frames, pre-registered | 29/36 (80.6 %) | 29/36 (80.6 %) |
| 1 frame, old prompt | 28/36 (77.8 %) | 29/36 (80.6 %) |
| 1 frame, corrected prompt | not rerun | **28/36 (77.8 %)** |

The shipped configuration is Q3, one frame. **28/36 is the headline**, not
29/36. The pre-registered four-frame result was 29/36 for both quantizations.
Q3 is smaller and faster, not universally more accurate.

The deterministic monitor raised **28/28 defect alarms with 0 false alarms**
on the 8 normal clips. The final pipeline alarm decision was **36/36**. That
is a deterministic/monitor result, not an AI-alone result. Final class was
34/36 exact; the two misses are still slate cards called `BLACK_SCREEN`.

## Nanbeige RCA

Six cases: **6/6 schema-valid**, **0 policy violations**, **0 invalid or
abstained**, p50 25.9 s / max 30.0 s. The two proven findings per case trace
to measured fields; suspected causes were not independently verified.
**Schema validity does not establish troubleshooting accuracy.**

## Artifacts

| Artifact | SHA-256 |
|---|---|
| v6.4 monitor `app/monitor.py` | `BE781ED134F3446692F7AF51354687E34BFFC37D9277FFAA73CC38933EACE487` |
| v6.4 package ZIP, 6,352,714,818 bytes | `5dd3e452fa45e080eaaeeb276338f5a2993a369f7d37a837b2f169b9393414ab` |
| Qwen3-VL-2B UD-Q3_K_XL | `2403e3d47221789de5da907485db04b6076aaabbd55ce690e79bf1d0772532b0` |
| Qwen3-VL-2B UD-Q4_K_XL | `e5a6163efa0760ccf173d10d933d8ddc73f4c892f3b39ec5f281c999a1c9c8be` |
| mmproj-F16 | `cd5a851d3928697fa1bd76d459d2cc409b6cf40c9d9682b2f5c8e7c6a9f9630f` |
| Nanbeige4.3-3B Q4_K_M | `13e6af49c47760a4f05cb438ca6d0828ff351f937e9f3fd78ae87a54b23c67d8` |
| v6.3 monitor / rollback reference | `81BBD870D2B45A320F21756520350F76359CF76CBCE2388B170BE6F042E6BB4A` |

The v6.4 ZIP is a local sealed artifact and is **not** a GitHub asset: it is
6.35 GB and contains the real channel inventory and model weights. Only the
sanitized benchmark tree is published here. `evidence/release_hashes.json`
records the ZIP hash and the exact model hashes.

## What was corrected

* The strict package verifier now rejects unlisted, duplicate and unsafe
  paths and enforces the 66 product / 3 model counts.
* The two missing regression suites were restored: `test_replay_tuning.py`
  (private replay, 60/60) and `test_zero_byte.py` (2/2).
* The frame-count prompt no longer claims four JPEGs when one frame is sent.
* `FROZEN` is parsed as a declared class instead of being coerced to
  `UNKNOWN`.
* Evidence text now separates the 29/36 pre-registered four-frame result from
  the 28/36 corrected one-frame rerun.

## What is not claimed

* No three-model qualification.
* No universal Q3-over-Q4 superiority.
* No AI-produced 100 % alarm score.
* No Nanbeige root-cause accuracy.
* No production deployment or model switch.

See `README.md`, `docs/CONCURRENCY_AND_RAM.md`,
`docs/DETERMINISTIC_AND_FUSION.md` and `docs/RCA_NANBEIGE.md`.
