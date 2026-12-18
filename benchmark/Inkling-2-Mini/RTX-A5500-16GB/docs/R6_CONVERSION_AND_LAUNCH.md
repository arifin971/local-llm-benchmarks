# R6 — Exact conversion and launch procedure (Basalt-Ampere, RTX A5500 16 GB, sm86)

This document is additive to R5. It records exactly how the R6 production pack and
engine were built from the R5-qualified source GGUF and how they are launched.

> No model weights and no engine binaries are published here. Obtain the GGUF, the
> OpenCode adaptation baked into it, the official Inkling 2 Mini release files
> (`mtp.safetensors`, `config.json`) and the Basalt-Ampere release from their
> distributors under their licences (see `LICENSE_AND_ATTRIBUTION.md`).

## 1. Inputs (hashes in `results/r6_pack_hashes.json`)

| Input | File | SHA-256 |
|---|---|---|
| Source weights (R5-qualified GSQ-RCO IQ3_S GGUF, OpenCode adaptation baked in) | `Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf` (11,425,259,648 bytes) | `8A3515374C3CD9B65A1677B17E805BB1E32DF8E98756E5F0D2FE1837D62AA4CB` |
| Official DSpark drafter | `mtp.safetensors` (635,801,416 bytes) | see `results/r6_pack_hashes.json` |
| Official release config | `config.json` | see `results/r6_pack_hashes.json` if recorded |
| Engine release | `basalt-v0.7.2-ampere.1-windows-x64.zip` (68,524,261 bytes) | `7b952d7e88fda81b3a2cc8fd3b6a21adf3052f5d067d8b1f0d11f66cadf914c6` |

Release checksums (`basalt-SHA256SUMS.txt`, upstream):

```
c989145adca815ef335e10d0fd4f8f4d51c1ccdbe79199ac00032d23e052a88d  basalt-v0.7.2-ampere.1-linux-x64.tar.gz
7b952d7e88fda81b3a2cc8fd3b6a21adf3052f5d067d8b1f0d11f66cadf914c6  basalt-v0.7.2-ampere.1-windows-x64.zip
```

Host requirements:

- NVIDIA RTX A5500 Laptop GPU (16,384 MiB, sm86), driver 596.71, Windows x64.
- CUDA 13 runtime DLLs on `PATH`:
  `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin\x64`
  (`cublas64_13.dll`, `cublasLt64_13.dll` are required by the release binary).
- Python 3.12 for the Basalt serve layer (a separate interpreter from the Python 3.11
  used by the production controller/health shim):
  `C:\Users\DELL\AppData\Local\Programs\Python\Python312\python.exe`.

## 2. Convert GGUF → `.basalt` pack

From the unpacked Basalt-Ampere directory (paths abbreviated; actual build used
`D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217`):

```powershell
cd D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\work\r6\Basalt-Ampere
python tools\convert\convert.py `
  --gguf D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\models\A_IQ3S\Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf `
  --no-vision `
  --name "Inkling 2 Mini IQ3_S" `
  --out  D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\work\r6\packs\Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt
```

The GGUF converter keeps the IQ3_S routed-expert blocks byte-for-byte and writes the
dense text tensors in the pack's own layout; no requantization of the source weights
occurs. (Pre-graft pack ≈ 11.35 GiB.)

## 3. Graft the official DSpark drafter (`mtp.safetensors`)

Basalt-Ampere ships `tools/convert/dspark_graft.py` for Inkling 2's safetensors
drafter. It appends a `dspark/weights` section without moving any other section and
keeps an undo copy for a bit-exact rollback:

```powershell
python tools\convert\dspark_graft.py `
  --mtp   D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\work\r6\hf\mtp.safetensors `
  --config D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\work\r6\hf\config.json `
  --into  D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\work\r6\packs\Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt `
  --undo-dir D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\work\r6\packs\undo_dspark
```

Resulting pack: **12,838,863,837 bytes (11.96 GiB)**, SHA-256
`DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526` — the R6 seal.
Deployed copy: `D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\models\A_IQ3S\Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt`
(identical SHA-256; the production controller refuses to start if the on-disk pack hash
differs, caching size+mtime in `prod\state\model_hash.json`).

Undo (restores the pre-graft pack bit-for-bit):

```powershell
python tools\convert\dspark_graft.py --roll-back --into <PACK> --undo-dir <UNDO_DIR>
```

## 4. Production configuration (as deployed)

`D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\basalt_config_prod.json`:

```json
{
  "version": 2,
  "models": [
    {
      "model": "D:/AI_MODEL_LAB/DELL_NEXTGEN_SLM_R4_20261217/models/A_IQ3S/Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt",
      "alias": "inkling-2-mini-iq3s-200k",
      "kv": "nvfp4",
      "reasoning-effort": "max"
    }
  ],
  "engine": {
    "max-context": 237568,
    "spec": 8
  },
  "server": {
    "port": 18090
  }
}
```

At start the guard writes `prod\state\runtime_config.json` with the port and model
path, then launches:

```
<BASALT>\bin\basalt.exe serve --config <runtime_config.json> --python <Python312\python.exe>
  (PATH prepended with C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin\x64)
```

The serve layer spawns the engine process:

```
<BASALT>\bin\basalt.exe --serve --model <PACK> --max-context 237568 --spec 8 --kv nvfp4 --gpu 0 --grammar on
```

Public contract (unchanged from R5):

- Listen: `127.0.0.1:8080` (fail-closed health shim `prod\health_shim.py` in front of the engine on `127.0.0.1:18090`, `--rewrite-model` for legacy name).
- Model id: `inkling-2-mini-iq3s-200k`; legacy name `u71-c3g-ud-iq1-m-ebin-0211` is accepted and rewritten.
- `/health`: `status`, `loaded`, `max_context=237568`, `model`, `identity_verified`, `upstream` (n_ctx / model_path / alias / ids).
- `/props` mirrors llama.cpp (`default_generation_settings.n_ctx`, `model_path`, `model_alias`).
- Streaming SSE, tool calling (DSML), tool-result continuation, OpenAI- and Anthropic-compatible endpoints.

## 5. Production lifecycle (scheduled task only)

Production is owned exclusively by the Windows scheduled task `\U71\U71_Inkling_Owner`
(2-minute repetition, hidden):

```
wscript.exe "C:\AI-MESH\run_hidden_rc.vbs" "C:\AI-MESH\hidden_wrappers\U71_Inkling_Owner_Basalt.cmd"
```

`U71_Inkling_Owner_Basalt.cmd` runs:

```
"C:\Users\DELL\AppData\Local\Programs\Python\Python311\python.exe" ^
  "D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\inkling_ctl_basalt.py" ensure
```

`ensure` starts the guard if absent; the guard (`inkling_ctl_basalt.py guard`) is the
single lifecycle owner: pack identity gate, port-holder adoption, engine/shim spawn,
wedge detection, tree-kill on stop, crash-loop budget (max 3 engine starts per hour,
then backoff). Do **not** launch production from an interactive/agent shell: processes
spawned there do not survive the shell job object. Trigger with
`Start-ScheduledTask -TaskName U71_Inkling_Owner -TaskPath \U71\`.

Stop (only for an authorized rollback window):

```powershell
python D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\inkling_ctl_basalt.py stop
```

Status / acceptance:

```powershell
python D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\inkling_ctl_basalt.py status
python D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\verify_production.py --label r6_basalt_live
```

## 6. Client-call notes

- Verified benchmark calls: `model=inkling-2-mini-iq3s-200k`, `temperature=0`,
  `reasoning_effort="max"`, `max_tokens=32768` (finals) or `8192` (sustained/exact).
- Thinking is on at max effort. With a tiny `max_tokens` (e.g. 16 or 24) Basalt's
  automatic answer-room dedicates the entire cap to thinking and returns empty content
  with a warning. This is documented engine behaviour, not a defect; the R5 health
  probes were updated to a realistic 2,048-token cap (`verify_production.py`
  `chat_plain`, `soak_probe.py`), while production U71 calls already use 32,768.
- `--grammar on` is the engine default in the launcher; tool calls use the model's
  DSML form.
