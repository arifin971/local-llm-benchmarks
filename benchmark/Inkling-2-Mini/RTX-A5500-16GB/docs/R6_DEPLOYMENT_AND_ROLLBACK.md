# R6 — Deployment verification, recovery drill, soak disclosure and rollback

Additive to R5. Describes the production state after the R6 cutover to Basalt-Ampere
and how to roll back to either previous configuration.

## 1. Deployed state

| Item | Value |
|---|---|
| Primary engine | Basalt-Ampere v0.7.2-ampere.1, windows-x64, sm86 |
| Pack | `Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt`, 12,838,863,837 bytes, SHA-256 `DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526` (matches R6 seal and work copy) |
| Config | `kv nvfp4`, `spec 8` (DSpark grafted from official `mtp.safetensors`), `max-context 237568`, `reasoning-effort max`, alias `inkling-2-mini-iq3s-200k` |
| Endpoint | health shim `127.0.0.1:8080` → engine `127.0.0.1:18090`; legacy alias `u71-c3g-ud-iq1-m-ebin-0211` accepted and rewritten |
| Controller | `prod\inkling_ctl_basalt.py` (pack-hash identity gate, port-holder adoption, tree-kill, crash-loop budget 3 engine starts/hour, stale-readiness-state fix) |
| Owner task | `\U71\U71_Inkling_Owner`, state Ready, 2-minute repetition, action `wscript.exe "C:\AI-MESH\run_hidden_rc.vbs" "C:\AI-MESH\hidden_wrappers\U71_Inkling_Owner_Basalt.cmd"` |
| Wrapper | `C:\AI-MESH\hidden_wrappers\U71_Inkling_Owner_Basalt.cmd` → `inkling_ctl_basalt.py ensure` |
| Live processes at seal | guard 41116, engine 21036 (ready), shim 37364, public 8080 ready; started via the scheduled task at 11:11:16–11:11:22 |
| Backup of pre-change state | `D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\backups\r6_cutover_20261218\` (task XMLs, controllers, configs, wrappers, incident state) |
| Qwen maintenance lock | `D:\AI_MODEL_LAB\QWEN_PRODUCTION_OWNER\MAINTENANCE.lock` present (113 bytes), preserved |

Production lifecycle is only run through the scheduled task. `inkling_ctl_basalt.py start`
from an interactive/agent shell was observed to die with the shell job object and is not
used for production.

## 2. Acceptance — 10/10 PASS

`python prod\verify_production.py --label r6_basalt_live_final2`
(evidence `results/r6_production_verify.json`, raw copy
`prod\evidence\production_verify_r6_basalt_final.json`):

| gate | result |
|---|---|
| health_loaded | PASS — `status=ok, loaded=true` |
| health_identity | PASS — `identity_verified=true`, pack path/alias match |
| health_context | PASS — `max_context=237568` |
| models_alias | PASS — `["inkling-2-mini-iq3s-200k"]` |
| props_n_ctx | PASS — `237568` |
| chat_plain | PASS — `READY` (2,048-token cap; see note below) |
| sse_incremental | PASS — 44 deltas, first 0.689 s, last 0.897 s |
| tool_call | PASS — `u71_service_restart({"service":"ingest-api"})` |
| tool_result_continuation | PASS — HTTP 200, restarted confirmation |
| legacy_name_accepted | PASS — HTTP 200 served `inkling-2-mini-iq3s-200k` |

Note: R5 `chat_plain` and `soak_probe` used a 16/24-token cap, which on Basalt's
thinking-first template dedicates the entire cap to thinking and returns empty content
(auto answer-room). Both probes were changed to a realistic 2,048-token cap with the
rationale documented in code; real U71 calls use 32,768. This is engine behaviour, not
a defect.

## 3. Lifecycle — 14/14 PASS on the final controller

`python prod\selftest_lifecycle_basalt.py --label r6_basalt_final --ports 8081 18092`
(evidence `results/r6_lifecycle.json`). Run on test ports with an isolated state dir
while production was disabled; production was restored through the scheduled task
immediately after (ready in 12.2 s) and re-verified 10/10.

| gate | result |
|---|---|
| port_collision_engine_not_started | PASS — guard waits for the 12 GB pack identity hash (GUARD_START at 24 s), then FAILCLOSED |
| cold_start | PASS — boot 48.2 s, after_s 10.0 s, identity verified |
| status_engine_and_shim_alive | PASS |
| health_contract | PASS |
| alias_is_actual_model_name | PASS |
| legacy_model_name_accepted | PASS |
| context_capacity_200k_plus_32k | PASS — 237,568 |
| sse_incremental | PASS — 44 deltas, 0.21 s spread |
| tool_call_emit | PASS |
| tool_result_continuation | PASS |
| engine_crash_recovery | PASS — old 41560 → new 19748, 11 s |
| shim_crash_recovery | PASS — old 9364 → new 37276, 3 s |
| stale_pid_not_trusted | PASS — adopted 19748, no double start |
| stop_releases_ports | PASS — engine and public ports free, engine list empty |

Earlier runs on the same controller family: `r6_basalt2` 14/14 (fixed port-collision
observation window), `r6_basalt_live` 14/14 (canonical ports 8081/18092).

## 4. Supervisor recovery drill and incident disclosure

Final clean drill on the fixed controller (`results/r6_supervisor_recovery.json`):

| drill | killed PID | observed down after | recovery | new PID | guard PID unchanged | public ready |
|---|---:|---:|---:|---:|---|---|
| engine_crash | 36652 | 1.9 s | **12.7 s** | 13212 | yes (11392) | yes |
| shim_crash (actual 8080 listener) | 36904 | 0.01 s | **0.5 s** | 12720 | yes (11392) | yes |

**Incident (fully disclosed):** during the first recovery drill at 10:46–10:47 the engine
was killed twice within two minutes (the first script mis-timed recovery because the shim
still served cached health for a moment). The guard's designed crash-loop budget
(max 3 engine starts per hour) engaged at 10:47:23. A controller bug then kept a stale
`engine_state.json` (`not_ready_since`) across the backoff; when the oldest start entry
aged out at 11:01:29, the guard spawned a fresh engine but on the next cycle read the
stale timestamp, declared `ENGINE_WEDGED (loading percent=None)` after 3 s, and killed it,
re-exhausting the budget. Production on 8080 was down from ~10:47:20 to 11:05:52.

Fix applied to `prod\inkling_ctl_basalt.py` (pre-fix copy kept as
`prod\backups\r6_cutover_20261218\inkling_ctl_basalt.py.prefix`):

- `spawn_engine()` clears `state\engine_state.json` before a new engine starts;
- the `RESTART_BUDGET_EXHAUSTED` branch also clears it so no stale clock survives backoff.

Recovery and validation after the fix:

1. Guard stopped with the controller, `starts.json` and `engine_state.json` reset
   (incident copies preserved in the backup directory), owner task triggered.
2. Guard 11392 started at 11:05:52; engine 36652 and shim 42788 healthy; `verify_production`
   10/10 PASS (`r6_basalt_live_fixed`).
3. Clean recovery drill at 11:07: engine recovery 12.7 s, shim recovery 0.5 s, guard PID
   unchanged; 10/10 PASS (`r6_basalt_live_final`), soak sample 11:09:09 healthy.
4. Final controller lifecycle 14/14 (`r6_basalt_final`) in a short isolated window
   11:09:47–11:11:28; production restored via the scheduled task at 11:11:16–11:11:22
   (guard 41116, engine 21036, shim 37364); 10/10 PASS (`r6_basalt_live_final2`).

Basalt has been continuously live since 11:11:28.

## 5. Soak disclosure (honest timeline)

`\U71\U71_Inkling_Soak` is Ready with a 30-minute repetition and was kept enabled/ready
throughout. `prod\logs\soak.jsonl` has 28 samples up to 11:09:09 (plus 11:19:00 after this
window); only 5 were healthy before 11:19: `22:19:05`, `22:49:01`, `23:19:01` (R5
llamAmpere), `10:34:17` and `11:09:09` (Basalt). Gaps/failures and why:

| soak timestamp(s) | result | cause |
|---|---|---|
| 22:19–23:19 (17 Dec) | healthy (3 samples) | R5 production live |
| 23:49 | health_code 0 | R6 GPU window: R5/Basalt benchmark runs, production stopped |
| 00:19, 00:49 | health_code 0 | Basalt finals window (GPU busy) |
| 01:19, 01:49, 02:19, 02:49 | health_code 0 | NInfer finals + Basalt sustained run window |
| 03:19 through 09:49 (14 samples) | health_code 0 | production intentionally down between benchmark windows while NInfer/sustained were graded |
| 10:19 | health_code 0 | pre-cutover, production stopped |
| 10:34:17 | **healthy** | Basalt live (chat_ok true) |
| 10:49:01 | HTTP 503 | recovery-drill outage (crash-loop budget + stale-state bug) |
| 11:09:09 | **healthy** | after fix, chat_ok true |
| 11:19:00 | **healthy** (post-final-window) | Basalt live |
| 11:09:47–11:11:28 | no sample (not scheduled) | final lifecycle window; restored 11:11:28 |

Uptime percentage over the whole log is therefore low by design (benchmark campaign);
it is not presented as availability evidence. The soak probe content check was updated
from 16 to 2,048 max tokens for the same thinking-first reason as `chat_plain`.

## 6. Bridge compatibility

`C:\AI-MESH\state\bridge_monitor.json` at seal time:
`path_active = SECONDARY_LAN`, `tunnel_up = true`, `dell_8080 = inkling-2-mini-iq3s-200k`,
`razer_18180 = 200`, `alert = ""`. The tunnel forwards Razer `127.0.0.1:18180` to Dell
`127.0.0.1:8080`; the OpenAI-compatible contract, health shape, streaming, tools and the
legacy model name are verified through 8080 (10/10 acceptance above).

## 7. Rollback procedures (three recoverable configurations)

`results/r6_rollback_verification.json` records hashes and evidence.

### 7.1 Config 2 — llamAmpere R5 (Inkling, prior production)

The R5 stack is untouched and pre-qualified:
`prod\inkling_ctl.py` SHA-256 `90A5040D84964DA134C48C47215BF1584742067CD151BC74F65CD15517CDB51D`
(pinned model SHA `8A351537...D62AA4CB`, model file present 11,425,259,648 bytes, LoRA
present `D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_20261216\models\Inkling-2-Mini-opencode-adapted-lora-F16.gguf`,
26,752,000 bytes); original wrapper `C:\AI-MESH\hidden_wrappers\U71_Inkling_Owner.cmd`
present (SHA-256 `CC0496CE...F52F3CC`); original task XML backed up. R5 activation
lifecycle evidence `prod\evidence\lifecycle_r5_activation.json`: **14/14 PASS** (2026-12-17
21:13) with the same controller and ports 8081/18092. A live re-run of the R5 stack while
Basalt occupied 15.6 GB of the 16 GB card was not possible without another GPU window;
the rollback path is the unchanged R5-qualified stack plus the task-action restore below.

```powershell
# 1) disable owner supervisor and stop Basalt (authorized rollback window)
Disable-ScheduledTask -TaskName U71_Inkling_Owner -TaskPath \U71\
python D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\inkling_ctl_basalt.py stop
# 2) point the owner task back at the R5 wrapper
Set-ScheduledTask -TaskName U71_Inkling_Owner -TaskPath \U71\ -Action (
  New-ScheduledTaskAction -Execute wscript.exe -Argument '"C:\AI-MESH\run_hidden_rc.vbs" "C:\AI-MESH\hidden_wrappers\U71_Inkling_Owner.cmd"')
Enable-ScheduledTask -TaskName U71_Inkling_Owner -TaskPath \U71\
Start-ScheduledTask -TaskName U71_Inkling_Owner -TaskPath \U71\
# 3) wait for health (loaded, ctx 237568, identity_verified) and verify 10/10
python D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\verify_production.py --label r5_rollback
```

### 7.2 Config 3 — Qwen 3.8 (incumbent before R5)

Executed and verified earlier in the same campaign: `prod\evidence\rollback_to_qwen.json`
(2026-12-17T21:26:50+04:00) — task disabled, Inkling stopped, lock released, Qwen owner
task started, health `loaded=True ctx=262144 model=u71-c3g-ud-iq1-m-ebin-0211`,
`rollback_verified=true`, elapsed 27 s. The script `prod\Rollback-To-Qwen.ps1`
(SHA-256 `FE483EE61332798877C32B48F543B88FA620B6623784CC4A49CACE9E106AE125`) is unchanged;
the Qwen config and launcher hashes match the Qwen owner pins
(`9B07397F...CB595A` and `906230F1...A8AD2`). The Qwen owner task stays parked while
`D:\AI_MODEL_LAB\QWEN_PRODUCTION_OWNER\MAINTENANCE.lock` exists, as required.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File D:\AI_MODEL_LAB\DELL_NEXTGEN_SLM_R4_20261217\prod\Rollback-To-Qwen.ps1
```

This disables the Inkling owner task, stops the Inkling stack, renames the maintenance
lock, starts `\U71\U71_Qwen_Owner_System` and verifies the Qwen identity on 8080.

### 7.3 Config 1 — Basalt (current)

To return from either rollback to Basalt: stop the other controller, set the owner task
action back to `C:\AI-MESH\hidden_wrappers\U71_Inkling_Owner_Basalt.cmd` (backup copy in
`prod\backups\r6_cutover_20261218\U71_Inkling_Owner_Basalt.cmd`), re-create the maintenance
lock if Qwen released it (keep Qwen parked), enable and trigger the task, verify 10/10.
