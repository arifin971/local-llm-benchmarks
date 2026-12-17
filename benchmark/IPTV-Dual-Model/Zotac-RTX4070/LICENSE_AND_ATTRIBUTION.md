# Licences and attribution

No model weights, llama.cpp binaries or FFmpeg binaries are redistributed in
this repository. Only hashes, settings and sanitized evidence are published.

| Component | Identity | Licence | Upstream |
|---|---|---|---|
| Qwen3-VL-2B-Instruct GGUF | UD-Q3_K_XL / UD-Q4_K_XL | Apache-2.0 | `unsloth/Qwen3-VL-2B-Instruct-GGUF` |
| Qwen3-VL FP16 projector | `mmproj-F16.gguf` | Apache-2.0 | same upstream |
| Nanbeige4.3-3B GGUF | Q4_K_M | Apache-2.0 | `Nanbeige/Nanbeige4.3-3B-GGUF` |
| llama.cpp | build 13171, commit `88405c1af` | MIT | `ggml-org/llama.cpp` |
| FFmpeg / ffprobe | 8.0.1 essentials build | GPL-2.0-or-later for this build | gyan.dev build of FFmpeg |
| Python | 3.11.9 embeddable runtime | PSF-2.0 | python.org |
| NVIDIA CUDA runtime DLLs | CUDA 12 runtime shipped with llama.cpp | NVIDIA CUDA Toolkit EULA (redistributable) | NVIDIA |

The original monitor and vision-extension code for this benchmark is the
owner's work. The benchmark text and sanitized tables are published for
reproducibility.

Model behaviour, including errors and hallucinations, remains the
responsibility of the deploying operator. The vision model is an evidential
sensor, not an alarm source; the RCA model's suspected causes are not
verified diagnoses.

## Private material

The source recordings, channel inventories, multicast addresses and internal
telecom information are not part of this repository. Do not add them. The
`verify_release.py` helper rejects the private-address and path markers used
by the source benchmark.
