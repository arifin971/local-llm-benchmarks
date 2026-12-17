# local-llm-benchmarks

Local LLM benchmark evidence, sealed configurations and reproducible deployment guides.

## Qwen4-35B-A3B on RTX 4070 (Zotac)

See benchmark/Qwen4-35B-A3B/Zotac-RTX4070/ for the sealed GSQ-RCO IQ3_XXS MTP2 release (v1.0.0): configuration, installation, benchmark methodology and results, experimental optimization notes, troubleshooting/rollback, and RAM-first Q3-vs-Q4 finalization. No model weights or engine binaries are redistributed; see LICENSE_AND_ATTRIBUTION.md in that folder.

## Inkling 2 Mini on RTX A5500 Laptop (16 GiB)

See benchmark/Inkling-2-Mini/RTX-A5500-16GB/ for a live, sealed deployment at 237,568 context (200K input + 32,768 output) on llamAmpere 0.9.0.5 with an OpenCode LoRA and ngram-mod, including the fail-closed health contract, lifecycle/rollback operations, sustained decode (52.4 tok/s median at 200K), the corrected accuracy comparison (raw 5/8 vs 4/8; the repaired 8/8 is withdrawn), and an ATX DSpark screen (51.3 tok/s at 180K) that does not reach the 70 tok/s target. No model weights or engine binaries are redistributed.

