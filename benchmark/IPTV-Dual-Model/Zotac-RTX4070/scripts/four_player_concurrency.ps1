# Four-player + Qwen4 concurrency probe.
#
# Starts four real-time 1080p decode loops, sends four concurrent Qwen4
# requests, samples free RAM every second and reports the 8 GiB gate.  It
# never restarts or stops Qwen4; the HTTP endpoint is read-only.
#
# The published benchmark run also had the private 16-case vision screen and
# two RCA cases running.  Those need the private harness and recordings; this
# script reproduces the player + Qwen4 + resource-sampling core.
param(
    [Parameter(Mandatory = $true)] [string] $Root,
    [Parameter(Mandatory = $true)] [string] $Ffmpeg,
    [Parameter(Mandatory = $true)] [string[]] $Clips,
    [int] $Seconds = 150,
    [string] $QwenUrl = 'http://127.0.0.1:8080',
    [string] $QwenModel = 'qwen4-35b-a3b-gsq-rco-iq3_xxs',
    [string] $Python = 'python',
    [string] $OutDir = 'results'
)
$ErrorActionPreference = 'Stop'
if ($Clips.Count -lt 4) { throw 'pass four clips (one per player)' }
$OutDir = Join-Path $Root $OutDir
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$samples = Join-Path $OutDir 'four_player_samples.jsonl'
$summaryPath = Join-Path $OutDir 'four_player_summary.json'
Remove-Item $samples -ErrorAction SilentlyContinue
$nvidia = 'C:\Windows\System32\nvidia-smi.exe'

$players = @()
for ($i = 0; $i -lt 4; $i++) {
    $clip = $Clips[$i]
    if (-not (Test-Path $clip)) { throw "missing clip: $clip" }
    $args = "-nostdin -loglevel error -stream_loop -1 -re -i `"$clip`" -t $Seconds -f null -"
    $players += Start-Process -FilePath $Ffmpeg -ArgumentList $args -PassThru -WindowStyle Hidden
}
Start-Sleep -Seconds 3
$alive = @($players | Where-Object { -not $_.HasExited }).Count
if ($alive -lt 4) { throw "only $alive/4 players alive" }

$sampler = Start-Job -ScriptBlock {
    param($samples, $nvidia, $seconds)
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) {
        $c = Get-Counter '\Memory\Available MBytes','\Memory\Committed Bytes','\Memory\Commit Limit','\Memory\Pages/sec','\Processor(_Total)\% Processor Time' -SampleInterval 1 -MaxSamples 1 -ErrorAction SilentlyContinue
        $g = (& $nvidia --query-gpu=memory.used,utilization.gpu,temperature.gpu --format=csv,noheader) -join ';'
        $llama = (Get-Process llama-server -ErrorAction SilentlyContinue | Measure-Object WorkingSet64 -Sum).Sum
        $qwen = (Get-Process strata -ErrorAction SilentlyContinue | Measure-Object WorkingSet64 -Sum).Sum
        $ff = @(Get-Process ffmpeg -ErrorAction SilentlyContinue).Count
        $obj = [ordered]@{
            t = (Get-Date).ToString('o'); gpu = $g; ffmpeg = $ff
            llama_ws_mb = [math]::Round($llama / 1MB, 0)
            qwen_ws_mb = [math]::Round($qwen / 1MB, 0)
        }
        foreach ($s in $c.CounterSamples) {
            $name = ($s.Path -split '\\')[-1]
            $obj[$name] = [math]::Round($s.CookedValue, 2)
        }
        ($obj | ConvertTo-Json -Compress) | Add-Content -Path $samples
    }
} -ArgumentList $samples, $nvidia, ($Seconds + 5)

$qwen = Start-Process -FilePath $Python -ArgumentList @(
    (Join-Path $PSScriptRoot 'measure_qwen4.py'),
    '--n', '4', '--base-url', $QwenUrl, '--model', $QwenModel,
    '--out', (Join-Path $OutDir 'qwen4_under_load.json')
) -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $OutDir 'qwen4_load.log') -RedirectStandardError (Join-Path $OutDir 'qwen4_load.err.log')
$qwen.WaitForExit()

$deadline = (Get-Date).AddSeconds($Seconds + 10)
while ((Get-Date) -lt $deadline -and @($players | Where-Object { -not $_.HasExited }).Count -gt 0) {
    Start-Sleep -Seconds 2
}
foreach ($p in $players) { if (-not $p.HasExited) { $p.Kill() } }
$null = Wait-Job $sampler -Timeout 20
$null = Receive-Job $sampler
Remove-Job $sampler -Force

$rows = @(Get-Content $samples | ForEach-Object { $_ | ConvertFrom-Json })
$free = @($rows | ForEach-Object { [double]$_.'Available MBytes' })
$commit = @($rows | ForEach-Object { [double]$_.'Committed Bytes' })
$limit = @($rows | ForEach-Object { [double]$_.'Commit Limit' })
$pages = @($rows | ForEach-Object { [double]$_.'Pages/sec' })
$cpu = @($rows | ForEach-Object { [double]$_.'% Processor Time' })
$gpuMem = @($rows | ForEach-Object { [double](($_.gpu -split ',')[0] -replace '[^0-9.]', '') })
$gpuUtil = @($rows | ForEach-Object { [double](($_.gpu -split ',')[1] -replace '[^0-9.]', '') })
$gpuTemp = @($rows | ForEach-Object { [double](($_.gpu -split ',')[2] -replace '[^0-9.]', '') })
$llama = @($rows | ForEach-Object { [double]$_.llama_ws_mb })
$qwenWs = @($rows | ForEach-Object { [double]$_.qwen_ws_mb })
$minFree = ($free | Measure-Object -Minimum).Minimum
$sorted = $free | Sort-Object
$summary = [ordered]@{
    samples = $rows.Count
    players = 4
    playback_seconds = $Seconds
    qwen_exit_code = $qwen.ExitCode
    free_ram_mib_min = $minFree
    free_ram_mib_p50 = $sorted[[int]($sorted.Count / 2)]
    gate_mib = 8192
    gate = $(if ($minFree -ge 8192) { 'PASS' } else { 'FAIL' })
    committed_mib_max = [math]::Round((($commit | Measure-Object -Maximum).Maximum) / 1MB, 0)
    commit_limit_mib = [math]::Round((($limit | Measure-Object -Maximum).Maximum) / 1MB, 0)
    pages_per_sec_max = ($pages | Measure-Object -Maximum).Maximum
    cpu_pct_max = ($cpu | Measure-Object -Maximum).Maximum
    gpu_used_mib_max = ($gpuMem | Measure-Object -Maximum).Maximum
    gpu_util_pct_max = ($gpuUtil | Measure-Object -Maximum).Maximum
    gpu_temp_c_max = ($gpuTemp | Measure-Object -Maximum).Maximum
    llama_ws_mib_max = ($llama | Measure-Object -Maximum).Maximum
    qwen_ws_mib_max = ($qwenWs | Measure-Object -Maximum).Maximum
}
$summary | ConvertTo-Json -Depth 4 | Tee-Object -FilePath $summaryPath
