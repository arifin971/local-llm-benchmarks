# Scripts

These are the reproducible helpers for the published measurements. Python
3.11+ and FFmpeg are required. Nothing here writes to the production tree.

| Script | Purpose |
|---|---|
| `make_targeted_cases.py` | Generate the seven sanitized targeted fixtures with FFmpeg (CBR 2.5 Mbps) |
| `measure_qwen4.py` | Send four concurrent Qwen4 chat requests and record latency/tokens |
| `four_player_concurrency.ps1` | Start four real-time 1080p decodes, run the Qwen4 load, sample free RAM/commit/paging/CPU/GPU, report the 8 GiB gate |
| `audit_frames.py` | Recompute the independent frame metrics and frame-derived audit from cached frames |
| `verify_release.py` | Verify this tree against `RELEASE_MANIFEST.json` and reject private markers |

## Examples

```powershell
# Seven synthetic fixtures (no private data).
python scripts/make_targeted_cases.py --out fixtures/targeted

# Four concurrent Qwen4 requests, 200 tokens each.
python scripts/measure_qwen4.py --n 4 --out evidence/qwen4_under_load.json

# Player + Qwen4 resource probe.  Pass four local 1080p clips.
powershell -File scripts/four_player_concurrency.ps1 `
  -Root . -Ffmpeg C:\ffmpeg\bin\ffmpeg.exe `
  -Clips clip1.ts,clip2.ts,clip3.ts,clip4.ts `
  -Python python -Seconds 150 -OutDir evidence

# Frame audit, if the private cached frames and CSVs are present.
python scripts/audit_frames.py --frames <frame-sidecars> `
  --cases <private-cases.csv> --model <private-model.csv> `
  --ffmpeg C:\ffmpeg\bin\ffmpeg.exe --out evidence/audit_36_metrics.csv

# Hash/private-marker check of the published tree.
python scripts/verify_release.py .
```

The published benchmark's full four-player run also had the private 16-case
vision screen and two RCA cases running. Those need the private harness and
recordings; the resource core is reproduced by the script above. The strict
36-case screen and the 60-case replay suite cannot be reproduced from this
repository alone because the recordings are intentionally not published.

## Expected results

* Targeted generator: seven `.mp4` files, 1280x720, 4 s, CBR 2.5 Mbps.
* Qwen4 load: 4/4 OK, 200 completion tokens each.
* Four-player probe: `gate` is `PASS` only when `free_ram_mib_min >= 8192`.
  The published host reported `FAIL` at 1,497 MiB.
* Release verifier: `RELEASE OK files=<count> tag=v1.10.0`.
