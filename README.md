# local-llm-benchmarks

Local LLM benchmark evidence, sealed configurations and reproducible deployment guides.

## Qwen4-35B-A3B on RTX 4070 (Zotac)

See benchmark/Qwen4-35B-A3B/Zotac-RTX4070/ for the Qwen4-35B-A3B documentation. v1.11.0 publishes the live Fable IQ4_XS PolyStrata MTP8 192K configuration and 2026-12-18 closeout evidence: matched-carrier median 109.69 tok/s vs GSQ 34.18 tok/s, corrected historical 19/20 raw and 20/20 assisted with fresh v2 4/4, NInfer rejection (17.5-18.9 tok/s), three-model resource consumption (8 GiB gate FAIL; 1,497 MiB four-player / 5,782 MiB lighter), and retained-history qualification **HOLD** (900 s >=180K gate incomplete). Claude Code local connectivity verified. Qualification is HOLD, not PASS. The earlier v1.9.0 Fable recommendation, v1.10.0 IPTV release and v1.0.0-v1.8.0 GSQ releases are preserved unchanged.

## IPTV dual-model on RTX 4070 (Zotac)

See benchmark/IPTV-Dual-Model/Zotac-RTX4070/ for the corrected v1.10.0 IPTV monitor and Qwen3-VL-2B + Nanbeige4.3-3B evaluation: 36-case strict screen (28/36 corrected one-frame Q3; 29/36 pre-registered four-frame), deterministic/fusion evidence, Nanbeige schema-validity-only RCA result, exact variants and hashes, and the failed 8 GiB three-model gate (1,497 MiB free with four players). Pair-only functional qualification; no production deployment.


