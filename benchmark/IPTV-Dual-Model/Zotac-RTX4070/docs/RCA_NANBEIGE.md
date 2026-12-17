# Nanbeige4.3-3B RCA evaluation

## Configuration

* Model: `Nanbeige4.3-3B-Q4_K_M.gguf`, 2,664.3 MiB, SHA-256
  `13e6af49c47760a4f05cb438ca6d0828ff351f937e9f3fd78ae87a54b23c67d8`.
* Placement: CPU, `-ngl 0`, context 4096, one slot, 6 threads,
  `--reasoning-budget 0`, `-lm mmap`.
* Endpoint: `http://127.0.0.1:18082`, OpenAI-compatible chat completions with
  a strict JSON schema.
* Input: measured fields only (picture class/confidence/evidence, layer2
  status, issues, bitrate, resolution, freeze coverage, A/V drift, sample
  duration). It is not given the frozen label or the expected answer.

The schema requires `summary`, up to two `proven` findings with evidence, up
to two `suspected` causes with confidence and rationale, up to two `actions`
with a safety flag, and `evidence_sufficient`.

## Result

| Measure | Value |
|---|---|
| Cases | 6 |
| Schema-valid | **6/6** |
| Policy violations | **0** |
| Invalid / abstained | 0 / 0 |
| Proven findings | 2 per case, 12 total |
| Suspected causes | 2 per case, 12 total |
| RCA latency p50 / p90 / max | 25,855 / 26,696 / 29,983 ms |
| End-to-end latency p50 / p90 / max | 28,377 / 29,895 / 32,948 ms |
| Vision latency in the same run, p50 | 2,850 ms |

The six cases covered a black picture, a distortion injection, a frozen
picture, two normal pictures and a slate card. The sanitized case identifiers
and aggregate result are in
[`evidence/rca_6_summary.json`](../evidence/rca_6_summary.json).

## What "schema-valid" means — and does not mean

"Schema-valid" means the reply parsed, all required fields were present,
types and length limits were respected, and no policy rule fired. Policy
rules reject fabricated IPv4 addresses, confident claims about telemetry the
model was not given, and restart/reboot/failover actions not marked unsafe.
None of that proves the diagnosis is correct.

* **Proven findings** were checked against the measured fields. For example,
  a finding that the picture was black and frozen cites
  `picture.class=BLACK_SCREEN` and `measurement.freeze_coverage=1.0`. These
  are traceable statements, not independent diagnoses.
* **Suspected causes** were not verified. There is no packet-loss, jitter,
  IGMP, switch or encoder-side ground truth in this benchmark, so an
  encoder-stall or transport-cause hypothesis remains a hypothesis.

This benchmark therefore reports **schema validity and policy compliance**,
not "troubleshooting accuracy". A future study needs an independent incident
timeline and telemetry to score root-cause accuracy.

## Behaviour worth keeping

* The model kept measured facts separate from suspected causes in all six
  cases.
* It did not invent addresses or claim telemetry it did not have.
* Its actions were read-only verification steps, not restarts or failover.
* Latency is suitable for an operator-assist panel (about 26 s p50), not for
  an alarm path. The deterministic monitor remains the alarm source.

## What is not claimed

* No accuracy percentage for root-cause diagnosis.
* No comparison to a human operator or to another RCA model.
* No claim that a schema-valid answer is operationally correct.
