# Inkling 2 Mini IQ3_S at 237,568 context on a 16 GiB laptop GPU

A sealed, reproducible single-GPU deployment of **Inkling 2 Mini** (looped
mixture-of-experts, 26.4B parameters / 3.4B active per token) on
**llamAmpere 0.9.0.5 (llama.cpp, CUDA 12)** with an **OpenCode LoRA** and
**ngram-mod** speculation, plus an optional **ATX DSpark** drafter that works at
full context once its KV window is capped.

This directory records what was measured on the qualification host, including
what did **not** work.  It is not a vendor claim and it is not a 70 tok/s claim.

> **No model weights and no engine binaries are included.**  Obtain the GGUF,
> the LoRA and the engine build from their distributors under their licences;
> see [LICENSE_AND_ATTRIBUTION.md](LICENSE_AND_ATTRIBUTION.md).

## Sealed configuration

| Property | Value |
|---|---|
| Model | Inkling 2 Mini, GSQ-RCO **IQ3_S** GGUF (SHA-256 pinned in `config/production.json`) |
| Adapter | OpenCode adapted LoRA, F16 GGUF, applied with `--lora` |
| Engine | llamAmpere 0.9.0.5, Windows x86_64, CUDA 12 |
| Context | **237,568** tokens, `--parallel 1` (200,000 input + 37,568 headroom) |
| KV cache | SJ-KVaRN **4/4** (engine default), flash attention on |
| Residency | **all 128 experts on the GPU**, no expert cache, no skipping |
| Effort | `--reasoning-effort max` (thinking on), 32,768-token output budget |
| Speculation | `--spec-type ngram-mod` |
| Public API | OpenAI-compatible on `127.0.0.1:8080`, model id `inkling-2-mini-iq3s-200k` |

Engine flags (paths abbreviated):

```
llama-server.exe -m <MODEL>.gguf --host 127.0.0.1 --port <ENGINE_PORT>
  -c 237568 --parallel 1 --jinja -ngl 99
  --lora <OPENCODE_LORA>.gguf --reasoning-effort max
  --spec-type ngram-mod --flash-attn on
  --alias inkling-2-mini-iq3s-200k
```

## Measured results

| Metric | Value | Conditions |
|---|---|---|
| Sustained decode | **52.4 tok/s median** | 7 requests × exactly 200,000 prompt tokens, one process, 1,569.6 s, max effort, 32,768 budget |
| Decode at 180K, ngram-mod | 46.4 tok/s | single request, 180,000-token prompt, 1,024-token budget |
| Decode at 180K, ATX DSpark width 2 | **51.3 tok/s** (+10.6 %) | same prompt; needs `--spec-dspark-window 32768 --no-spec-draft-sjkvarn`; single request |
| Decode at 40K, ATX DSpark width 4 | 74.6 tok/s | acceptance 0.773 — does **not** hold at 180K |
| Cold prefill | 800–890 tok/s | 180K–200K prompt, batch 2048 / ubatch 512 |
| Cached TTFT | 5.3–5.9 s | after 200K prompt, 320-token continuation |
| Raw accuracy | **5/8 vs 4/8** incumbent | same 8 tasks at 200K, max effort |
| Min available RAM | 33.2 GiB | 200K sustained window |
| Peak VRAM / temp | 13,534 MiB / 87 °C | 200K sustained; DSpark arms peak 14,900 MiB |

Decode means `completion_tokens / (wall − ttft)` or the engine's own
`predicted_per_second` where stated; cached TTFT is never reported as decode.

## What this deployment is honest about

- **The 70 tok/s at 200K target is not met.**  The best sustained number is
  52.4 tok/s.  DSpark's +10.6 % screen result reaches 51.3 tok/s at 180K, not 70.
- **"8/8 after one repair" from an earlier report is invalid.**  The repair
  prompt contained the validator's expected value (`want 22784`), and the
  incumbent was never repaired.  Only the raw 5/8 vs 4/8 comparison is used.
- **ngram-mod is workload-dependent**: −3 % on ordinary answers, up to 87 tok/s
  at 97.9 % acceptance on highly repetitive reasoning text.
- DSpark at full context needs its draft KV window capped on a 16 GiB card;
  without that the engine dies at ~22K prompt tokens with a KV-tier rejection.

See [docs/BENCHMARKS.md](docs/BENCHMARKS.md) for methodology and
[docs/OPERATIONS.md](docs/OPERATIONS.md) for the deployment contract.

## Reproduce

1. Place the model, LoRA and engine build under one directory (see
   [LICENSE_AND_ATTRIBUTION.md](LICENSE_AND_ATTRIBUTION.md)).
2. Start the engine with the flags above on a private port.
3. Start a fail-closed shim on 8080 that verifies the upstream model path,
   `n_ctx` and alias before it answers `loaded: true`; see
   [docs/OPERATIONS.md](docs/OPERATIONS.md#health-contract).  Raw
   `llama-server /health` returns only `{"status":"ok"}`, which client
   watchdogs reject.
4. Run the acceptance checks in [docs/OPERATIONS.md](docs/OPERATIONS.md#acceptance).

## Hardware used for qualification

- NVIDIA RTX A5500 Laptop GPU, 16,384 MiB, single GPU, Windows
- 64 GiB system RAM, NVMe storage
- Exclusive GPU use: one engine process, no second model resident
