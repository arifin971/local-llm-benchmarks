# R9 corrective: HTTP 529 context-overflow fit and token accounting (2026-12-21)

Additive corrective documentation. Previous R6/R6.1/R7/R8 docs and evidence are preserved
as published. No model, quantization, production engine configuration, or benchmarking
change was made.

## Symptom

An existing Dell Inkling Claude Code session failed with repeated
`API Error: 529 U71 Fusion: local Inkling upstream failed (no external fallback)`.

## Correlated failure

Across the local gateway, production shim, and Basalt engine (captured before the fix):

- Session request: `max_tokens=32768`, prompt size ~607 KB.
- Engine token count: prompt `206061` tokens.
- Engine limit: `prompt + max_tokens + 8 framing = 237568`.
- Engine response: HTTP 400 `invalid_request_error`, maximum allowed `max_tokens=31499`.
- Shim: forwarded the real HTTP 400 byte-for-byte.
- Gateway: replaced every Inkling upstream failure with HTTP 529 `overloaded_error`, so the
  Claude Code client retried the unchanged oversized request repeatedly.

## Root causes

1. No pre-inference context fit: the gateway forwarded Claude Code's `max_tokens=32768`
   even when the prompt left less room in the fixed `237568` context.
2. Error masking: upstream 4xx `invalid_request_error` was rewritten to retryable
   `overloaded_error` (529).
3. Token accounting loss: gateway response shaping dropped `cache_read_input_tokens`
   (and any `cache_creation_input_tokens`), so clients saw only uncached input tokens.
4. Approximate token counting: gateway `/count_tokens` returned `request_bytes // 4`
   instead of the engine tokenizer count.
5. Timeout mismatch: shim upstream timeout was 900 s while gateway timeout was 1800 s.

## Corrective changes

- Gateway **v10.4-inkling-context-fit**:
  - Exact engine `/v1/messages/count_tokens` preflight.
  - Fits `max_tokens = min(requested, 237568 - prompt_tokens - 8)` before inference,
    preserving 32,768 output whenever room allows; no retry, fallback, reset, or prompt
    truncation.
  - Returns HTTP 400 `invalid_request_error` when the prompt itself exceeds context.
  - Forwards `/count_tokens` to the engine for Inkling.
  - Preserves upstream 4xx status/type/message; 5xx/timeouts retain actual status detail
    (timeout -> 529 only as a real retryable transport failure).
  - Preserves `cache_read_input_tokens` and `cache_creation_input_tokens` in JSON and SSE.
- Production shim **inkling-shim/2.1**:
  - Same exact count/fit preflight on `/v1/messages`, applying to every caller including
    direct `127.0.0.1:18180` reverse-bridge clients (Zotac path).
  - Normalizes non-streaming `/v1/messages` usage to include both `cache_read_input_tokens`
    and `cache_creation_input_tokens` (0 when absent).
  - Upstream timeout aligned to 1800 s.
- Production engine (`basalt serve`, 237568 context, reasoning-effort=max) was **not
  restarted or reconfigured**.

## Integration acceptance evidence (sanitized)

- Existing failing Dell session (continued through the real dedicated launcher/profile):
  - Before: upstream 400 / client 529.
  - After: HTTP 200, result `FINAL_ACCEPT_OK`, `is_error=false`, prompt `232426` tokens,
    fitted output cap `5134`, elapsed 156.3 s, no 529.
  - Original failing-session backup SHA-256 preserved unchanged
    (`1a1c08b2cd01c81071f8038b3ae45fea175aef3c390ec2466d836884695fa261`).
- Context-fit (request `max_tokens=999999` succeeded via clamp):
  - Dell shim `8080` direct: HTTP 200; first usage input 39 / cache_read 0 /
    cache_creation 0; repeat input 1 + cache_read 38 = total 39 (output 90).
  - Razer bridge `18180` (the endpoint Zotac's reverse-forward targets): HTTP 200; first
    input 38 / cache_read 0 / cache_creation 0; repeat input 1 + cache_read 37 = total 38.
  - Razer gateway `18790/inkling`: HTTP 200; first input 35 / cache_read 0 /
    cache_creation 0; repeat input 1 + cache_read 34 = total 35.
  - Zotac direct loopback `18180` (reverse forward -> Razer `18180` -> Dell shim `8080`,
    coming online during the final run): HTTP 200 with `max_tokens=999999` fitted; first
    usage input 41 / cache_read 0 / cache_creation 0 (text `ZOTAC_FIT_OK`); repeat input 1
    + cache_read 40 = total 41 (output 92); over-context prompt returned HTTP 400 directly
    through the same `18180` path.
- Cache-creation tokens: the local engine uses KV reuse only and emits no cache-write
  metering, so `cache_creation_input_tokens` is 0 in live responses. Synthetic regression
  confirmed input 7 / output 3 / cache_read 100 / cache_creation 321 is preserved intact in
  JSON and both SSE usage events.
- Concurrency: 4 simultaneous requests (2 via gateway `18790`, 2 via shim `8080`) all
  returned HTTP 200 in 5.29 s total, usage included both cache fields, no 529.
- Error/timeout handling: over-context non-stream returns HTTP 400
  `invalid_request_error`; streaming returns SSE error type `invalid_request_error`;
  malformed JSON returns HTTP 400; timeout exception maps to 529 `overloaded_error` with
  `TimeoutError` detail; gateway and shim timeouts are both 1800 s.
- Preservation: production engine process unchanged; other provider menus/configs,
  permission settings, session history backup, bridges, and rollback assets preserved.

Structured regression evidence: `results/r9_corrective_529_regression.json`.
