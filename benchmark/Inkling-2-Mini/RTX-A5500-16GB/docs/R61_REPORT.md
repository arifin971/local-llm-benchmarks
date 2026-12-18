# R6.1 — Inkling production optimization, device bridges and Claude Code integration

Additive to R6/R5 in this directory. No previous files overwritten; previous commits preserved.

Window: 2026-12-18 11:56–13:16 (+04). Engineering lead: DeepSeek. No model discovery,
downloads or runtime exploration; only two new GPU configurations were tested (max two).
Inkling 2 Mini is the final production model: Basalt-Ampere v0.7.2-ampere.1 on
127.0.0.1:8080, alias `inkling-2-mini-iq3s-200k`, pack SHA-256
`DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526`.

## 1. Final runtime configuration (LIVE)

| Item | Value |
|---|---|
| Engine | Basalt-Ampere v0.7.2-ampere.1 (windows-x64, sm86) |
| Pack | `Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt` (SHA-256 above), DSpark drafter grafted from official `mtp.safetensors` |
| KV / context / speculation | `kv nvfp4`, `max-context 237568`, `spec 8` (DSpark) |
| **New: VRAM reserve** | **`vram-reserve-mib: 1536`** (explicit engine flag; previously unset => model default 1024) |
| Thinking | `reasoning-effort: max` (maximum thinking retained in every test) |
| Endpoint | health shim `127.0.0.1:8080` → engine `127.0.0.1:18090` (shim config/controller unchanged) |
| Controller / task | `prod\inkling_ctl_basalt.py` via scheduled task `\U71\U71_Inkling_Owner` → `C:\AI-MESH\hidden_wrappers\U71_Inkling_Owner_Basalt.cmd` |
| Live state | guard 43076, engine 4760, shim 15140; health ok / loaded / identity_verified; `reserve=1536MiB` in engine log; acceptance 10/10 (`r61_prod_final`); soak samples 12:28:28 and 12:49:02 healthy |

## 2. GPU optimization (Phase 2) — two configurations tested, bounded qualification

Both candidates keep the R6 winner pack, NVFP4 KV, DSpark spec-8, 237,568 context and
maximum thinking. Every qualification request used `max_tokens=32768`, `temperature=0`,
`reasoning_effort=max`. Engine restarted on an isolated port 18093 in a short GPU window
(production stopped 12:09:20, restored 12:27:24 via the scheduled task; see §6).
Continuous 1 s sampling: GPU used/free/total, temperature, SM/mem clocks, power,
utilisation, throttle reasons and available system RAM.

| config | engine flags changed | min free VRAM | median request tok/s (substantial) | p95 temp | min RAM | failures |
|---|---|---:|---:|---:|---:|---|
| A | `vram-reserve-mib: 1024` (explicit) | **772 MiB** (min 768 met, preferred 1024 missed) | 80.29 | 83 °C | 38.29 GiB | 0 |
| **B (selected)** | **`vram-reserve-mib: 1536`** | **1250 MiB** (preferred 1024 met) | **82.37** | 84 °C | 37.89 GiB | 0 |

Config B was the one additional source-verified adjustment chosen from memory telemetry
(A met only the 768 MiB floor; B met the full preferred envelope and was also faster).

Config B request detail (all HTTP 200, all `hit=100.0% pcie=0.0%`, drafts accepted 70–76%):

| request | workload | prompt tokens | output | TTFT | request tok/s | engine tok/s | result |
|---|---|---:|---:|---:|---:|---:|---|
| R1 | C8 coding, cold prefill, substantial generation | **200,000** | 4,688 (stop) | 118.7 s | 72.59 | 76.5 | **PASS** (validator) |
| R2 | SY8 synthesis, cold prefill | **200,000** | 1,529 (stop) | 123.2 s | 82.37 | 82.9 | **PASS** (validator) |
| R3 | tool-result continuation (fresh conversation, exact 200K SY8 prompt + tool call/result) | 200,190 | 1,347 (stop) | 123.9 s | 72.35 | 72.8 | coherent answer about `u71_service_restart` / ingest-api |
| R4 | warm continuation of R3, same session (prefix cache) | 200,299 total, **200,189 cached** (110 new) | 188 (stop) | **0.0–0.9 s** | 41.8 engine | 41.8 | **PASS** — prefix cache hit |

- **Correctness separate from HTTP:** both graded tasks PASS (C8, SY8 validators); tool
  continuation coherent; 4/4 HTTP 200. No resource-induced failures, OOM or restarts.
- **Reasoning repetition inspected:** R2/R3/R4 zero duplicated long lines and zero repeated
  8-grams; R1 had 3.4% duplicated long lines (one repeated function signature / one code
  loop in planning — benign, not degeneration); answer duplication 0.000 on all.
- **Resource envelope (B):** max used 14,924 MiB, min free **1,250 MiB** (median 1,294),
  max temp 84 °C (p95 84, mean 80.1), min available RAM 37.89 GiB, peak power 234.5 W,
  max SM clock 1,912 MHz / mem 7,801 MHz. Throttle non-idle bits observed: only `0x4`
  (SW power cap, the laptop power limit) — **no thermal or hardware slowdown bits**.
- **Prefix cache:** existing conversation checkpoints (`prompt-cache` default 6) are
  supported and enabled by default; verified by R4 reusing 200,189 tokens with ~0 s TTFT
  versus 123 s cold. No cache-development work was done.
- **Bounded-run disclosure:** this R6.1 corrective qualification is shorter than the
  original R6 ≥1,500 s sustained qualification. R6 sustained evidence stands unchanged
  (1,624.6 s, 9 requests, 73.6 engine / 73.51 request median) and R6.1 adds continuous
  resource sampling + the exact-200K / max_tokens=32768 request checks above.
- **Admission note:** the configured reserve is a load-time promise; actual free memory
  was measured (1 s sampling), not assumed from the flag. `vram-reserve-mib: 1536` is now
  in `config/r61-basalt-production.json` and deployed in `prod\basalt_config_prod.json`.

## 3. Final production and device bridges (Phase 4)

All three devices were exercised **serially** (one GPU slot) with actual inference:

| device | path | identity / health | inference result |
|---|---|---|---|
| **Dell (local)** | `http://127.0.0.1:8080` | ok, loaded, identity_verified, ctx 237,568, alias `inkling-2-mini-iq3s-200k` | production verify **10/10** (health, identity, ctx, alias, /props, plain chat, SSE, tool call, tool-result continuation, legacy alias) |
| **Razer** | existing hardened SSH tunnel on 127.0.0.1:**18180** → Dell 8080 (PRIMARY_LAN 192.168.1.241:22222 / SECONDARY_TAILNET 100.90.176.31:22224; qwenbridge account; supervisor v2 heartbeat) | `/v1/models` = `inkling-2-mini-iq3s-200k`; health ok/identity_verified | chat `RAZER_INKLING_OK` (100 tok, 86 reasoning); **SSE 92 data lines**; tool call `u71_service_restart({"service":"ingest-api"})` — **PASS** |
| **Zotac** | Zotac2 `DESKTOP-3V7J43S` (100.79.227.2): verified Razer→Zotac2 SSH on **22227** (razerbridge, ed25519, pinned host key, firewall scoped to Razer/Zotac) reused to carry a Razer-initiated **loopback-only reverse forward** `-R 127.0.0.1:18180:127.0.0.1:18180` | via `http://127.0.0.1:18180` on Zotac2: models = `inkling-2-mini-iq3s-200k`, health ok/identity_verified, ctx 237,568 | chat `ZOTAC_INKLING_OK` (123 tok, 108 reasoning); tool call `u71_service_restart({"service":"ingest-api"})` — **PASS** |

- **Replaced Qwen routing with Inkling:** Razer bridge config `BRIDGE-CONFIG-V2.ps1`
  `ExpectedQwenModel` changed from `qwen3.8-flash-next-...` to `inkling-2-mini-iq3s-200k`
  (backup `.bak_r61_20261218`); Razer supervisor heartbeat after the window:
  `PRIMARY_HEALTHY`, `Qwen_health=True`, `qwen_via_bridge=ACTIVE`, `bridge_state=ACTIVE`
  (field names are historical; the service behind them is Inkling).
- **Automatic reconnection / supervisor recovery:** Razer tunnel uses the existing
  BOOTSTRAP/GUARDIAN/SUPERVISOR v2 tasks unchanged; it observed the Dell 8080 outage during
  the GPU window (`QWEN_DOWN`) and returned to `PRIMARY_HEALTHY` on its own after restore.
  Zotac2 tunnel is maintained by Razer scheduled task `U71_Zotac2_InklingBridge`
  (1-minute trigger, runs as SYSTEM, state Running, `ExitOnForwardFailure=yes`,
  `ServerAliveInterval=30`, `ServerAliveCountMax=3`); if ssh exits the next trigger
  restarts it. The task's wrapper is
  `C:\AI-MESH\hidden_wrappers\U71_Zotac2_InklingBridge_20261218T085042Z.cmd` (backup at
  `C:\Users\meshadmin\U71_Zotac2_InklingBridge.cmd.bak`); the key copy used by SYSTEM is
  OWNER/ACL-restricted to SYSTEM under `C:\Windows\System32\config\systemprofile\.ssh\`.
- **Exposure:** every listener added is loopback-only on the remote device inside an
  authenticated SSH session; no public listener, no new firewall rule, no unauthenticated
  endpoint, Docker/ports unchanged. Existing transport, keys, host pins and firewall
  configuration were reused.
- **Disclosure:** the Zotac2 reverse-forward tunnel + its 1-minute ensure task on Razer are
  new operational plumbing (needed because Zotacs cannot initiate connections to Razer/Dell
  by design); the transport/identity/firewall path is the verified existing one.

## 4. Claude Code integration (Phase 5)

- **Existing gateway reused:** `D:\AI_MODEL_LAB\U71_FUSION_V10\fusion_router.py` (the
  existing Anthropic-compatible Claude Code gateway, port 18790) extended to
  `fusion-v10.2-inkling` with a local-only `/inkling` route calling Dell
  `http://127.0.0.1:8080/v1/messages` with model forced to `inkling-2-mini-iq3s-200k`.
  `/inkling` has **no OpenRouter or paid Anthropic fallback**: if Dell/Inkling is down the
  client gets `overloaded_error`. Client `thinking` is dropped so the server's
  `reasoning-effort: max` applies; `--strict-mcp-config` with empty MCP config.
- **New launcher (Inkling):**
  `D:\AI_MODEL_LAB\U71_FUSION_V10\Start-Inkling-Claude.cmd` →
  `D:\AI_MODEL_LAB\U71_FUSION_V10\inkling_claude_launcher.py`. It verifies the 8080 identity
  before starting, starts/refreshes the router if needed, writes a session-local profile
  `D:\AI_MODEL_LAB\U71_FUSION_V10\profile_inkling` (`settings.json` with provider `env`,
  statusline; `.claude.json` seed), and launches
  `claude.exe --dangerously-skip-permissions --model inkling-2-mini-iq3s-200k
  --mcp-config empty_mcp.json --strict-mcp-config`.
  Session-local env: `ANTHROPIC_BASE_URL=http://127.0.0.1:18790/inkling`,
  `ANTHROPIC_MODEL`/small-fast/sonnet/haiku/opus = `inkling-2-mini-iq3s-200k`,
  `CLAUDE_CODE_MAX_OUTPUT_TOKENS=32768`, `API_TIMEOUT_MS=1800000`,
  `CLAUDE_CONFIG_DIR=profile_inkling`, telemetry/nonessential traffic disabled; no
  `ANTHROPIC_API_KEY`, no subscription login, no OpenRouter key in the launcher env.
- **Shortcuts** (original backed up at
  `D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\work\r61\backup_20261218_1200\desktop\Claude Code App.lnk`
  and `U71_FUSION_V10\backup\Claude Code App.Qwen.lnk`):
  - `C:\Users\DELL\OneDrive\Desktop\Claude Code App.lnk` → `cmd.exe /d /c "D:\AI_MODEL_LAB\U71_FUSION_V10\Start-Inkling-Claude.cmd"`.
  - `C:\Users\DELL\OneDrive\Desktop\Inkling 2 Mini - Claude Code.lnk` → same launcher.
  - Original Qwen launcher preserved untouched:
    `D:\AI_MODEL_LAB\U71_FUSION_V10\Start-Fusion.cmd`, `fusion_launcher.py`.
- **Permission bypass:** dedicated launcher passes `--dangerously-skip-permissions`;
  effective mode verified in the stream-json init event of both smoke tests:
  `"permissionMode":"bypassPermissions"` (global `~/.claude` settings not modified; no OS
  security control or managed policy changed; run as DELL, no elevation).
- **Smoke test FE (isolated `work\r61\smoke\fe`):** through the new launcher, Claude Code
  built a Task Board app (`src/index.html`, `src/app.js`, `src/style.css`), `build.mjs`
  producing `dist/`, and `act.js`; executed `node build.mjs` and real-browser
  `node browser_probe.mjs` (headless Chrome via CDP: typed, added two tasks, toggled done,
  cleared done). Result **PASS**: `act.ok: true`, `FE_INTERACTION_PASS` in `console.log`,
  `screenshot.png` (16,746 bytes) captured, 11 turns, 10 tool calls (Bash/Write/Read/Grep),
  exit 0, `is_error=false`, `bypassPermissions`. (The first full run also produced all
  artifacts and the passing probe but ended 529 after trying to *view* `screenshot.png` on
  a non-vision engine; the finalize pass without image read exited 0.)
- **Smoke test BE (isolated `work\r61\smoke\be`):** built a stdlib Python HTTP JSON API
  (`app.py`: GET /health, GET/POST /items, PATCH/DELETE /items/<id> with 400/404 validation)
  and `test_api.py` (8 unittest cases) and `REPORT.md`; wrote files via Write tool and ran
  tests via Bash. Result **PASS**: exit 0, `is_error=false`, 10 turns, 9 tool calls
  (Bash/Read/Write), `bypassPermissions`; independent re-run by engineer:
  `Ran 8 tests in 4.272s — OK`.
- **Known limitation:** the production engine runs without `--vision`; Claude Code cannot
  read image files (e.g., screenshots) as input. Text/code/frontend/backend work is
  unaffected.

## 5. Phase 1 fixes and rollback paths

- **Rollback-To-Qwen.ps1 fixed** (`prod\Rollback-To-Qwen.ps1`, backup in
  `work\r61\backup_20261218_1200\`): disables `\U71\U71_Inkling_Owner`; stops **both**
  `inkling_ctl_basalt.py stop` (actual active backend) and legacy `inkling_ctl.py stop`;
  **verifies** no listeners on 8080/18090 and no Inkling/Basalt/shim processes remain
  (up to 90 s) **before** renaming `MAINTENANCE.lock`; on verification failure it exits 1
  without releasing the lock or starting Qwen; only then starts the Qwen owner task and
  verifies Qwen identity. Parser errors: 0. The stop/release verification path was
  exercised by the R6.1 GPU window (controller stop freed 8080/18090).
- **Preserved:** llamAmpere R5 controller/wrapper/task XML/GGUF+LoRA unchanged with R5
  lifecycle 14/14 evidence; Qwen config/launcher pin hashes match, prior Qwen rollback
  27 s evidence preserved, `MAINTENANCE.lock` intact; one GPU engine; no competing
  supervisors (Qwen owner parked by lock).
- **Not re-executed live:** a full rollback to Qwen/llamAmpere was not run in R6.1 because
  Inkling must remain live; this is disclosed rather than claimed as a live re-drill.

## 6. Continuity, soak and rollback corrections

- **R6.1 GPU window:** owner task disabled, production stopped 12:09:20, two isolated
  qualifications on port 18093, production config switched to B, owner task re-enabled and
  triggered at 12:27:24 — ready in 14.2 s; verify 10/10. Soak sample 12:19:04 failed
  (health_code 0; GPU busy) — disclosed; 12:28:28 and 12:49:02 healthy. No other outage.
- **Corrections to R6 claims** (also in `docs/R61_CORRECTIONS.md`):
  1. **LoRA provenance** — the R6 statement that the pack "carries the same adaptation
     baked into the GSQ-RCO IQ3_S source GGUF" is not independently established. Correct
     statement: R5 llamAmpere ran the runtime `Inkling-2-Mini-opencode-adapted-lora-F16.gguf`
     via `--lora`; Basalt ran the source GGUF converted to `.basalt` with no runtime adapter;
     what is demonstrated is **behavioural parity on the 8-task suite** (5/8 identical pass
     set and identical wrong answers), not how the adaptation was produced.
  2. **Acceleration ≠ total task completion time** — +70.0%/+54.8% are decode-throughput
     gains (engine `tg` / request-level `completion/(wall−TTFT)`), not end-to-end wall-time
     speedups. Total task time includes cold prefill/TTFT (~114–123 s at 200K) and varies
     with output length; e.g. exact-200K C8 wall was 155 s with 3,274 output tokens. Do not
     read the decode percentages as total-time acceleration.

## 7. Evidence index (this directory)

- `config/r61-basalt-production.json` — production config template (reserve 1536).
- `results/r61_gpu_optimization.json`, `results/r61_resource_measurements.json` — config A/B
  qualification, per-request metrics, GPU/RAM/clocks/throttle sampling summaries.
- `results/r61_bridges.json` — Dell/Razer/Zotac verification, architecture, pin update,
  supervisor/auto-reconnect details.
- `results/r61_claude_code.json` — gateway, launcher, shortcuts, permissions, FE/BE smoke
  results with artifact hashes and tool-call sequences.
- `results/r61_rollback_fix.json` — rollback correction and preserved paths.
- `results/r61_production_verify.json`, `results/r61_deployment.json` — final 10/10
  acceptance, live state, soak/gap disclosure.
- `docs/R61_CORRECTIONS.md` — superseding corrections for two R6 statements.

Local sealed archive: `D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\evidence\R61_EVIDENCE_20261218.zip`
(self-validating: contains `SHA256SUMS.txt` covering every file; archive hashes in the chat
delivery block).
