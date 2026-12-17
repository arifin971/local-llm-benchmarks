# Accuracy, latency and memory — Q4 vs Q3

All runs used the same CPU-only profile: `-ngl 0`, `-fa on`, `-ctk f16`,
`-ctv f16`, `-lm mmap`, context 4096, one slot. The projector is the same
FP16 file in both candidates. Qwen4 was resident on the GPU and was not part
of the vision request path.

## Accuracy

| Measure | Q4 (A) | Q3 (B) |
|---|---|---|
| 4 frames, pre-registered | 29/36 (80.6 %) | 29/36 (80.6 %) |
| 4 frames, invalid / abstain | 1 / 1 | 0 / 0 |
| 1 frame, old prompt | 28/36 (77.8 %) | 29/36 (80.6 %) |
| 1 frame, old prompt, invalid / abstain | 1 / 1 | 0 / 0 |
| 1 frame, corrected prompt | not rerun | 28/36 (77.8 %) |
| 1 frame, corrected, invalid / abstain | — | 0 / 0 |

Q3 is **not** a universal accuracy upgrade:

* At the pre-registered four-frame setting the two tie.
* At one frame with the old prompt Q3 scores one case higher.
* After the frame-count prompt correction Q3 scores 28/36.
* Q4's one-frame 28/36 was measured before the correction, so it is not a
  like-for-like corrected-prompt result.

The defensible statement is: Q3 is smaller and faster, with no invalid or
abstained replies, and its accuracy is statistically indistinguishable from
Q4 on this 36-case set. It is not "more accurate" in general.

### Where the per-class differences are

Q4 at one frame names all seven slate cards (`SLATE_UNAVAILABLE` 4/4,
`SLATE_DISCONTINUED` 3/3), while Q3 names five of seven. Q3 is better on
`DISTORTION` (3/4 vs 2/4) and on `OK` (16/16 vs 15/16). Both are 0/5 on
`FROZEN` because a still cannot prove a freeze. Full per-class counts are in
[`METHOD.md`](METHOD.md#per-class-corrected-one-frame-q3).

## Latency

| Run | p50 | p90 | max |
|---|---:|---:|---:|
| Q4, 1 frame | 2,945 ms | 3,841 ms | 7,966 ms |
| Q3, 1 frame, old prompt | 2,759 ms | 3,729 ms | 4,326 ms |
| Q3, 1 frame, corrected | **2,563 ms** | **3,251 ms** | **3,955 ms** |
| Q4, 4 frames | 4,035 ms | 5,143 ms | 9,731 ms |
| Q3, 4 frames | 3,903 ms | 4,847 ms | 5,306 ms |

The corrected one-frame Q3 p50 is about 13 % lower than Q4's one-frame p50.
The four-frame Q3 p50 is about 3 % lower than Q4's. These are single-host
measurements, not a general latency claim.

## Memory

The number below is the `llama-server` working set after ten varied image
shapes, relative to the first request. The one-frame path is flat; the
four-frame path grows because the vision graph retains one graph per image
shape.

| Run | First request | After ten varied cases | Growth |
|---|---:|---:|---:|
| Q3, 1 frame | 2,069.6 MB | 2,087.0 MB | **+17.4 MB** |
| Q3, 4 frames | 2,094.1 MB | 4,011.5 MB | +1,917.4 MB |
| Q4, 4 frames | 2,217.4 MB | 4,166.2 MB | +1,948.8 MB |
| Q4, 1 frame | not measured | not measured | — |

This is why the shipped package uses one frame. It gives up one strict case
relative to the four-frame Q3 result and saves roughly 1.9 GB of retained
working set under a varying image load.

## What is not claimed

* No statistical significance test is claimed; 36 cases is a small screen.
* No accuracy result is extrapolated to other IPTV networks, codecs or
  lighting conditions.
* The 33/36 frame-derived audit is not substituted for the strict 28/36
  result. The audit is an explanatory heuristic, not independent truth.
