param(
    [string]$LeasePath = '<R8>\work\r8_shortlist\maintenance_lease.json',
    [string]$LogPath   = '<R8>\work\r8_shortlist\logs\watchdog.log',
    [string]$JournalPath = '<R8>\work\r8_shortlist\journal\journal.jsonl',
    [string]$TaskPath = '\U71\',
    [string]$TaskName = 'U71_Inkling_Owner',
    [string]$HealthUrl = 'http://127.0.0.1:8080/health',
    [int]$HealthTimeoutSec = 120,
    [string]$CandidateRegex = 'work\\r8_shortlist\\(run_profile|bench_dflash2|preflight_dflash2|verify_restore|window_control)|r8_shortlist\\configs\\|r8_shortlist\\install\\bin\\basalt|A_IQ3S_DFLASH2|r8_dflash2\\(bench_dflash2|preflight_dflash2)',
    [switch]$DryRun
)
# R8 correction / DFlash2 recovery watchdog (idempotent, verified restore, candidate-only stop).
#  - Already-healthy production with an expired lease: disarms without restarting anything.
#  - Candidate processes/ports only: never touches production basalt.exe or 8080/18090/18790/18180.
#  - Restore only through scheduled task \U71\U71_Inkling_Owner; lease is disarmed only after /health verifies.
#  - On failure the lease stays armed=true so the next scheduled run retries.
$ErrorActionPreference = 'SilentlyContinue'
$script:NowIso = (Get-Date -Format o)

function Write-Journal([string]$event, [hashtable]$extra = @{}) {
    if (-not $JournalPath) { return }
    try {
        $dir = Split-Path -Parent $JournalPath
        if ($dir) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        $rec = [ordered]@{ ts = (Get-Date -Format 'yyyy-MM-ddTHH:mm:ss'); event = $event }
        foreach ($k in $extra.Keys) { $rec[$k] = $extra[$k] }
        Add-Content -LiteralPath $JournalPath -Value (($rec | ConvertTo-Json -Compress)) -Encoding UTF8
    } catch {}
}

function Write-Log([string]$msg) {
    if (-not $LogPath) { return }
    try {
        $dir = Split-Path -Parent $LogPath
        if ($dir) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        Add-Content -LiteralPath $LogPath -Value "$script:NowIso $msg" -Encoding UTF8
    } catch {}
}

function Test-ProductionHealthy {
    try {
        $h = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 5 -ErrorAction Stop
        return [bool]($h.status -eq 'ok' -and $h.loaded -eq $true -and $h.identity_verified -eq $true -and $h.model -eq 'inkling-2-mini-iq3s-200k' -and $h.max_context -eq 237568)
    } catch { return $false }
}

function Save-Lease($lease) {
    if ($DryRun) { return }
    $tmp = "$LeasePath.tmp"
    $lease | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $tmp -Encoding UTF8
    Move-Item -LiteralPath $tmp -Destination $LeasePath -Force
}

if (-not (Test-Path -LiteralPath $LeasePath)) { exit 0 }
try { $j = Get-Content -LiteralPath $LeasePath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop } catch {
    Write-Log 'LEASE_UNREADABLE (ignored; no action)'
    exit 0
}
if (-not $j.armed) { exit 0 }
$now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
try { $expires = [int64]$j.expires_epoch } catch { Write-Log 'LEASE_BAD_EXPIRY (ignored)'; exit 0 }
if ($now -le $expires) { exit 0 }

Write-Log 'LEASE_EXPIRED evaluating restore'
Write-Journal 'watchdog_lease_expired' @{ dry_run = [bool]$DryRun; expires_epoch = $expires }

if (Test-ProductionHealthy) {
    $j.armed = $false
    $j.restored_by_watchdog = $false
    $j.already_healthy = $true
    $j.restore_checked_utc = (Get-Date -Format o)
    Save-Lease $j
    Write-Log 'ALREADY_HEALTHY disarmed lease (no restart)'
    Write-Journal 'watchdog_already_healthy' @{ dry_run = [bool]$DryRun }
    exit 0
}

if ($DryRun) {
    Write-Log 'DRYRUN would stop candidate processes on port 18093 and start scheduled task'
    Write-Journal 'watchdog_dryrun_would_restore' @{ task = "$TaskPath$TaskName" }
    exit 0
}

# Stop only experimental candidate processes; exact regex + candidate port only, never production paths/ports.
$selfPid = $PID
$cands = @()
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.ProcessId -ne $selfPid -and (
        $_.Name -in @('bel-server.exe','bel-cli.exe') -or
        ($_.CommandLine -and $_.CommandLine -match $CandidateRegex)
    )
} | ForEach-Object { $cands += [int]$_.ProcessId }
try {
    Get-NetTCPConnection -State Listen -LocalPort 18093 -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique |
        ForEach-Object { if ($_ -ne $selfPid) { $cands += [int]$_ } }
} catch {}
foreach ($pidToStop in ($cands | Select-Object -Unique)) {
    try { Stop-Process -Id $pidToStop -Force -ErrorAction SilentlyContinue } catch {}
}
Start-Sleep -Milliseconds 500
# second pass catches children that were still starting/matching
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.ProcessId -ne $selfPid -and (
        $_.Name -in @('bel-server.exe','bel-cli.exe') -or
        ($_.CommandLine -and $_.CommandLine -match $CandidateRegex)
    )
} | ForEach-Object {
    try { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } catch {}
}
try {
    Get-NetTCPConnection -State Listen -LocalPort 18093 -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique |
        ForEach-Object { if ($_ -ne $selfPid) { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue } }
} catch {}

# Restore incumbent ONLY through its scheduled task (owner rule, hidden wrapper).
$task = Get-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Log "RESTORE_FAILED scheduled task $TaskPath$TaskName not found; keeping lease armed"
    Write-Journal 'watchdog_restore_failed' @{ reason = 'task_not_found' }
    exit 1
}
Enable-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -ErrorAction SilentlyContinue | Out-Null
$startRes = Start-ScheduledTask -TaskPath $TaskPath -TaskName $TaskName -ErrorAction SilentlyContinue
Write-Log "triggered $TaskPath$TaskName"

$healthy = $false
$deadline = (Get-Date).AddSeconds($HealthTimeoutSec)
while ((Get-Date) -lt $deadline) {
    if (Test-ProductionHealthy) { $healthy = $true; break }
    Start-Sleep -Seconds 2
}
if ($healthy) {
    $j.armed = $false
    $j.restored_by_watchdog = $true
    $j.restored_utc = (Get-Date -Format o)
    $j.restore_health_ok = $true
    Save-Lease $j
    Write-Log 'RESTORE_OK production healthy; lease disarmed'
    Write-Journal 'watchdog_restore_ok' @{ task = "$TaskPath$TaskName" }
    exit 0
} else {
    $j.restore_attempt_utc = (Get-Date -Format o)
    $j.restore_health_ok = $false
    Save-Lease $j
    Write-Log "RESTORE_FAILED production not healthy after $HealthTimeoutSec s; lease remains armed for retry"
    Write-Journal 'watchdog_restore_failed' @{ reason = 'health_timeout' }
    exit 1
}
