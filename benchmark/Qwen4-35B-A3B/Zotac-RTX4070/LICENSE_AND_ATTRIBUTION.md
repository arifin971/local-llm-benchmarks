# Licence and Attribution

## No weights in this package

This release contains **documentation, an example configuration, and helper scripts only**.
It contains **no model weights, no engine binaries, and no prepared expert packs**.
Do not redistribute third-party model weights under this package.

## Upstream components and their terms

You are responsible for obtaining every artifact below from its upstream distributor and
complying with the licence/terms published there at download time:

- **Qwen4-35B-A3B base model family** — upstream model provider terms apply to the weights.
- **GSQ-RCO IQ3_XXS quantization** — upstream quantization provider terms apply to the
  quantized weights and any prepared packs derived from them.
- **Strata engine (0.1.79)** — vendor terms apply to the engine binaries and runtime;
  this package only documents a configuration for it.
- **Basalt-Ada** — used only as a comparison engine in the Q4 challenger experiments;
  no Basalt code or packs are included.
- **RadixArk DFlash2 draft model** — investigated during the campaign; activation was
  **unproven** on the qualification build/host and it is not part of the sealed
  configuration. No DFlash2 artifacts are included.
- **Prior setup-guide art (prefill experiment inspiration)** — a community setup guide for
  the same model on Turing hardware motivated the (experimental) prefill sweep. Its
  Turing-specific flags were excluded; findings are re-measured and reported in
  `docs/OPTIMIZATION_EXPERIMENTAL.md`.

## This package

Documentation and scripts in this repository are provided as-is, without warranty of any
kind, for reproducibility of the sealed configuration described. If you redistribute this
documentation or scripts, keep this notice and the upstream attribution requirements above.

Model and engine names are trademarks of their respective owners. No affiliation or
endorsement is implied.
