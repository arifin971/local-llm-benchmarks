# R6 — 70 tok/s at 200K: Basalt-Ampere wins, production cutover and verification

Additive to the R5 record in this directory. R5 files are unchanged.

Target: sustained median **> 70 tok/s at 200K context**, max thinking on, 32,768-token
output capacity, **no accuracy regression** vs R5 production (raw 5/8 at 200K), no
repetitive-output inflation, no hidden expert skipping or context truncation.

Hardware: NVIDIA RTX A5500 Laptop GPU, 16,384 MiB, sm86, driver 596.71, Windows x64.
All benchmark runs: `temperature=0`, `reasoning_effort="max"`, the real 8-task R6/R5 200K
suite (199,976 prompt tokens per task as stored), 32,768-token budget for finals and
8,192 for the sustained / exact-200K targeted runs. Unless stated, speed is the engine's
own decode rate (`tg` tok/s from the server `done` line); request-level speed is
`completion_tokens / (wall - TTFT)`.

## Outcome

| Field | Result |
|---|---|
| **Winner** | **Basalt-Ampere v0.7.2-ampere.1** (windows-x64, sm86) |
| 200K finals median (engine / request) | **86.3 / 78.6 tok/s** (R5 llamAmpere: 50.8 / 50.8) |
| Sustained ≥1,500 s median (engine / request) | **73.6 / 73.51 tok/s** over 1,624.6 s, 9 requests, one process |
| Accuracy regression | **None** — 5/8 PASS, per-task pass set identical to R5 production (`C8, SQ8, SY8, FF8, CE8`), same wrong answers (`TA8, D8, AC8`) |
| 70 tok/s target | **MET** — matched finals 86.3 / 78.6; sustained 73.6 / 73.51 |
| Production | **LIVE on 127.0.0.1:8080**, alias `inkling-2-mini-iq3s-200k`, `kv nvfp4`, `spec 8` (DSpark), ctx 237,568, effort max, pack SHA-256 pinned |
| Acceptance | production **10/10 PASS**; lifecycle **14/14 PASS** on the final controller |
| Independent reviewer | **UNAVAILABLE** (MiMo provider balance; no PASS claimed or fabricated) |

## 1. Three-way comparison under identical conditions

Engine-native decode tok/s per task, same 8 prompts, same validators, same effort/budget:

| task | category | llamAmpere R5 (prod) | **Basalt R6** | NInfer R6 | Basalt request-level |
|---|---|---:|---:|---:|---:|
| C8 | coding | 51.2 | **74.1** | 44.4 | 71.5 |
| SQ8 | sql | 50.4 | **62.4** | 39.0 | 57.2 |
| SY8 | reasoning | 48.1 | **86.1** | 58.0 | 70.8 |
| FF8 | frontend | 51.6 | **86.5** | 48.1 | 85.7 |
| D8 | debugging | 87.3 | **102.9** | 60.6 | 101.5 |
| AC8 | reasoning | 77.2 | **101.3** | 51.9 | 100.3 |
| TA8 | toolcall | 48.4 | **99.2** | 48.7 | 97.8 |
| CE8 | reasoning | 48.6 | **83.0** | 52.2 | 71.5 |
| **median** | | **50.8** | **86.3** | **50.3** | **78.6** |
| accuracy | | 5/8 | **5/8** | 5/8 | |
| pass set | | C8,SQ8,FF8,SY8,CE8 | **identical** | identical | |

Supporting measurements:

| metric | llamAmpere R5 | Basalt R6 | NInfer R6 |
|---|---|---|---|
| decode median (engine) | 50.77 | **86.3** | 50.3 |
| request-level median | 50.77 | **78.6** | 50.3 |
| prefill tok/s at 200K | 800–890 (180–200K, R5) | **1,629–1,716** | 1,171–1,259 |
| cold TTFT at ~200K | 244 s (first request) | **113.7–123.2 s** | 158.8–170.8 s |
| VRAM peak | 13,534 MiB sustained | **15,641–16,030 MiB** | 14,903–15,097 MiB |
| temperature | 87 °C | **81–88 °C** | 81–85 °C |
| KV | 4/4 (engine default) | **nvfp4** | rk4v4 (host experts) |
| experts | all 128 on GPU | **all resident, `hit=100.0% pcie=0.0%` every run** | host-resident, every token pays PCIe |
| accuracy | 5/8 | **5/8 (identical per-task set)** | 5/8 (identical) |

**Why NInfer is disqualified despite tying on accuracy:** its 180K screen reached
73.3 tok/s, but at 200K it falls to **50.3 tok/s median** because its host-expert
residency path pays PCIe for routed experts and that cost grows with depth. Device
residency at 200K is memory-infeasible on 16 GB (weights leave 3,747 MiB; KV+state at
237,568 needs 3,392–5,192 MiB plus 512 MiB workspace; largest feasible device-expert
context ≈ 170–181K). No config of that lane can meet 70 at 200K on this card.

**Why Marlin is ruled out (documented evidence, not a hardware claim):** wrong
quantization (repacks NVFP4 experts; our pack is IQ3_S GGUF), wrong bottleneck (gains
were prefill/spec checks, plain decode 1% slower), never validated on sm86 (author's own
statement), unfinished/abandoned with non-deterministic prompt path.

## 2. What Basalt improves (enhancement summary)

1. **Decode throughput at 200K** — matched 8-task finals: **86.3 tok/s engine (+70.0%)**
   and **78.6 tok/s request-level (+54.8%)** vs R5 production 50.77. Every task improves;
   the smallest gain (D8, 87.3→102.9) is still +17.9%, the largest (TA8, 48.4→99.2) +105%.
2. **Sustained throughput** — 1,624.6 s over 9 substantive 199,976-token requests at
   effort max: **73.51 tok/s request-level median (+40.3% vs R5 sustained 52.4)** and
   73.6 engine (+40.5%). This is a *different basis* from the matched-finals +54.8% and is
   reported separately (R5 sustained was 7 requests at 32,768 budget, raw correctness 4/7;
   R5 did not report a separate request-level figure, so its 52.4 decode median is the
   baseline both ways).
3. **Prefill / TTFT** — prefill **1,629–1,716 tok/s** at 200K and cold TTFT **114–123 s**,
   roughly 2× R5's 800–890 tok/s prefill and half its 244 s cold first-request TTFT.
4. **DSpark speculative decoding (`--spec 8`)** — 46–98% draft acceptance across finals;
   the official `mtp.safetensors` drafter grafts into the pack as a `dspark/weights`
   section with a bit-exact undo path.
5. **NVFP4 KV cache (`--kv nvfp4`)** — makes 237,568 context fit on 16 GB alongside all
   routed experts; accuracy parity is proven by the identical 5/8 pass set and identical
   wrong answers.
6. **Full expert residency (`hit=100.0% pcie=0.0%`)** — no expert skipping, no PCIe
   expert traffic during decode on every final, exact-200K run and sustained request
   (startup placement may replay fixed experts when short of the requested context; that
   is a load-time placement adjustment, not skipping).
7. **No runtime LoRA needed** — the OpenCode adaptation is baked into the R5-qualified
   GSQ-RCO IQ3_S source GGUF; Basalt runs the pack directly. Accuracy parity is the proof.
8. **Determinism** — C8 requested twice in the sustained run produced identical 4,081-token
   completions, both PASS, at temperature 0.
9. **Unchanged public contract** — same 8080 endpoint, alias, health shape, SSE streaming,
   tool call + tool-result continuation, legacy model-name acceptance, guard/shim
   supervision and Qwen maintenance lock.

## 3. Sustained acceptance (≥1,500 s) — PASS

`results/r6_sustained.json`, `results/r6_sustained_accuracy.json`
(raw: `evidence/runs/s_basalt_200k/`). Isolated Basalt serve, effort max, budget 8,192,
cycling the 8 real 200K prompts; cold engine boot 13.3 s.

| metric | value |
|---|---|
| wall time | **1,624.6 s** (target ≥1,500) |
| requests | 9/9 HTTP 200, all 199,976-token prompts |
| engine decode median | **73.6 tok/s** (min 64.3, max 110.6) |
| request-level median | **73.51 tok/s** (min 63.95, max 109.06) |
| thinking | 9/9 with reasoning (2,567–30,237 chars), max effort held all run |
| degeneration | max repeated-line share **0.000** on every answer |
| drafts accepted | 63–94% |
| VRAM / temp | 15,533–15,621 MiB under load (first sample 12,561 MiB / 49 °C, last 15,577 MiB / 84 °C) |

**Correctness, reported separately from HTTP success:**

| request | task | HTTP | finish | answer | verdict |
|---:|---|---|---|---|---|
| 1 | C8 | 200 | stop | 4,081 tok | **PASS** |
| 2 | D8 | 200 | length | 0 chars (all 8,192 thinking) | not answered |
| 3 | AC8 | 200 | length | 0 chars (all 8,192 thinking) | not answered |
| 4 | SQ8 | 200 | stop | 1,395 tok | **PASS** |
| 5 | FF8 | 200 | length | 0 chars (all 8,192 thinking) | not answered |
| 6 | TA8 | 200 | stop | 6,301 tok | **FAIL** (same task also fails in R5/Basalt finals) |
| 7 | SY8 | 200 | stop | 850 tok | **PASS** |
| 8 | CE8 | 200 | stop | 1,066 tok | **PASS** |
| 9 | C8 | 200 | stop | 4,081 tok | **PASS** (byte-identical to req 1) |

- HTTP success **9/9**; answered **6/9**; correct of answered **5/6**; correct of all **5/9**.
- The three length-capped requests are **not** counted as correct: they spent the whole
  8,192-token debug budget on thinking and returned no final answer. Production calls use
  the full 32,768 capacity, where the same tasks complete (FF8 stops at 26,754 tokens).
- Sustained median (73.6) is below the 8-task finals median (86.3) because the cycle mixes
  short tasks (SQ8 64.3) and budget-capped long ones under thermal soak — both still above 70.

## 4. Exact 200,000-token targeted validation — gap closed

The sustained prompts were 199,976 tokens, not exactly 200,000 (199,961 content tokens +
15 chat-template tokens; the full stored task prompt is 464,446 chars, so the suffix
truncation kept all of it). A validation note was prepended so `/tokenize` reports
**199,985 content tokens → exactly 200,000 prompt tokens** as reported by the engine, and
two requests were run against the **live production endpoint** (`results/r6_exact_200k_targeted.json`):

| task | prompt tokens (engine) | output | engine tok/s | request tok/s | prefill tok/s | TTFT | draft acc | residency | correct |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| C8 | **200,000** | 3,274 (stop) | **80.2** | **79.37** | 1,758 | 114.1 s | 73% | hit 100% pcie 0% | **PASS** |
| SY8 | **200,000** | 1,436 (stop) | **90.7** | **90.02** | 1,627 | 123.0 s | 82% | hit 100% pcie 0% | **PASS** |

Both accepted exactly 200,000 prompt tokens, both returned correct graded answers, and
both ran faster than 70 tok/s under live production conditions. This closes the
199,976-vs-200,000 gap with measured data rather than extrapolation.

## 5. Accuracy and correctness

- **Finals (32,768 budget, 8 tasks, 200K):** Basalt 5/8 — PASS `C8, SQ8, SY8, FF8, CE8`;
  FAIL `TA8, D8, AC8` — identical per-task pass set and the same wrong answers as R5
  production raw A3 (including D8's `RETRY_SEED_SCOPE`). **No accuracy regression.**
  NInfer also graded 5/8 with the identical set.
- **Sustained (8,192 budget):** 5/9 correct overall, 5/6 of answered, 6/9 answered, 9/9 HTTP
  200 (see §3). R5's sustained run was 4/7 raw correct at 32,768 budget — contexts differ,
  so these are not directly comparable; they are disclosed side by side.
- **KV precision:** nvfp4 KV at 237,568 is the production setting and the basis of the
  5/8 finals; the exact-200K live runs re-confirmed answer correctness at that setting.
- **No repetitive-output inflation:** max repeated-line share 0.000 in the sustained run;
  FF8's 26,754 finals tokens contain 88,881 reasoning chars and a clean 5,041-char code answer.
- **Independent reviewer:** unavailable — see §8.

## 6. Resource measurements and actual VRAM headroom

`results/r6_resource_measurements.json` (raw samples in `evidence/runs/t_exact_200k/gpu_samples_*.json`,
sampled every 1.5 s during the live exact-200K requests; 97 and 87 samples):

| metric | measured value |
|---|---|
| GPU total | 16,384 MiB |
| VRAM with stack idle (after load) | 12,835 MiB |
| **Peak used during exact-200K request** | **15,653 MiB** |
| **Minimum free at peak** | **521 MiB** |
| **Headroom at peak** | **731 MiB = 4.46% of card** |
| Peak temperature | 82–83 °C during exact run; 81–88 °C across finals |
| Peak power draw / util | 135.9 W / 100% |
| Finals 8-task VRAM / temp range | 15,641–16,030 MiB / 81–88 °C |
| Residency | `hit=100.0% pcie=0.0%` on every 200K final and exact run |

**Honest reading:** the reported 16,030 MiB finals peak was only 354 MiB below 16,384 MiB,
and the live exact-200K peak of 15,653 MiB leaves **731 MiB (4.46%)**. That is thin but
stable: no OOM, no shared-memory fallback observed, residency holds at 100% and throughput
stays above 70. Per-process GPU memory breakdown is unavailable under this Windows WDDM
driver (`nvidia-smi --query-compute-apps` returns empty), so these are GPU-wide numbers.
**Do not raise `max-context` above 237,568 on a 16 GB card.**

## 7. Production cutover and verification

Deployed configuration and full rollback detail: `docs/R6_CONVERSION_AND_LAUNCH.md`,
`docs/R6_DEPLOYMENT_AND_ROLLBACK.md`; raw summary `results/r6_deployment_state.json`.

- **Pack identity:** deployed pack SHA-256 `DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526`
  matches the R6 seal, the work-copy hash and the controller constant; the controller
  refuses to start on any mismatch.
- **Owner task:** `\U71\U71_Inkling_Owner` (Ready, 2-min repetition) action
  `wscript.exe "C:\AI-MESH\run_hidden_rc.vbs" "C:\AI-MESH\hidden_wrappers\U71_Inkling_Owner_Basalt.cmd"`;
  pre-change XML and files backed up in `prod\backups\r6_cutover_20261218\`.
  Production was started/restored only through the scheduled task, never from an agent shell.
- **Acceptance:** `verify_production.py --label r6_basalt_live_final2` → **10/10 PASS**
  (health loaded/identity/context 237,568, alias, `/props` n_ctx, plain chat, incremental
  SSE, tool call, tool-result continuation, legacy model name).
- **Lifecycle:** `selftest_lifecycle_basalt.py --label r6_basalt_final --ports 8081 18092`
  on the final controller → **14/14 PASS** (port-collision fail-closed, cold start 48.2 s,
  health contract, alias/legacy, SSE, tools, engine crash recovery 11 s, shim recovery 3 s,
  stale-PID not trusted, stop releases ports).
- **Supervisor recovery on live production** (`results/r6_supervisor_recovery.json`):
  engine killed → observed down 1.9 s → **recovered in 12.7 s** (new engine PID, same guard
  PID, public ready); shim killed → observed down 0.01 s → **recovered in 0.5 s** (new shim
  PID, engine untouched, guard PID unchanged). The guard's crash-loop budget (3 engine
  starts/hour) was also exercised — see the incident disclosure in §8.
- **Bridge compatibility:** bridge monitor shows `dell_8080 = inkling-2-mini-iq3s-200k`,
  tunnel up (`SECONDARY_LAN`), Razer side `18180 = 200`, alert empty; health shape, SSE,
  tools and legacy alias verified through 8080.
- **Qwen maintenance lock:** `D:\AI_MODEL_LAB\QWEN_PRODUCTION_OWNER\MAINTENANCE.lock`
  present (113 bytes), Qwen owner/stop tasks parked, no competing supervisor on 8080.
- **Soak:** `\U71\U71_Inkling_Soak` Ready (30-min repetition), resumed on Basalt; healthy
  samples 10:34:17, 11:09:09, 11:19:00 (chat_ok true, VRAM 12,835 MiB, temp 43–45 °C).
  Full gap disclosure with timestamps is in `docs/R6_DEPLOYMENT_AND_ROLLBACK.md` §4.
- **Rollback:** both paths verified — llamAmpere R5 stack lifecycle-qualified 14/14 with
  artifacts unchanged; Qwen rollback executed and verified in 27 s earlier in this campaign
  with the script unchanged and hashes pinned (details in the deployment doc).
- **Controller fix during deployment:** a stale `engine_state.json` readiness timestamp was
  carried across the crash-loop backoff, causing a fresh engine to be misread as wedged after
  3 s; fixed by clearing `engine_state.json` on spawn and on backoff. The fix is in the
  deployed controller, covered by the lifecycle 14/14, the live recovery drill and the final
  10/10 acceptance.

## 8. Honest limitations and disclosures

- **Independent review unavailable.** MiMo (`tokenrouter/xiaomi/mimo-v2.6-pro`) previously
  refused to start with `Insufficient balance` (R4/R5). A fresh R6 attempt on 2026-12-18
  (07:21:49 UTC) was again rejected before starting: `Insufficient balance.
  (request id: 2026121807214999116463A2MMeaKv)` (`results/r6_independent_review.json`,
  local record `work\AUDIT_MIMO_R6_UNAVAILABLE.md`); no audit was performed and no reviewer
  PASS is claimed. The R6 result is engineering-verified only.
- **Sustained run used 8,192-token requests**, not the production 32,768 capacity, so that
  9 substantive 200K requests fit inside the acceptance window; the finals used 32,768.
  The exact-200K targeted validation also used 8,192.
- **Exact 200,000-token validation covers two tasks** (C8, SY8), not all eight; the
  eight-task suite ran at 199,976 prompt tokens. Both exact runs passed and were faster
  than 70 tok/s.
- **Sustained correctness is 5/9 overall** (5/6 of answered) because three long-thinking
  tasks hit the 8,192 cap with no final answer; this is reported separately from 9/9 HTTP 200.
- **VRAM headroom is thin** (731 MiB at peak, 4.46%); temperature reached 88 °C in one
  finals request (AC8). No throttling or OOM was observed, but sustained ambient heat is
  the main operational risk.
- **Production interruptions (disclosed):** R6 GPU windows kept production down from
  ~23:49 (17 Dec) through 10:29 (18 Dec); the supervisor drill between 10:46 and 11:05
  caused an additional outage after the crash-loop budget and stale-state bug; the final
  lifecycle window took 8080 down 11:09:47–11:11:28. Soak samples at 23:49, 00:19, 00:49,
  01:19, 01:49, 02:19, 02:49, 03:19–09:49, 10:19, 10:49 and 11:19-era gaps are itemised in
  the deployment doc. Basalt has been live continuously since 11:11:28.
- **Marlin and NInfer conclusions are based on documented evidence and measured finals**,
  not on exploring further configs; no further benchmarking was done after the lanes closed.

## 9. Evidence index (this directory)

- `config/basalt-production.json` — sanitized production config template.
- `docs/R6_CONVERSION_AND_LAUNCH.md` — exact conversion, DSpark graft, hashes, launch and
  controller commands.
- `docs/R6_DEPLOYMENT_AND_ROLLBACK.md` — deployment verification, recovery drill, soak
  gaps, rollback procedures for llamAmpere and Qwen.
- `results/r6_three_way_audit.json` — per-task three-way comparison, accuracy details,
  sustained results, exact-200K results, acceleration bases.
- `results/r6_sustained.json`, `results/r6_sustained_accuracy.json` — sustained raw metrics
  and separate correctness grading.
- `results/r6_exact_200k_targeted.json` — exact 200,000-token live validation + GPU samples.
- `results/r6_resource_measurements.json` — VRAM/temp/power/prefill/TTFT measurements.
- `results/r6_lifecycle.json` — 14/14 lifecycle gates on the final controller.
- `results/r6_production_verify.json` — 10/10 production acceptance (final).
- `results/r6_supervisor_recovery.json` — live crash-recovery drill results.
- `results/r6_rollback_verification.json` — rollback artifact hashes and evidence.
- `results/r6_pack_hashes.json` — GGUF, drafter, pack, release and binary SHA-256 values.
- `results/r6_deployment_state.json` — task state, controller status, soak history, bridge
  snapshot, lock state at seal time.
- `results/r6_independent_review.json` — MiMo reviewer unavailable (provider balance), no
  PASS claimed.

The local sealed archive (full raw evidence, not in git) is
`D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\evidence\R6_EVIDENCE_20261218.zip`
with its SHA-256 in the adjacent `.sha256.txt`.
