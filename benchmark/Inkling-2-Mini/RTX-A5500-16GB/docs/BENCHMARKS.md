# Benchmarks and methodology

## Method

- Every graded request uses exactly 200,000 prompt tokens (or 180,000 for the
  screening tier), `reasoning_effort=max`, a 32,768-token generation budget and
  one slot.  The server context is 237,568, so no truncation or context shifting
  occurs.
- Decode is `completion_tokens / (wall − ttft)` for request-level numbers and the
  engine's `predicted_per_second` where the engine reports it.  Prompt prefill
  and cached TTFT are reported separately and never as decode.
- Accuracy is graded by task-specific validators.  A repair round is only valid
  if it does not contain the expected answer; the earlier "8/8 after repair"
  figure failed that test (see below).
- Thermals and RAM are sampled throughout; a run is void if another model is
  resident on the GPU.

## Accuracy, honestly stated

| Arm | Raw | Repaired | Note |
|---|---|---|---|
| Inkling 2 Mini IQ3_S + LoRA + ngram-mod | **5/8** | not counted | failed: D8, AC8, TA8 |
| Incumbent Qwen 3.8 IQ1_M at 262,144 | **4/8** | not run | failed: D8, AC8, FF8, TA8 |

The repaired 8/8 figure is withdrawn.  The repair prompt handed the model the
validator's assertion, including the expected value:

- `AssertionError: TOTAL got 0 want 22784` → repaired answer `TOTAL 22784`
- `AssertionError: CAUSE got RETRY_SEED_SCOPE` → repaired answer
  `CAUSE RETRY_SEED_MODE`

That is answer leakage.  The comparison was also asymmetric (only one arm was
repaired).  Raw 5/8 vs 4/8 is the only defensible statement.

Sustained in-window correctness over seven 200K requests was **4/7**
(SY8, C8, SQ8, FF8 pass; TA8, D8, AC8 fail), not 7/7.

## Speed

| Configuration | Context | Decode | Note |
|---|---|---|---|
| ngram-mod, sustained | 200K × 7 | **52.4 tok/s median** | 1,569.6 s, min RAM 33.17 GiB |
| ngram-mod, screen | 180K | 46.4 tok/s | single request, P2 text |
| ATX DSpark w2 | 180K | **51.3 tok/s** | +10.6 % vs ngram, acceptance 0.735 |
| ATX DSpark w4 | 180K | 47.7 tok/s | acceptance 0.557 |
| ATX DSpark w3 | 180K | 45.1 tok/s | acceptance 0.542 |
| ATX DSpark w7 | 180K | 45.7 tok/s | acceptance 0.398 |
| ATX DSpark w4 | 40K | 74.6 tok/s | acceptance 0.773, does not hold at depth |
| Incumbent Qwen 3.8 IQ1_M | 200K | 58.3 tok/s | request mean, different model |

### Why 70 tok/s at 200K is not reached here

At 180K, a DSpark round that verifies two drafts plus the target costs 48.1 ms
and yields 2.47 accepted tokens; verification alone is 39.5 ms.  The frozen
ngram arm runs at 46.4 tok/s.  Hitting 70 tok/s needs ≤ 14.3 ms per token on
average, i.e. roughly 25–30 % less work per verified token than this card can
do with all 128 experts resident in 16 GiB.  The only published 70+ tok/s at
long context for this model comes from a different class of hardware (see
"Cross-engine checks").

### Fixed KV budget explains the DSpark failure

With production flags alone, the drafter's KV was sized for the full 237,568
slot (≈2.1 GiB at f16) and the engine died at ~22K prompt tokens:

```
[KV-TIER] infeasible cutover: Stage 1 growth to 135 groups (+2.0 MiB)
          would breach VRAM cap (headroom 0.0 MiB); rejecting
llama_decode(ctx_dft) failed rc=1
```

The log also said the drafter's attention window was ignored
(`a windowed full-attention cache needs a plain KV cache; SJ-KVaRN is on`).
`--spec-dspark-window 32768 --no-spec-draft-sjkvarn` makes the window real, the
draft KV becomes a 32K q8_0 ring, and the engine stays at 14.9 GiB.

## Corrections to the earlier report

1. DFlash2 GPU codebooks were **+14.4 %** over the same engine with drafting
   off (35.0 vs 30.61 tok/s), not +5.5 %.  It is still ~30 % behind this
   configuration.
2. 249,088 was **allocated context capacity**, not the input under test; the
   input was 180,000 tokens.
3. The repaired 8/8 is invalid (answer leakage, asymmetric comparison).
4. Sustained correctness was **4/7**, not 7/7.
5. Verified historical acceleration is **≈0 %**; the only real gain is headroom
   (32,768 output tokens inside a real 200,000-token input).

## Cross-engine checks (documentation only, nothing installed)

- **NInfer-all** supports this exact GGUF family (GSQ-RCO IQ3_S) and reports
  1.7–1.9× llama.cpp decode on an RTX 3090 at 10K tokens; a Windows build for
  sm86 exists.  It was not executed here, so no number is claimed.
- **Atlas** runs Inkling 2 Mini with DFlash2 at 61 prose / 83 code tok/s on a
  GB10 and 43 tok/s on Strix Halo — neither is this GPU.  The engine does not
  target sm86.
- **llama.cpp DSpark on prose** is reported by NInfer's maintainers at 37.0
  tok/s against 57.3 without drafting on a greedy essay (133/850 drafts
  accepted).  Acceptance, not the artifact, is the limiting factor; our 0.557
  at 180K on telemetry text is consistent with that.
