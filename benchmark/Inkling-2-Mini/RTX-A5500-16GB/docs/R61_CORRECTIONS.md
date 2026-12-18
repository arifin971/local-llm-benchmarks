# R6.1 corrections to R6 statements (additive; R6 files preserved)

Two R6 statements are corrected here; the previous R6 docs in this directory are preserved
as published and should be read with these corrections.

## 1. LoRA provenance — unsupported claim corrected

R6 report §1 stated that the Basalt pack "carries the same adaptation baked into the
GSQ-RCO IQ3_S source GGUF". That provenance is **not independently established** and is
withdrawn as a claim.

What is supported by evidence:

- R5 production ran `llamAmpere 0.9.0.5` with a runtime adapter
  `Inkling-2-Mini-opencode-adapted-lora-F16.gguf` (26,752,000 bytes) via `--lora`.
- R6/R6.1 Basalt ran the `.basalt` pack converted from
  `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` (SHA-256 `8A351537...D62AA4CB`) with **no runtime
  LoRA/adapter**; the DSpark drafter is grafted from the official `mtp.safetensors`.
- What is demonstrated is **behavioural parity on the 8-task 200K suite**: 5/8 PASS with
  the identical pass set `C8,SQ8,SY8,FF8,CE8` and identical wrong answers `TA8,D8,AC8`,
  plus parity on sustained/targeted checks where comparable. The origin of the adaptation
  inside the source GGUF is not claimed.

## 2. Decoding acceleration is not total task completion time

The R6 acceleration figures — +70.0% matched engine-native decode (86.3 vs 50.77 tok/s),
+54.8% matched request-level decode (78.6 vs 50.77), +40.3% sustained request-level
(73.51 vs 52.4) — measure **decode throughput** (`tg` or `completion_tokens / (wall −
TTFT)`), not end-to-end task wall time.

Total task completion time includes cold prefill/TTFT (about 114–123 s for a 200K prompt on
Basalt; R5 first-request TTFT was about 244 s) and depends on output length, which differs
between runs of the same task. Example: live exact-200K C8 was 155.0 s wall for 3,274
output tokens (79.37 request-level tok/s, 1,758 prefill tok/s), while R5 C8 at 32K budget
ran 5,896 output tokens. Engine decode ratios therefore must not be quoted as
end-to-end speedups.
