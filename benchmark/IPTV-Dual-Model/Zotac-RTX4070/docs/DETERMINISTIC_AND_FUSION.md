# Deterministic layer, fusion policy and targeted cases

## The 36-case deterministic result

* Defect alarms: **28/28**.
* False alarms on the 8 normal-picture clips: **0**.
* Final pipeline alarm decision: **36/36** correct (28 defects + 8 normal).
* Final class: **34/36** exact.

The 36/36 alarm result belongs to the monitor pipeline, with the
deterministic layer owning alarm decisions. It is **not** an AI-alone score.
The vision model may raise a `suspect` when it sees a defect on a monitor-OK
sample, and it may add a note, but it cannot raise or clear an alarm by
itself.

The two final-class misses are still slate cards classified `BLACK_SCREEN`:
a bright 134-mean card and a navy 21-mean card. Both are still images, so the
still-image path uses the vision verdict; the detector's video path has no
frame stream to classify.

## v6.3 deterministic fixes, proven on targeted fixtures

| Fixture | v6.2 | v6.3 | Why it matters |
|---|---|---|---|
| `tv_silent` | `ok`, no silence metric | `no_audio`, `audio_silence_coverage=1.0` | TV audio that exists but is dead air is now detected |
| `late_audio` | `av_desync`, drift 2,179 ms | `ok`, no false alarm | A late tune-in that reaches the end of the window is not a desync |
| `freeze_50` | freeze coverage 1.0 | freeze coverage 0.508 | Frame count is derived from measured fps, so 50 fps covers half the window, not all of it |
| `freeze_12_5` | coverage 0.531 | coverage 0.531 | The 12.5 fps path was already correct and stays correct |
| `tv_normal` | `ok` | `ok` | No regression on normal audio/video |

The regression suite is `test_v63_defects.py` (28/28). The probes are in
[`evidence/deterministic_fixes.json`](evidence/deterministic_fixes.json).

## Fusion policy

| Deterministic verdict | Picture verdict | Result |
|---|---|---|
| `LOW_BITRATE` | slate card, confidence >= 0.70 | upgrade to `SLATE` |
| `SLATE` | another slate subtype | note only, alarm unchanged |
| `OK` | black / frozen / distortion, confidence >= 0.80 | `suspect`, request a second sample |
| `FROZEN` | `OK` | `confirm_frozen`, alarm held |
| `BLACK_SCREEN` / `DISTORTION` | `OK`, confidence >= 0.75 | `dispute`, alarm held |
| anything else | anything else | deterministic verdict unchanged |

The policy is deliberately conservative: one still cannot overturn a
temporal freeze, and a vision `OK` cannot clear a black or distortion alarm.
The AI is an evidential sensor, not an alarm source.

## Targeted synthetic cases

Seven self-generated, sanitized cases isolate the boundary. They are encoded
CBR at 2.5 Mbps so the monitor's 500 kbps low-bitrate rule does not mask the
picture verdict. No private channel data is used.

| Case | Expected | Deterministic | Q3 one frame | Final |
|---|---|---|---|---|
| Bright unavailable card | `SLATE_UNAVAILABLE` | `FROZEN` | `SLATE_UNAVAILABLE` | `FROZEN` |
| Navy discontinued card | `SLATE_DISCONTINUED` | `FROZEN` | `BLACK_SCREEN` | `FROZEN` |
| Pure black | `BLACK_SCREEN` | `BLACK_SCREEN` | `BLACK_SCREEN` | `BLACK_SCREEN` |
| Near-black night + lamp | `OK` | `BLACK_SCREEN` | `BLACK_SCREEN` | `BLACK_SCREEN` |
| Black + station logo | `OK` | `BLACK_SCREEN` | `BLACK_SCREEN` | `BLACK_SCREEN` |
| Baked macroblocking | `DISTORTION` | `OK` | `DISTORTION` | `DISTORTION` (suspect) |
| 2 s freeze in 4 s | `FROZEN` | `FROZEN` | `DISTORTION` | `FROZEN` |

Summary: deterministic exact 2/7; AI exact 3/6 static cases; fusion exact
3/7. The AI adds the bright-card subtype and the macroblocking suspect, but
it fails on the dark navy card and the two near-black scenes, and it cannot
prove the freeze from one still. The fusion policy correctly refuses to let
the still overturn `FROZEN`.

## What the AI adds, and what it does not

* Adds: slate subtype naming on live clips; a `suspect` for baked
  macroblocking the decoder reports as `OK`; an evidence note on an unseen
  bright operator card.
* Does not add: freeze detection; reliable dark-scene discrimination;
  alarm authority; replacement of deterministic telemetry.
