# Method — 36-case screen, strict labels, and the frame audit

## Corpus

The screen contains **36 cases**: 32 clips and 4 still images. The frozen
labels cover the picture classes `OK`, `BLACK_SCREEN`, `FROZEN`,
`DISTORTION`, `SLATE_UNAVAILABLE` and `SLATE_DISCONTINUED`, plus the
transport classes `LOW_BITRATE` and `AV_DESYNC`. There are 28 defect cases
and 8 normal-picture cases.

Labels were frozen before the model runs. The captures are private and are
not published. Case identifiers are opaque hashes; no channel name or address
appears in this repository.

## Scoring rules

Two different labels are used and must not be conflated:

* `expected_visual` is the picture class. This is the strict accuracy target
  for the vision model.
* `expected_pipeline` is the final monitor class, including transport faults
  such as `LOW_BITRATE` and `AV_DESYNC`. The deterministic layer and the
  fusion policy are scored against this target.

An alarm is "correct" when a defect (`expected_pipeline != OK`) produces a
non-`OK` final class, and a normal case (`expected_pipeline == OK`) stays
`OK`. A model's class is exact only when it equals `expected_visual` (vision)
or `expected_pipeline` (pipeline).

## Accuracy results

| Run | Q4 (A) | Q3 (B) |
|---|---|---|
| 4 frames, pre-registered | 29/36 (80.6 %) | 29/36 (80.6 %) |
| 1 frame, old prompt | 28/36 (77.8 %), 1 invalid, 1 abstain | 29/36 (80.6 %), 0 invalid, 0 abstain |
| 1 frame, corrected prompt | not rerun | **28/36 (77.8 %)**, 0 invalid, 0 abstain |

### Per-class (corrected one-frame Q3)

| Expected | Q3 corrected 1 frame | Q4 1 frame | Q3 4 frames | Q4 4 frames |
|---|---:|---:|---:|---:|
| `BLACK_SCREEN` | 4/4 | 4/4 | 4/4 | 4/4 |
| `DISTORTION` | 3/4 | 2/4 | 4/4 | 3/4 |
| `FROZEN` | 0/5 | 0/5 | 0/5 | 0/5 |
| `OK` | 16/16 | 15/16 | 14/16 | 15/16 |
| `SLATE_DISCONTINUED` | 2/3 | 3/3 | 3/3 | 3/3 |
| `SLATE_UNAVAILABLE` | 3/4 | 4/4 | 4/4 | 4/4 |

Q4's one-frame advantage on slate subtypes is offset by one normal-picture
miss and two distortion misses. Q4 also produced one invalid and one
abstained reply at one frame. Neither quantization dominates the other.

### The eight corrected one-frame Q3 misses

* Five injected `FROZEN` clips. A freeze is a temporal state; one still
  cannot prove it, and the prompt explicitly forbids the claim.
* Two still slate cards called `BLACK_SCREEN` (a bright 134-mean card and a
  navy 21-mean card). These are genuine picture misses.
* One `inject-distortion` clip called `BLACK_SCREEN`. The decoded frame is
  uniformly black; the label records the injection, not a visible artifact.

On the 30 cases with a static visual class, the model is 28/30 (93.3 %).
Freeze is outside its one-frame scope.

## Frame audit

<a id="frame-audit"></a>

An independent audit decoded the cached frames and measured luma, dark
fraction, border uniformity, blockiness and inter-frame difference. It did
not call a model and did not read the model verdict while measuring. It
reported:

* Strict match to the frozen labels: **28/36** (77.8 %).
* Frame-derived match: **33/36** (91.7 %).
* Frame-derived errors: one distortion injection whose decoded frame is
  black, and the two still slate cards.

The 33/36 figure is **not** independent ground truth. It is an explanatory
heuristic that uses the same frame metrics to reconstruct what a single frame
can show. In particular, it treats a black decoded distortion injection as
`BLACK_SCREEN`, which explains the model's behavior but does not make the
injection label wrong. The strict pre-registered 28/36 remains the headline.

The audit's temporal counts (4 cached frames per case) were 13 `STATIC`,
5 `MIXED`, 14 `MOTION` and 4 `UNKNOWN`. `FROZEN` is never assigned from a
single frame.

## Prompt correction and why two one-frame numbers exist

The original system prompt hard-coded "you receive 4 JPEG frames" even when
the harness sent one image. The model could therefore claim motion or a
freeze from a still. In v6.4:

* `picture_messages()` states the actual frame count.
* A one-frame request explicitly says the still cannot prove motion or a
  freeze.
* `test_prompt_frames.py` asserts the one-frame and four-frame wording
  (8/8).

Q3's **old-prompt** one-frame run scored 29/36. After the correction it
scored 28/36: one case moved because the model no longer inferred a temporal
state. Q4's one-frame run was made before the correction, so its 28/36 is an
old-prompt result. The clean comparison of quantizations is the
pre-registered four-frame run, where both scored 29/36.

## What the screen can and cannot establish

It can establish that the pair is fast enough for a one-frame CPU sample, that
it names most slate subtypes and some baked artifacts, and that it does not
overturn correct deterministic alarms. It cannot establish universal
superiority of Q3 over Q4, troubleshooting accuracy, or three-model RAM
compliance. Those claims are explicitly out of scope.
