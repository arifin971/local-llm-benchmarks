# Concurrency and the 8 GiB gate

## Gate definition

The requirement is **8 GiB (8,192 MiB) of free physical RAM** with all three
models resident: Qwen4 on the GPU plus the Qwen3-VL-2B vision server and the
Nanbeige RCA server on the CPU. The gate is not the monitor's older 2.5 GB
floor and not the 6 GB owner target. It was not lowered for this release.

**Result: FAIL.** The lowest measured free RAM was 1,497 MiB in the requested
four-player run and 5,782 MiB in an earlier lighter run. Both are below
8,192 MiB.

## Requested four-player run

Shape of the test:

* 16-case vision screen, one worker, one frame per case.
* Two RCA cases through Nanbeige.
* Four concurrent Qwen4 requests, 200 completion tokens each.
* Four simultaneous real-time 1080p H.264 decodes, looped for 150 s (headless
  playback; no private channel content is published).
* 73 one-second samples of free RAM, commit, paging, CPU and GPU.

| Measure | Value |
|---|---|
| Samples | 73 |
| Free RAM minimum | **1,497 MiB (1.46 GiB)** |
| Free RAM p50 | 3,737 MiB |
| Free RAM before / after | 7,332 / 4,321 MiB |
| Commit maximum | 48,061 MiB of 59,204 MiB limit |
| Paging maximum | 37,776 pages/s |
| CPU p50 / max | 19 % / 88 % |
| GPU used / util / temp | 11,800 MiB / 100 % / 65 C (Qwen4) |
| `llama-server` working set, both pair models | 7,074 MiB |
| Qwen4 host working set (`strata.exe`) | 9,659 MiB |
| Qwen4 requests | **4/4 OK**, p50 18,126 ms, max 22,885 ms, 50.0 tok/s p50 |
| Vision under contention | **16/16 alarm exact**, 0 errors, p50 3,931 ms, max 13,026 ms |
| RCA under contention | **2/2 schema-valid**, 0 violations, p50 32.3 s, max 53.9 s |

The machine paged heavily. Qwen4 latency roughly doubled compared with the
lighter run, but it did not error or restart. After the test, PID 40792 and its
`strata.exe` child were still alive, and
`http://127.0.0.1:8080/v1/models` returned
`qwen4-35b-a3b-gsq-rco-iq3_xxs`.

## Earlier lighter run

Shape: 16-case vision screen, one worker, four Qwen4 requests and two RCA
cases; no separate player decodes. 47 samples.

| Measure | Value |
|---|---|
| Free RAM minimum | **5,782 MiB (5.65 GiB)** |
| Free RAM p50 | 5,986 MiB |
| Free RAM before / after | 6,859 / 6,116 MiB |
| Commit maximum | 49,059 MiB of 59,204 MiB limit |
| Paging maximum | 1,894 pages/s |
| CPU p50 / max | 49 % / 91 % |
| GPU used / util / temp | 11,868 MiB / 100 % / 54 C |
| `llama-server` working set | 5,702 MiB |
| Qwen4 requests | **4/4 OK**, p50 9,482 ms, max 13,495 ms, 64.2 tok/s p50 |
| Vision under contention | **16/16 alarm exact**, 0 errors, p50 4,076 ms, max 13,360 ms |
| RCA under contention | **2/2 schema-valid**, 0 violations, p50 28.8 s, max 52.7 s |

This run is the source of the 5.65 GiB figure quoted in the release notes.
It is a failed gate, not a marginal pass.

## Why both numbers are published

The four-player run is the requested realistic scenario. The lighter run is
kept because it isolates the three-model cost without four video decoders,
and because 5.65 GiB was the previously reported minimum. Reporting only the
more severe number would hide the fact that even the lighter configuration
failed. Reporting only 5.65 GiB would understate the four-player pressure.
Both are below the gate.

## Qualification status

* **Pair-only functional qualification:** the pair passed parser/policy
  12/12, v6.3 defects 28/28, zero-byte 2/2, frame-count prompt 8/8 and the
  private replay 60/60 on this host. This is functional qualification, not a
  three-model RAM qualification.
* **Three-model qualification:** **not achieved**. The 8 GiB gate failed.
* **Destination machine:** the pair must be qualified independently on the
  destination host, preferably with Qwen4 absent. If the destination is
  expected to run all three models simultaneously, it must meet the full
  8 GiB free-RAM gate before deployment. This benchmark cannot certify a
  destination it did not test.
* **Production:** no deployment or model switch was performed.

## Reproduce

The exact harness is `scripts/four_player_concurrency.ps1`. It takes the
benchmark root, FFmpeg path and four local 1080p clips as parameters. The
`measure_qwen4.py` helper reproduces the four concurrent Qwen4 requests.
Resource sampling uses Windows performance counters (`Available MBytes`,
`Committed Bytes`, `Pages/sec`, processor time) and `nvidia-smi`; free RAM is
`\Memory\Available MBytes`, reported in MiB.
