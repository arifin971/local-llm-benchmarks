# local-llm-benchmarks

Local LLM benchmark evidence, sealed configurations and reproducible deployment guides.

## Qwen4-35B-A3B on RTX 4070 (Zotac)

See benchmark/Qwen4-35B-A3B/Zotac-RTX4070/ for the sealed GSQ-RCO IQ3_XXS MTP2 release (v1.0.0): configuration, installation, benchmark methodology and results, experimental optimization notes, troubleshooting/rollback, and RAM-first Q3-vs-Q4 finalization. No model weights or engine binaries are redistributed; see LICENSE_AND_ATTRIBUTION.md in that folder.

## IPTV dual-model on RTX 4070 (Zotac)

See benchmark/IPTV-Dual-Model/Zotac-RTX4070/ for the corrected v1.10.0 IPTV monitor and Qwen3-VL-2B + Nanbeige4.3-3B evaluation: 36-case strict screen (28/36 corrected one-frame Q3; 29/36 pre-registered four-frame), deterministic/fusion evidence, Nanbeige schema-validity-only RCA result, exact variants and hashes, and the failed 8 GiB three-model gate (1,497 MiB free with four players). Pair-only functional qualification; no production deployment.


