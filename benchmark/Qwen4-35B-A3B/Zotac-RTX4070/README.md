# GSQ-RCO IQ3_XXS MTP2 — Sealed Winner Configuration (v1.0.0)

A reproducible, sealed deployment configuration for **Qwen4-35B-A3B GSQ-RCO IQ3_XXS**
running on the **Strata engine (0.1.79, CUDA)** with the **MTP2 drafter**, selected after a
multi-stage accuracy, speed, RAM and retained-context evaluation campaign.

> **This repository contains no model weights and no engine binaries.**
> Obtain all model artifacts from their upstream distributors under their respective licences
> (see [LICENSE_AND_ATTRIBUTION.md](LICENSE_AND_ATTRIBUTION.md)) and place them in a local
> model directory as described in [docs/INSTALLATION.md](docs/INSTALLATION.md).

## Highlights

| Property | Sealed value (measured) |
|---|---|
| Model | Qwen4-35B-A3B GSQ-RCO IQ3_XXS (native expert pack) |
| Drafter | MTP sidecar, spec 2 (`--mtp <sidecar> --spec 2 --spec-min-p 0.5`, template-forced) |
| Engram/PLE | Q8 PLE file (SHA-256 pinned, see docs) |
| Context | 224,000 tokens server context; qualified at 180K accepted tier |
| KV / residency / prefill | `q4_0` / 20480 / 4096 (baseline; see EXPERIMENTAL notes) |
| Effort / thinking | high / on |
| Retained operation | 901.8 s past the 180K tier (strict argv run; repeatability limited — see Benchmarks) |
| Sustained generation | 105.194 tok/s median (5 distinct substantive requests @ ~180K) |

## Hardware used for qualification

- Intel Core i7-13700, 32 GiB system RAM, SATA SSD
- NVIDIA RTX 4070, 12 GiB VRAM
- Windows, Strata engine 0.1.79 (CUDA 13), single-server exclusive GPU execution

Results on other hardware will differ; the configuration values above are the measured
sealed set, not guarantees.

## Measured results (summary; methodology in docs/BENCHMARKS.md)

- **Corrected-evaluator functional diagnostic** over saved 120-task responses: **119/120**
  (primary 79/80) for this model — a re-score of existing responses, *not* a fresh
  full-suite qualification run.
- **Unseen recovery set (12 coding/SQL tasks):** 11/12 strict.
- **Frontend set (5 tasks, production build + Playwright):** 2/5 validated passes in the
  original run (3/5 on fixed-validator re-score; the RF01 KPI failure was a validator
  artifact; generation variance is material; see Benchmarks).
- **Retained:** strict-argv 900 s-class pass past the 180K tier (901.8 s, min RAM
  7.605 GiB in that run); repeatability is limited by host RAM transients (attempt history
  in Benchmarks).
- **Q4 challenger (UD-IQ4_XS):** scored higher on the matched 20-task set (19/20 vs 16/20 recorded, 17/20 validator-corrected)
  but was **operationally rejected**: best RAM-passing sustained generation ≈20 tok/s
  (Strata) and the fastest Basalt-Ada result (63.1 tok/s gen-window @100K) breached the
  RAM gate at ~2.9 GiB available. No Q4 configuration met the 90+ tok/s + ≥6 GiB targets.

## Contents

- [docs/INSTALLATION.md](docs/INSTALLATION.md) — prerequisites, file layout, install steps
- [docs/CONFIGURATION.md](docs/CONFIGURATION.md) — configuration reference and invariants
- [docs/BENCHMARKS.md](docs/BENCHMARKS.md) — methodology and full measured comparison
- [docs/OPTIMIZATION_EXPERIMENTAL.md](docs/OPTIMIZATION_EXPERIMENTAL.md) — **EXPERIMENTAL**
  prefill/min-p findings (Adam-guide-inspired; not part of the sealed baseline)
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — rollback, autostart, known limitations
- [config/gsq-iq3xxs-mtp2.example.json](config/gsq-iq3xxs-mtp2.example.json) — sanitized example configuration (placeholders)
- [scripts/deploy_sealed.py](scripts/deploy_sealed.py) — supervised deployment helper (dry-run by default)
- [scripts/verify_hashes.py](scripts/verify_hashes.py) — SHA-256 manifest verifier
- [LICENSE_AND_ATTRIBUTION.md](LICENSE_AND_ATTRIBUTION.md) — upstream references and licence requirements

## Status

v1.0.0 seals the configuration exactly as qualified. The prefill/min-p variants in
`docs/OPTIMIZATION_EXPERIMENTAL.md` are **experimental and not deployed**: condition C
(prefill 8192) had the highest measured prefill, but no accuracy improvement or RAM
causality was proven for any variant, and retained-history was only ever verified at the
sealed baseline.
