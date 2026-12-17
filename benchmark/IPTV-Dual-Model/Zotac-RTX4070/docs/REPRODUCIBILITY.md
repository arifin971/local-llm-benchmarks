# Reproducibility

## What is reproducible from this repository

* The seven synthetic targeted fixtures can be generated locally with
  `scripts/make_targeted_cases.py`. They contain no private data.
* The four concurrent Qwen4 requests can be replayed with
  `scripts/measure_qwen4.py` against any OpenAI-compatible local endpoint.
* The four-player resource probe can be replayed with
  `scripts/four_player_concurrency.ps1` using four local 1080p clips.
* The published accuracy, latency, memory and RCA evidence can be inspected
  in `evidence/`; `scripts/verify_release.py` checks every file hash and
  rejects private markers.

## What is not reproducible from this repository

The 36-case screen, the 60-case replay suite and the RCA source clips use
private IPTV recordings. They are deliberately not published: they contain
channel names, multicast addresses and programme content. The scripts that
need them are documented here but skipped without the private corpus.

The strict labels, one-frame and four-frame result CSVs, and the frame-audit
metrics are published in sanitized form. The private recordings are not
needed to audit the arithmetic; they are needed to rerun the models.

## Exact commands used on the benchmark host

```powershell
# Runtime profiles
# vision: -ngl 0 -fa on -ctk f16 -ctv f16 -lm mmap -c 4096 -np 1 -t 8
# RCA:    -ngl 0 -fa on -ctk f16 -ctv f16 -lm mmap -c 4096 -np 1 -t 6
#         --reasoning-budget 0

# 36-case screen, one frame, Q3
python harness\run_vision.py --cases ..\dataset\SCREEN40.csv `
  --det ..\results\det_screen40_v63.csv --config ..\config\pipeline_2b_b.json `
  --split all --workers 1 --frames 1 --out ..\results\screen40_b_1frame_corrected.csv

# Four concurrent Qwen4 requests
python work\fixtures\qwen_load.py --n 4 --out results\qwen_under_load4.json

# Four-player concurrency probe
powershell -File work\fixtures\concurrency4.ps1
```

The published scripts replace the private harness calls with parameterized
helpers. The four-player probe uses `\Memory\Available MBytes` for free RAM,
`Committed Bytes` and `Commit Limit` for commit, `Pages/sec` for paging,
`Processor(_Total)\% Processor Time` for CPU, and `nvidia-smi` for GPU
memory/utilization/temperature.

## Runtime and weights

| Component | Exact variant |
|---|---|
| Vision | Qwen3-VL-2B-Instruct UD-Q3_K_XL (B); UD-Q4_K_XL (A) |
| Projector | `mmproj-F16.gguf` |
| RCA | Nanbeige4.3-3B Q4_K_M |
| llama.cpp | build 13171, commit `88405c1af`, Windows x86_64 |
| Python | 3.11.9 |
| FFmpeg | 8.0.1 essentials build (gyan.dev) |
| Host | Windows 11 Pro 10.0.22631, i7-13700, 31.74 GiB, RTX 4070 12,282 MiB, driver 610.88 |

Weights are not redistributed. Verify their SHA-256 against
`RELEASE_MANIFEST.json` before use. A destination host must run its own
pair-only qualification; this repository cannot certify a machine it did not
test.
