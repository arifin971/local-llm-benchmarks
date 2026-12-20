#!/usr/bin/env python3
"""Maintenance-window control helpers (hidden, no visible windows, scheduled-task restore only)."""
import hashlib, json, os, subprocess, sys, time, urllib.request, urllib.error

CAMP = r"<R8>"
DF2 = os.path.join(CAMP, "work", "r8_shortlist")
PROD = os.path.join(CAMP, "prod")
LOGS = os.path.join(DF2, "logs")
JOURNAL = os.path.join(DF2, "journal", "journal.jsonl")
LEASE = os.path.join(DF2, "maintenance_lease.json")
SNAP = os.path.join(DF2, "pre_window_snapshot.json")
PY311 = os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Python\Python311\python.exe")
NO_WINDOW = 0x08000000
TASK_WD = "U71_R8Shortlist_RestoreWatchdog"
TASKS = [r"\U71\U71_Inkling_Owner", r"\U71\U71_Inkling_Soak"]
PROD_PACK = os.path.join(CAMP, "models", "A_IQ3S", "Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt")
DF2_PACK = os.path.join(CAMP, "models", "A_IQ3S_DFLASH2", "Inkling-2-Mini-GSQ-RCO-IQ3_S-DFlash2.basalt")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def append_journal(event, **kw):
    os.makedirs(os.path.dirname(JOURNAL), exist_ok=True)
    rec = {"ts": now(), "event": event}
    rec.update(kw)
    with open(JOURNAL, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def sha(p):
    if not os.path.isfile(p):
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest().upper()


def http_json(port, path, timeout=6):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except Exception as e:
        return 0, {"_error": repr(e)[:200]}


def run_hidden(cmd, timeout=240, env=None):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW, env=env)
    return r.returncode, r.stdout, r.stderr


def ps(cmd, timeout=120):
    return run_hidden(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd], timeout=timeout)


def ps_json(cmd, timeout=120):
    rc, so, se = ps(cmd, timeout)
    try:
        return json.loads(so) if so.strip() else None
    except Exception:
        return {"_raw": so.strip()[-400:], "_err": se.strip()[-300:], "_rc": rc}


def collect_state():
    st, health = http_json(8080, "/health")
    str_, router = http_json(18790, "/health")
    tasks = ps_json("Get-ScheduledTask | Where-Object { $_.TaskPath -in '\\U71\\','\\' -and $_.TaskName -match 'U71|R8' } | Select-Object TaskPath,TaskName,State | ConvertTo-Json -Compress")
    listeners = ps_json("Get-NetTCPConnection -State Listen -LocalPort 8080,18090,18093,18790,18180 -ErrorAction SilentlyContinue | Select-Object LocalPort,OwningProcess | Sort-Object LocalPort | ConvertTo-Json -Compress")
    procs = ps_json("Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('basalt.exe','python.exe','pythonw.exe','wscript.exe','powershell.exe','pwsh.exe') -and $_.CommandLine -match 'inkling_ctl_basalt|health_shim|basalt\\.exe|basalt serve|r8_dflash2' } | Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    lease = None
    if os.path.isfile(LEASE):
        try:
            lease = json.load(open(LEASE, encoding="utf-8"))
        except Exception as e:
            lease = {"_error": repr(e)}
    return {"at": now(), "health_http": st,
            "health": {k: (health or {}).get(k) for k in ("status", "loaded", "model", "max_context", "identity_verified")} if isinstance(health, dict) else health,
            "router_http": str_, "router": router, "scheduled_tasks": tasks, "listeners": listeners,
            "relevant_processes": procs, "lease": lease}


def cmd_snapshot():
    state = collect_state()
    paths = {
        "prod_pack": PROD_PACK,
        "dflash2_pack": DF2_PACK,
        "prod_config": os.path.join(PROD, "basalt_config_prod.json"),
        "prod_controller": os.path.join(PROD, "inkling_ctl_basalt.py"),
        "health_shim": os.path.join(PROD, "health_shim.py"),
        "launcher": r"<LAB>\U71_FUSION_V10\fusion_launcher.py",
        "rollback_qwen": os.path.join(PROD, "Rollback-To-Qwen.ps1"),
        "engine_bin": os.path.join(CAMP, "work", "r6", "basalt", "basalt-v0.7.2-ampere.1-windows-x64", "bin", "basalt.exe"),
        "config_A": os.path.join(DF2, "configs", "config_A_dspark8.json"),
        "config_B": os.path.join(DF2, "configs", "config_B_dflash2.json"),
    }
    hashes = {k: {"path": p, "sha256": sha(p), "bytes": os.path.getsize(p) if os.path.isfile(p) else None} for k, p in paths.items()}
    state["hashes"] = hashes
    json.dump(state, open(SNAP, "w", encoding="utf-8"), indent=1)
    append_journal("pre_window_snapshot", health_http=state["health_http"], prod_pack_sha256=hashes["prod_pack"]["sha256"],
                   dflash2_pack_sha256=hashes["dflash2_pack"]["sha256"])
    print(json.dumps(state, indent=1))


def cmd_state():
    print(json.dumps(collect_state(), indent=1))


def cmd_register_watchdog():
    os.makedirs(LOGS, exist_ok=True)
    cmd_path = os.path.join(DF2, "watchdog_hidden_shortlist.cmd")
    with open(cmd_path, "w", encoding="ascii", newline="\r\n") as f:
        f.write("@echo off\r\n")
        f.write('powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%s"'
                ' -LeasePath "%s" -LogPath "%s" -JournalPath "%s" -HealthTimeoutSec 120\r\n'
                % (os.path.join(DF2, "watchdog_restore.ps1"), LEASE, os.path.join(LOGS, "watchdog.log"), JOURNAL))
        f.write("exit /b %ERRORLEVEL%\r\n")
    ps_cmd = r"""
$ErrorActionPreference='Stop'
$name='%s'
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($existing) { Unregister-ScheduledTask -TaskName $name -Confirm:$false }
$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument '"C:\AI-MESH\run_hidden_rc.vbs" "%s"'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Days 2)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -User $env:USERNAME -RunLevel Limited | Out-Null
Start-Sleep -Seconds 2
Get-ScheduledTask -TaskName $name | Select-Object TaskName,State | ConvertTo-Json -Compress
""" % (TASK_WD, cmd_path)
    rc, so, se = ps(ps_cmd, timeout=90)
    info = {"registered_rc": rc, "stdout": so.strip(), "stderr": se.strip()[:500],
            "task": TASK_WD, "wrapper": cmd_path, "at": now()}
    # trigger a no-op run with lease disarmed to prove scheduler executes the hidden wrapper
    ps2 = r"Start-ScheduledTask -TaskName '%s'; Start-Sleep -Seconds 3; Get-ScheduledTaskInfo -TaskName '%s' | Select-Object LastRunTime,LastTaskResult,NumberOfMissedRuns | ConvertTo-Json -Compress" % (TASK_WD, TASK_WD)
    rc2, so2, se2 = ps(ps2, timeout=60)
    info["noop_test_rc"] = rc2; info["noop_test_out"] = so2.strip(); info["noop_test_err"] = se2.strip()[:300]
    json.dump(info, open(os.path.join(DF2, "watchdog_task_info.json"), "w", encoding="utf-8"), indent=1)
    append_journal("watchdog_task_registered", task=TASK_WD, hidden_wrapper=True, noop_test=so2.strip()[:300])
    print(json.dumps(info, indent=1))


def cmd_unregister_watchdog():
    ps_cmd = r"""
$name='%s'
$t = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($t) { Unregister-ScheduledTask -TaskName $name -Confirm:$false }
$t2 = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($t2) { 'STILL_PRESENT' } else { 'UNREGISTERED' }
""" % TASK_WD
    rc, so, se = ps(ps_cmd, timeout=60)
    append_journal("watchdog_task_unregistered", task=TASK_WD, result=so.strip())
    print(json.dumps({"rc": rc, "out": so.strip(), "err": se.strip()[:300]}))


def write_lease(obj):
    tmp = LEASE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, LEASE)


def cmd_arm_lease():
    minutes = float(sys.argv[2]) if len(sys.argv) > 2 else 45.0
    note = sys.argv[3] if len(sys.argv) > 3 else ""
    j = {"armed": True, "expires_epoch": int(time.time() + minutes * 60), "minutes": minutes,
         "note": note, "updated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "restored_by_watchdog": False}
    write_lease(j)
    append_journal("maintenance_lease_armed", expires_epoch=j["expires_epoch"], minutes=minutes, note=note)
    print(json.dumps(j))


def cmd_disarm_lease():
    note = sys.argv[2] if len(sys.argv) > 2 else ""
    j = {"armed": False, "expires_epoch": 0, "note": note,
         "updated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "restored_by_watchdog": False}
    write_lease(j)
    append_journal("maintenance_lease_disarmed", note=note)
    print(json.dumps(j))


def cmd_stop_production():
    # record task states then disable owner/soak so the 2-minute repeating owner task cannot restart production
    before = ps_json("Get-ScheduledTask -TaskPath '\\U71\\' -TaskName 'U71_Inkling_Owner','U71_Inkling_Soak' | Select-Object TaskName,State | ConvertTo-Json -Compress")
    for t in TASKS:
        path, name = t.rsplit("\\", 1)
        ps("Disable-ScheduledTask -TaskPath '%s\\' -TaskName '%s' | Out-Null" % (path, name))
    after_disable = ps_json("Get-ScheduledTask -TaskPath '\\U71\\' -TaskName 'U71_Inkling_Owner','U71_Inkling_Soak' | Select-Object TaskName,State | ConvertTo-Json -Compress")
    rc, so, se = run_hidden([PY311, os.path.join(PROD, "inkling_ctl_basalt.py"), "stop"], timeout=120)
    time.sleep(2)
    state = collect_state()
    append_journal("maintenance_window_opened", stop_rc=rc, stop_out=so.strip()[-500:], stop_err=se.strip()[-300:],
                   tasks_before=before, tasks_after_disable=after_disable, prod_health=state["health_http"])
    print(json.dumps({"stop_rc": rc, "stop_out": so.strip(), "stop_err": se.strip()[-500:],
                      "tasks_before": before, "tasks_after_disable": after_disable, "state": state}, indent=1))
    return 0 if rc == 0 and state["health_http"] == 0 else 1


def cmd_restore_production():
    for t in TASKS:
        path, name = t.rsplit("\\", 1)
        ps("Enable-ScheduledTask -TaskPath '%s\\' -TaskName '%s' | Out-Null" % (path, name))
    rc, so, se = ps("Start-ScheduledTask -TaskPath '\\U71\\' -TaskName 'U71_Inkling_Owner'", timeout=30)
    healthy = False
    t0 = time.time()
    health = None
    while time.time() - t0 < 240:
        st, h = http_json(8080, "/health", timeout=5)
        if st == 200 and h.get("loaded") is True and h.get("identity_verified") is True and h.get("model") == "inkling-2-mini-iq3s-200k" and h.get("max_context") == 237568:
            healthy = True; health = h; break
        time.sleep(3)
    state = collect_state()
    append_journal("production_restore", healthy=healthy, elapsed_s=round(time.time() - t0, 1),
                   start_rc=rc, start_err=se.strip()[:300], health_http=state["health_http"])
    print(json.dumps({"healthy": healthy, "elapsed_s": round(time.time() - t0, 1), "health": health,
                      "start_rc": rc, "start_out": so.strip()[-300:], "start_err": se.strip()[-300:],
                      "state": state}, indent=1))
    return 0 if healthy else 1


def main():
    cmd = sys.argv[1]
    fns = {"snapshot": cmd_snapshot, "state": cmd_state, "register_watchdog": cmd_register_watchdog,
           "unregister_watchdog": cmd_unregister_watchdog, "arm_lease": cmd_arm_lease,
           "disarm_lease": cmd_disarm_lease, "stop_production": cmd_stop_production,
           "restore_production": cmd_restore_production}
    if cmd not in fns:
        print("unknown command", cmd)
        return 2
    rc = fns[cmd]()
    return rc if isinstance(rc, int) else 0


if __name__ == "__main__":
    sys.exit(main())
