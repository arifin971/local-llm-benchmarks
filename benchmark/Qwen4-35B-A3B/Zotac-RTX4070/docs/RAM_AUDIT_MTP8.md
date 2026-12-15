# RAM AUDIT — process/commit/standby/mmap analysis (2026-12-15, NO reboot, desktop untouched)

Amendment applied: solution must operate under normal Windows desktop conditions. No reboot,
logoff, autologon change, or application termination was performed or is required.

## Measured snapshot (winner up, idle, 2026-12-15)

Global (PerfOS Memory + Win32_PageFileUsage):
- Available 10,877 MB (≈10.6 GiB) — of which **standby ≈10.03 GiB** (Normal 9.63 + Reserve 0.22 + Core 0.18);
  truly-free ≈0.85 GiB. CacheBytes 0.33 GiB; Modified list 0.16 GiB; SystemCacheResident 0.33 GiB.
- **Committed 44.38 GiB / Commit limit 57.82 GiB (77%)**; PoolPaged 1,290 MB; PoolNonpaged 875 MB.
- Pagefile: allocated 26,701 MB, current 2,045 MB, **peak 25,673 MB** (historical episodes, not current).

Top private bytes: strata (winner engine) **16.86 GiB private / 2.21 GiB working set**;
Chrome aggregate ≈4.4 GiB; opencode-cli ≈1.4; Claude 0.75; explorer 0.69; MsMpEng 0.58; OpenCode 0.55.

Orphan scan (Win32_Process strata/strata-poly/python + listeners 8080/8081/18099):
- Winner chain only: runtime(16868) → serve(20212) → strata.exe(13320), listening 127.0.0.1:8080.
- Other python processes are unrelated user applications (IPTV monitor, tunnel, IPO reviews) — **not touched**.
- **No orphaned benchmark resources exist; nothing was reclaimed** (safe-reclamation item: zero confirmed orphans).

## Root cause (leak vs cache vs legitimate allocation)

1. **Not a leak.** No orphan processes; committed returns to the ~44 GiB baseline with the winner up;
   desktop apps hold ~9 GiB private in aggregate (legitimate). Pagefile current is only 2.0 GiB.
2. **Standby cache is reclaimable file cache, not degradation.** ~10 GiB of "available" RAM is standby
   (mostly winner/Poly model-file pages). Windows reclaims it under pressure; the ≥7 GiB gate measures
   `ullAvailPhys` (free + standby), so standby growth does not itself breach the gate.
3. **The gate breach mechanism (Poly prefill decline):** touched mmap pages convert from standby to
   process-resident working set faster than the trimmer reclaims them. During UD-IQ4_XS prefill the
   engine's working set grows ~9 GiB in the first ~35K tokens (PLE n-gram rows per token + routed-expert
   file reads + KV staging), so `ullAvailPhys` falls ~9-10 GiB from a ~16.5 GiB LOAD baseline to ~6.95 GiB.
   The bounded expert pool (2-6 GiB cap) is a minority term; `--pool-uncached` bounds expert reads but
   PLE stays mmap-resident. Commit charge is the hard ceiling behind past episodes (pagefile peak 25.6 GiB
   during the unbounded session that collapsed to 0.465 GiB available).
4. **Arena-size dependency confirmed by contrast:** GSQ (12.11 GB arena) carrier floor 7.03-7.56 GiB
   (pass) vs UD-IQ4_XS (17.45 GB arena) floor 6.95 GiB (fail) under identical bounds — the discriminating
   per-process telemetry in this mission's sessions (proc_telemetry.csv) separates in-process residency
   growth from global cache effects session-by-session.

## Memory-efficient alternatives investigated (CPU audit)

| Lever | Effect on gate | Status |
|---|---|---|
| `--ram-experts-mib` 6144→4096→2048 (+`--pool-uncached`) | Floor 6.79→6.90→6.96 GiB (UD): diminishing; pool is minority term | Exhausted for UD; 2048 retained |
| `--kv nvfp4` (vs q8_0) | ~47% smaller KV footprint; floor +~0.06 GiB | Adopted in all MTP8 legs |
| `--ple-direct` (unbuffered row reads, no mmap residency) | Would avoid PLE-page residency growth | **Issue #685 OPEN**: 30-75 s prefill stalls on Windows (boundary ≈prompt/41); repo docs say Windows-safe route is default mmap. One bounded UD carrier test authorized in this mission with proc telemetry; stall = record-and-stop |
| `--ple-gguf` smaller table (PLE-Q4 11.52 GB for GSQ's 21.76 GB Q8) | Halves PLE touched footprint | Changes PLE quantization (behavior) — variant only if GSQ margin ever needed; GSQ passes with Q8, so not used |
| `--cold-lut-cache off`, `--expert-swaps 0`, `--threads` | Second-order (LUT heap, swap staging, thread buffers) | Available single-variant levers if proc telemetry implicates them |
| `--kv-block-cache` / `--basinkv` | KV in pinned host RAM | Worse for host-RAM gate (pinned RAM counts against available); rejected for gate legs |
| `--stage-mib/--stage-ring/--stage-next/--stage-read-mib` | VRAM staging buffers (expert pass-through), not host RAM | Speed lever, not gate lever |
| `--lock-experts` | Pins expert pages (removes reclaimability) | Wrong direction for the gate; rejected |

## Gate policy in this mission

≥7.0 GiB available (`ullAvailPhys`, whole session incl. LOAD) to enter/continue accuracy work;
8.0 GiB reported as safety-margin target. Poly/MB5 sessions abort immediately on breach.
Winner control session records the gate flag without aborting mid-task (deployed baseline).
