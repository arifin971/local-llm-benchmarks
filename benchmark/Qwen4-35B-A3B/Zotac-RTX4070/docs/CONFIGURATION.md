# Configuration Reference (sealed baseline)

The sealed baseline is the configuration that produced the qualified results in
[BENCHMARKS.md](BENCHMARKS.md). Example values are in
[`config/gsq-iq3xxs-mtp2.example.json`](../config/gsq-iq3xxs-mtp2.example.json)
(placeholders must be replaced with local paths).

## Invariants (do not change without re-qualification)

| Setting | Sealed value | Notes |
|---|---|---|
| Drafter | MTP sidecar, `--spec 2` | `qwen4_mtp_mode=on`, `qwen4_mtp_spec=2`, `qwen4_mtp=<sidecar-dir>` |
| Spec-min-p | 0.5 (effective) | Forced by the native-pack template on this build; launch-arg overrides are ignored (see OPTIMIZATION) |
| Engram/PLE | Q8 PLE file | SHA-256 pinned below |
| KV cache | `q4_0` | |
| KV resident | 20480 | |
| Prefill chunk | 4096 | Larger chunks measured faster for prefill but are **experimental** (see OPTIMIZATION) |
| Max context | 224000 | Qualified at the 180K accepted tier within this server context |
| Effort / thinking | `high` / `on` | Config fields `effort`, `thinking` |
| Drafting (external) | `off` | No `--draft` flag in proven argv; DFlash2 was **unproven** (see Benchmarks) |
| Port | 8080 (profile override + config field) | Runtime binds the profile-store override |

## Environment

Sealed environment: `STRATA_SPEC_COST=1`, `STRATA_RAM_KEEP_GIB=12`
(`--conversation-cache-min-free-mib 12288` in effective argv).
Turing-specific flags from prior art (`STRATA_SM75_*`, `STRATA_BF16_TC`) are **not** used.

## Reference file hashes (qualification host, SHA-256)

| Artifact | SHA-256 |
|---|---|
| Native trunk GGUF (15,051,128,128 B) | `9D64929A3823271CF857EEAE5E2E237C706DBBDB3FA5D976AF8540BE27D0A23B` |
| Q8 PLE GGUF (21,760,487,616 B) | `537FAC733DD303202D4D13E517FD27EB0726B4E6452A45AE6540FA5DB067BA0E` |
| Expert profile (81,944 B) | `2D2B771DCF90D3A9D56B0EBB4180717EADE94ADBF4392308DFE90782040A292C` |
| MTP sidecar `dense.bin` | `CB512F573D974727A837FF88E91BC34069FE51882E778D8618A97375DEA05BEA` |
| MTP sidecar `experts.bin` | `C123E97C0B9D763CB3954F72882F55E6D3319CA54F586571283E834DF0298F4B` |
| Pack `dense.bin` | `91A03984BC98782AE1F8C616A865C805259C8E475168672500AB553D703FB561` |

Remaining sidecar/pack files (tokenizer, indexes, conversion metadata) should be hashed
locally with `scripts/verify_hashes.py` and recorded in your own manifest; they were not
all reproduced here to avoid implying a weight redistribution.

## Effective arguments (captured from the strict retained-pass run)

```
--pack <PACK_DIR> --native <TRUNK> --native-dense-gguf <TRUNK>
--ple-gguf <PLE_Q8> --expert-profile <EXPERT_PROFILE> --expert-cache auto
--vram-reserve-mib 960 --max-context 224000 --kv-resident 20480
--prefill 4096 --kv q4_0 --conversation-cache-min-free-mib 12288
--mtp <SIDECAR_DIR> --spec 2 --spec-min-p 0.5
```

A 190000 `--max-context` variant of the same settings was used for single-turn
~180K-task sessions; the 224000 form above is the retained-history-proven shape.
