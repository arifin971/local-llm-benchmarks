# Troubleshooting, Rollback and Known Limitations

## Health checks (no inference needed)

- `GET http://127.0.0.1:8080/health` must return `status: ok`, `loaded: true`, model id
  `qwen4-35b-a3b-gsq-rco-iq3_xxs`, `max_context: 224000` for the sealed deployment.
- `GET http://127.0.0.1:8080/v1/models` must list the same model id as loaded.
- If health hangs after launch, check the engine log for expert-cache filling (first start
  can take several minutes) before intervening.

## Port troubleshooting

- The runtime host binds the **profile-store port override**, which wins over the config
  `port` field. Symptoms: config says 8080 but the server answers on 8081 (or vice versa).
  Fix: `strata profile set <profile> port=<desired>` and verify with `strata profile show`.
- Only one server may occupy the GPU. Check both 8080 and 8081 before launching; stop the
  incumbent explicitly (verify the port is free) rather than co-loading.
- Stale runtime state files can make a relaunch fail with `FileExistsError` on the profile
  runtime JSON. Clear non-log `launch-<profile>*` state files in the Strata runtime
  directory after stopping the server, then relaunch.

## RAM guidance

- Qualification host: 32 GiB RAM. Sampler-minimum available RAM during long-context runs
  was 7.1–13 GiB for the winner under healthy host state; this host also exhibited
  transient collapses (available RAM falling below 1 GiB during long sessions in earlier
  campaigns) that abort long operations. Keep ≥6 GiB available as the acceptance gate,
  stop exclusive servers you do not need, and treat load-phase transients separately from
  steady-state task-phase minima when diagnosing.
- No external watchdog is used by the sealed deployment helper; RAM protection is the
  built-in sampler/health monitor during the supervised monitor window. For unattended
  operation, monitor `/health` from your supervisor of choice.

## Rollback

The supervised helper backs up the incumbent config before any switch and restores it on
failure. Manual rollback:

1. Stop the candidate server (verify its port is free).
2. Restore the backed-up incumbent launch config (and choices file if present) into the
   Strata launch directory; verify its SHA-256 against your recorded pre-deployment hash.
3. Clear stale runtime state for the incumbent profile (non-log files).
4. Relaunch the incumbent with its proven launch command/profile and verify
   `/health` + `/v1/models` again.
5. If automatic startup was repointed to the candidate, disable that scheduled task first
   (see below) to avoid dual-server GPU contention at next logon.

Supervised script form (dry-run unless explicitly confirmed):

```
python scripts/deploy_sealed.py --rollback --execute --confirm "DEPLOY WINNER" --port 8080
```

## Automatic startup (Windows)

Register a logon task once the sealed profile is installed, e.g. (adjust paths):

```
$action = New-ScheduledTaskAction -Execute "<python.exe>" `
  -Argument "-m strata_control.runtime --host <profile> --shutdown-timeout 30 --startup-wait 600" `
  -WorkingDirectory "<strata-terminal-dir>"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
Register-ScheduledTask -TaskName "<task-name>" -Action $action -Trigger $trigger `
  -Settings (New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 3650))
```

Remove it with `Unregister-ScheduledTask` before manually relaunching a different incumbent.

## Known limitations

- **Retained repeatability is limited.** The 900 s retained pass (901.8 s) was reproduced
  under the strict sealed argv, but attempts on this host also included a 733.5 s
  breach-stop and a co-resident collapse. Host RAM transients, not the model config alone,
  drive much of this variance.
- **Frontend generation variance is material.** The same prompt set produced different
  build/functional outcomes across runs (e.g. RF05 failed to build in the original run and
  passed in later generations). Frontend acceptance must always require a passing
  production build + Playwright checks for the specific generation being accepted.
- **Borderline coding task nondeterminism.** The business-days task (RQ08) flips
  pass/fail across identical-effective-settings runs; single-sample accuracy deltas of
  ±1 task should not be over-interpreted.
- **Spec-min-p launch args are inert** for native-pack MTP on this build (template forces
  0.5). Use per-request/config `sampling.strata_tune.spec_min_p` if experimenting, and
  verify in captured argv/logs before claiming an effect.
- **DFlash2 is unproven here.** No captured argv/log evidence of `--draft dflash2`
  activation was ever produced for the claimed DFlash2 runs (proven only as MTP spec6).
  Do not cite DFlash2 speeds for this configuration.
- **Vision:** qualification used text-only operation; screenshot-based visual assessment
  was packaged for external review where operator vision was unavailable.
