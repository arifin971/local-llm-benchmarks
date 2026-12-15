# Installation Guide

## Prerequisites

- Windows host with an NVIDIA GPU of the RTX 4070 12 GiB class or better
  (qualification host: Core i7-13700, 32 GiB RAM, RTX 4070 12 GiB, SATA SSD).
- Strata engine 0.1.79 (CUDA build) installed, with the `qwen4-35b-a3b` family available.
- Model artifacts obtained from upstream distributors (see
  [LICENSE_AND_ATTRIBUTION.md](../LICENSE_AND_ATTRIBUTION.md)). **This release contains no weights.**

## Expected local file layout

Create a model directory of your choice, referred to below as `<MODEL_DIR>`, containing:

| File | Role |
|---|---|
| Native trunk GGUF (`trunk40-GSQ-RCO-IQ3_XXS.gguf`, 15,051,128,128 B) | `--native` / `--native-dense-gguf` |
| Q8 PLE GGUF (21,760,487,616 B) | `--ple-gguf` (engram) |
| `expert-profile-40x256.bin` (81,944 B) | `--expert-profile` |
| MTP sidecar directory (`dense.bin`, `experts.bin`, `dense.txt`, `experts.txt`, `.strata-prepared.json`) | `--mtp` |
| Strata prepared expert pack directory (`dense.bin`, `index.txt`, `native_experts.txt`, tokenizer files, conversion metadata) | `--pack` |

Let the Strata setup/launch flow prepare the pack/trunk from your source GGUF shards in
your own data directory (do not point the sealed configuration at another model's prepared
tree — mixing prepared trunks between variants is a known failure mode). Then either:

1. Copy `config/gsq-iq3xxs-mtp2.example.json`, replace every `<PLACEHOLDER>` with your
   local paths, and save it as your launch config; or
2. Use Strata's normal model setup for GSQ-RCO IQ3_XXS and then apply the sealed field
   values from [CONFIGURATION.md](CONFIGURATION.md).

## Verify file hashes (recommended)

Record SHA-256 hashes of your local files into a manifest JSON of the form
`{"<path>": "<sha256>", ...}` and run:

```
python scripts/verify_hashes.py --manifest <your-manifest.json>
```

Reference hashes for the qualification host's files are listed in CONFIGURATION.md.

## Naming a profile and setting the port

The runtime host binds the **profile-store port override**, not merely the config `port`
field. After creating/syncing your profile, set both:

```
strata profile use-config <profile-name> --from-config <your-config.json>
strata profile set <profile-name> port=8080
strata profile show <profile-name>   # verify overrides.port == 8080
```

## First launch (supervised)

Use the proven runtime-host form (example for port 8080 via the profile):

```
python -m strata_control.runtime --host <profile-name> --shutdown-timeout 30 --startup-wait 600
```

run from the Strata terminal working directory, then verify:

- `GET http://127.0.0.1:8080/health` → `status: ok`, `loaded: true`, expected model id, `max_context: 224000`
- `GET http://127.0.0.1:8080/v1/models` → model id matches the IQ3_XXS native pack
- One minimal chat completion with `reasoning_effort: high` returns content and reasoning tokens.

Only one model server should occupy the GPU at a time (exclusive execution). Stop any
incumbent server on the target port before launching, and stop the candidate before
relaunching a previous incumbent.

## Client connection

- OpenAI-compatible base URL: `http://127.0.0.1:8080/v1`
- Anthropic-compatible base URL: `http://127.0.0.1:8080` (no `/v1` suffix)
- Bind locally (`127.0.0.1`) unless you add your own authenticated remote access.
