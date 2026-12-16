# start-window.ps1 -- start Burhan's window and hand back its url, or say why not.
#
# Written for the CI jobs, and it fixes two things that were harness faults rather than
# product faults: a window started while the previous one had not exited yet, and a log
# file still held by the process that was just asked to close.
#
#   $url = ./tests/start-window.ps1 -Launcher "C:\...\Burhan.cmd" -Log "C:\...\ui.log" -Port 8811
#
# It waits until no burhan_ui.py process is left, launches the launcher through cmd the way
# Explorer does, and waits for the url line in the log. Every refusal prints its reason and
# the attempt number; the retries are bounded, so a real lock still ends as a real lock.

param(
    [Parameter(Mandatory = $true)][string]$Launcher,
    [Parameter(Mandatory = $true)][string]$Log,
    [int]$Port = 0,
    [int]$Attempts = 5,
    [int]$WaitSeconds = 30
)

function Get-AppProcesses {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and $_.CommandLine -match "burhan_ui\.py" }
}

# 1. the previous window has to be gone before the next one starts
for ($i = 0; $i -lt 60; $i++) {
    $running = Get-AppProcesses
    if (-not $running) { break }
    if ($i -eq 0) { Write-Host "waiting for the previous window to exit: $(($running | ForEach-Object { $_.ProcessId }) -join ', ')" }
    Start-Sleep -Milliseconds 500
}
$still = Get-AppProcesses
if ($still) {
    Write-Host "the previous window did not exit; stopping it: $(($still | ForEach-Object { $_.ProcessId }) -join ', ')"
    $still | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
}

# 2. a fresh log per launch, so a stale file cannot be mistaken for this launch's answer
if (Test-Path $Log) {
    try {
        Remove-Item $Log -Force -ErrorAction Stop
    } catch {
        Write-Host "the old log could not be removed yet ($($_.Exception.Message)); it will be ignored"
    }
}
if ($Port -gt 0) { $env:BURHAN_UI_PORT = "$Port" }
$env:BURHAN_UI_LOG = $Log
$cmd = Join-Path $env:SystemRoot "System32\cmd.exe"

for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
    Write-Host "launch attempt $attempt of $Attempts through $Launcher"
    & $cmd /c "`"$Launcher`""
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        Write-Host "  the launcher returned $code; waiting two seconds before trying again"
        Start-Sleep -Seconds 2
        continue
    }
    $url = $null
    for ($i = 0; $i -lt ($WaitSeconds * 2); $i++) {
        Start-Sleep -Milliseconds 500
        if (-not (Test-Path $Log)) { continue }
        try {
            $first = (Get-Content $Log -Raw -ErrorAction Stop).Trim().Split("`n")[0]
        } catch {
            Write-Host "  the log is not readable yet: $($_.Exception.Message)"
            continue
        }
        if ($first -match "^http://127\.0\.0\.1:\d+/\?k=") { $url = $first; break }
    }
    if ($url) {
        Write-Host "the window is open: $url"
        return $url
    }
    $tail = if (Test-Path $Log) { (Get-Content $Log -Raw) } else { "(no log at $Log)" }
    Write-Host "  attempt $attempt produced no url; the log says: $tail"
    Start-Sleep -Seconds 2
}

throw "the window did not open after $Attempts attempts; the launcher log is in $env:TEMP\burhan-start.log"
