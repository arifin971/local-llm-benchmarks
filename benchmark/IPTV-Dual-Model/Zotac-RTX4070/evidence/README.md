# Evidence

All files here are sanitized. They contain no channel names, private IPTV
addresses, recordings, credentials or internal telecom information.

| File | Contents |
|---|---|
| `accuracy_36.csv` | Per-case expected picture class, Q4/Q3 verdicts, confidence, latency, invalid/abstain flags and strict match |
| `audit_36_metrics.csv` | Independent frame metrics: luma, dark fraction, border, edge, block share, temporal state, frame-derived truth |
| `audit_36_summary.json` | Strict 28/36 and frame-derived 33/36 summary; the 33/36 is explanatory, not headline |
| `latency_memory.csv` | Q4/Q3 one-frame and four-frame latency and working-set growth |
| `targeted_7.csv` | Seven synthetic targeted cases: expected, deterministic, Q3, fusion, confidence, action |
| `targeted_summary.json` | Target summary: det 2/7, AI 3/6 static, fusion 3/7, AI errors |
| `rca_6_summary.json` | Six RCA cases: schema validity, policy violations, latency; no root-cause accuracy claim |
| `deterministic_fixes.json` | v6.2 vs v6.3 probes for dead air, late audio and fps-derived freeze coverage |
| `concurrent_four_player.json` | Four-player + Qwen4 + vision + RCA resource result; gate FAIL at 1,497 MiB |
| `concurrent4_*.json` | Raw sanitized summaries for the four-player vision/RCA/Qwen4 sub-runs |
| `qwen4_under_load.json` | Four concurrent Qwen4 request latencies and token counts |
| `release_hashes.json` | Published files and artifact hashes (generated after sealing) |

`accuracy_36.csv` and `audit_36_metrics.csv` use opaque case IDs. The
`targeted_7.csv` cases are synthetic; their `channel_ip` is `127.0.0.1` in
the source CSV and is not published.

The strict score is 28/36. The 33/36 frame-derived figure is an explanatory
oracle built from frame metrics, not independent ground truth; do not quote it
as the model's accuracy.
