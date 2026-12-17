# IPTV dual-model benchmark on RTX 4070 (Zotac) — v1.10.0

Corrected release of the IPTV monitor plus a two-model CPU vision/RCA pair,
measured on `DESKTOP-9LQHMSJ` on 2026-12-17. This is an additive benchmark
entry; the earlier Qwen4 releases and tags are untouched.

| Item | Value |
|---|---|
| Host | `DESKTOP-9LQHMSJ`, Windows 11 Pro 10.0.22631, i7-13700 (16C/24T), 31.74 GiB visible RAM |
| GPU | NVIDIA GeForce RTX 4070, 12,282 MiB, driver 610.88 (Zotac) |
| Runtime | Python 3.11.9; FFmpeg 8.0.1; llama.cpp build 13171 (`88405c1af`), CPU placement |
| Vision candidate A | `Qwen3-VL-2B-Instruct-UD-Q4_K_XL.gguf`, 1,077.4 MiB |
| Vision candidate B | `Qwen3-VL-2B-Instruct-UD-Q3_K_XL.gguf`, 924.0 MiB |
| Projector | `mmproj-F16.gguf`, 781.4 MiB, shared by A and B |
| RCA model | `Nanbeige4.3-3B-Q4_K_M.gguf`, 2,664.3 MiB |
| Monitor release | v6.4, monitor SHA-256 `BE781ED134F3446692F7AF51354687E34BFFC37D9277FFAA73CC38933EACE487` |
| Package ZIP | 6,352,714,818 bytes; SHA-256 `5dd3e452fa45e080eaaeeb276338f5a2993a369f7d37a837b2f169b9393414ab`; local artifact, not attached to the GitHub release |
| Production change | none; Qwen4 on `127.0.0.1:8080` was never restarted, unloaded or modified |

## Verdict in one paragraph

The pair is a useful **evidential sensor**, not an alarm source. On the
36-case screen the final monitor pipeline raised every defect alarm and no
false alarm, with the deterministic layer owning the alarm decision. The
corrected one-frame Qwen3-VL-2B Q3 result is **28/36 strict (77.8 %)**; the
pre-registered four-frame result was **29/36 (80.6 %)** for both Q4 and Q3.
Q3 is smaller and faster, but it is **not universally more accurate** than Q4.
The requested four-player concurrency run left **1,497 MiB free**, and the
lighter three-model run left **5,782 MiB (5.65 GiB)**. Both are below the
original **8 GiB** gate, so the three-model configuration is **not
qualified**. The portable pair passes its own functional suites on this host;
destination-machine qualification is still required. No production model was
deployed or switched.

## Headline measurements

### Accuracy (36 cases, strict expected picture class)

| Run | Q4 (A) | Q3 (B) |
|---|---|---|
| 4 frames, pre-registered | 29/36 (80.6 %) | 29/36 (80.6 %) |
| 1 frame, before prompt correction | 28/36 (77.8 %), 1 invalid, 1 abstain | 29/36 (80.6 %), 0 invalid, 0 abstain |
| 1 frame, corrected frame-count prompt | not rerun | **28/36 (77.8 %)**, 0 invalid, 0 abstain |

The 28/36 corrected one-frame figure is the headline for the shipped
configuration. The 29/36 four-frame figure is the pre-registered result. They
must not be conflated: the one-frame rerun cost one case after the prompt was
corrected to stop claiming four images.

### Latency and memory (CPU, one slot, context 4096)

| Run | Vision p50 / p90 / max | Working set after 10 varied cases |
|---|---|---|
| Q4, 1 frame | 2,945 / 3,841 / 7,966 ms | not measured |
| Q3, 1 frame (old prompt) | 2,759 / 3,729 / 4,326 ms | 2,087 MB (+17 MB) |
| Q3, 1 frame (corrected) | **2,563 / 3,251 / 3,955 ms** | 2,087 MB (+17 MB) |
| Q4, 4 frames | 4,035 / 5,143 / 9,731 ms | 4,166 MB (+1,949 MB) |
| Q3, 4 frames | 3,903 / 4,847 / 5,306 ms | 4,012 MB (+1,917 MB) |

Four frames cost about 1.9 GB of retained server working set on this build.
That is why the portable package samples one frame.

### Deterministic and fusion result

* Deterministic defect alarms: **28/28**; **0** false alarms on the 8
  normal-picture clips.
* Final pipeline alarm decision: **36/36** correct across 28 defects and 8
  normal clips. This is a deterministic/monitor result, not an AI-alone
  result; the vision model can raise a suspect but cannot raise or clear an
  alarm by itself.
* Final class: **34/36** exact. The only two misses are still slate cards
  classified `BLACK_SCREEN` by the still-image path.
* Vision contributes slate subtype naming, a macroblocking suspect, and an
  evidence note on an unseen bright operator card. It does not detect a
  temporal freeze from one still and misreads dark navy / near-black content
  as black. See [`docs/DETERMINISTIC_AND_FUSION.md`](docs/DETERMINISTIC_AND_FUSION.md).

### Three-model 8 GiB gate: FAIL

| Run | Free RAM minimum | Result |
|---|---|---|
| **Four-player run**: Qwen4 + vision + RCA + 16-case screen + 2 RCA requests + four 1080p decodes | **1,497 MiB (1.46 GiB)** | **FAIL** |
| Lighter run: Qwen4 + vision + RCA + 16-case screen + 2 RCA requests | **5,782 MiB (5.65 GiB)** | **FAIL** |

The four-player run paged at up to 37,776 pages/s and degraded Qwen4 latency,
but Qwen4 stayed healthy: 4/4 requests OK, p50 18.13 s / max 22.88 s for 200
tokens, same model id, no restart. The lighter run had Qwen4 4/4 OK at p50
9.48 s / max 13.50 s. Full details and the exact test shape are in
[`docs/CONCURRENCY_AND_RAM.md`](docs/CONCURRENCY_AND_RAM.md).

**Qualification:** pair-only functional qualification, not three-model
qualification. The 8 GiB requirement was not lowered. A destination machine
must run the pair without Qwen4, or meet the full gate with all three models,
before deployment.

### Nanbeige RCA: schema-valid, not proven accurate

Six RCA cases produced **6/6 schema-valid** answers, **0** policy violations,
**0** invalid/abstain, with two proven findings and two suspected causes per
case. Latency: RCA p50 25.85 s / p90 26.70 s / max 29.98 s; end-to-end p50
28.38 s / max 32.95 s. The proven findings trace to measured fields; the
suspected causes are unverified. **Schema validity does not establish
troubleshooting accuracy**, and this benchmark does not claim it. See
[`docs/RCA_NANBEIGE.md`](docs/RCA_NANBEIGE.md).

## What was measured

### 36-case screen

32 clips and 4 stills covering `OK`, `BLACK_SCREEN`, `FROZEN`, `DISTORTION`,
`SLATE_UNAVAILABLE`, `SLATE_DISCONTINUED`, `LOW_BITRATE` and `AV_DESYNC`.
Labels were frozen before the model runs; the independent frame audit is
reported separately and is **not** substituted for the pre-registered labels.
The strict result uses the frozen labels. A frame-derived heuristic scored
33/36, but it is an explanatory oracle built from the same frame metrics, not
independent ground truth; it is disclosed in
[`docs/METHOD.md#frame-audit`](docs/METHOD.md#frame-audit) and is not the
headline accuracy.

### Corrected one-frame prompt

The old system prompt always said the model received four JPEG frames, even
when one frame was sampled. v6.4 states the actual count and forbids claiming
temporal motion or a freeze from a single still. `test_prompt_frames.py`
locks one-frame and four-frame wording (8/8).

### Targeted synthetic cases (sanitized, self-generated)

Seven synthetic cases isolate the AI boundary: bright unavailable card, navy
discontinued card, pure black, near-black night scene with a lamp, black frame
with a station logo, baked macroblocking, and a 2 s freeze in a 4 s window.
They contain no private channel data. Results: the AI named the bright
unavailable card and flagged the macroblocking; it called the navy card, the
night scene and the logo frame black; it could not prove the freeze from one
still. The deterministic layer missed both slate cards and the macroblocking.
See [`docs/DETERMINISTIC_AND_FUSION.md`](docs/DETERMINISTIC_AND_FUSION.md) and
[`evidence/targeted_7.csv`](evidence/targeted_7.csv).

## Hardware, exact variants and hashes

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `Qwen3-VL-2B-Instruct-UD-Q3_K_XL.gguf` | 968,900,288 | `2403e3d47221789de5da907485db04b6076aaabbd55ce690e79bf1d0772532b0` |
| `Qwen3-VL-2B-Instruct-UD-Q4_K_XL.gguf` | 1,129,709,248 | `e5a6163efa0760ccf173d10d933d8ddc73f4c892f3b39ec5f281c999a1c9c8be` |
| `mmproj-F16.gguf` | 819,395,232 | `cd5a851d3928697fa1bd76d459d2cc409b6cf40c9d9682b2f5c8e7c6a9f9630f` |
| `Nanbeige4.3-3B-Q4_K_M.gguf` | 2,793,675,360 | `13e6af49c47760a4f05cb438ca6d0828ff351f937e9f3fd78ae87a54b23c67d8` |
| v6.4 monitor `monitor.py` | — | `BE781ED134F3446692F7AF51354687E34BFFC37D9277FFAA73CC38933EACE487` |
| v6.3 monitor `monitor.py` | — | `81BBD870D2B45A320F21756520350F76359CF76CBCE2388B170BE6F042E6BB4A` |

Exact runtime profile (config B): `-ngl 0`, `-fa on`, `-ctk f16`, `-ctv f16`,
`-lm mmap`, context 4096, `-np 1`, 8 threads, `mmproj_offload false`.
RCA profile: context 4096, `-np 1`, 6 threads, `--reasoning-budget 0`.
No weights are redistributed in this repository; only hashes and settings are
published. Licences and upstream sources are in
[`LICENSE_AND_ATTRIBUTION.md`](LICENSE_AND_ATTRIBUTION.md).

## Reproduce

The self-contained helpers are in [`scripts/`](scripts/):

```powershell
# 1. Generate the seven sanitized targeted fixtures (needs FFmpeg on PATH).
python scripts/make_targeted_cases.py --out .\fixtures\targeted

# 2. Run the four concurrent Qwen4 requests (200 tokens each).
python scripts/measure_qwen4.py --n 4 --out evidence/qwen4_under_load.json

# 3. Inspect or run the four-player concurrency harness (paths are parameters).
powershell -File scripts/four_player_concurrency.ps1 -Root <bench-root> -Ffmpeg <ffmpeg.exe>

# 4. Recompute the frame audit from cached frames, if the private corpus is present.
python scripts/audit_frames.py --frames <private-frame-dir> --cases <cases.csv> --out evidence/audit_36_metrics.csv

# 5. Verify this published tree against RELEASE_MANIFEST.json.
python scripts/verify_release.py .
```

The full 36-case screen and replay suites need the private recordings that
are deliberately not published. The exact commands and the required private
inputs are listed in [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md).

## What this release does not claim

* It does **not** claim Q3 is universally better than Q4. They tie at four
  frames; the corrected one-frame Q3 result is 28/36; Q4's one-frame run was
  also 28/36, with one invalid and one abstained reply.
* It does **not** claim AI produced the 100 % alarm score. The final monitor
  pipeline, with deterministic alarm ownership, made the correct alarm
  decision on all 36 cases. AI did not raise or clear an alarm alone.
* It does **not** claim three-model qualification. The minimum free RAM was
  5.65 GiB in the lighter run and 1.46 GiB with four players, both below
  8 GiB.
* It does **not** claim Nanbeige troubleshooting accuracy. The six answers
  were schema-valid and policy-clean; their suspected causes were not
  independently verified.
* It does **not** claim the 33/36 frame-derived audit is independent ground
  truth. It is an explanatory heuristic; the strict pre-registered score is
  28/36.

## Release and provenance

* Benchmark tag: `v1.10.0`.
* Previous published tag: `v1.9.0`, commit
  `d2410f675b86e3ea3f477e83099b77583ef39136`; preserved unchanged.
* v6.4 package ZIP: hash in [`evidence/release_hashes.json`](evidence/release_hashes.json).
* v6.3 ZIP (reference/rollback): `9946a4dd15a3eeda0fb3b8f1fce12e01ad5076bb1338846ccfd4d7dcc413be2f`.
* v6.2 rollback ZIP: `5453abd039329c79745684659a3021b9ea1e9b272975d372947869d1f606440a`.
* No production deployment, no model switch, and no Qwen4 restart occurred.

All published fixtures and evidence are sanitized: no private IPTV addresses,
channel inventories, recordings, credentials, or internal telecom information
are included.
