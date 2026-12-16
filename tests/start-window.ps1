# start-window.ps1 -- start Burhan's window and hand back its url, or say why not.
#
# Written for the CI jobs. It fixes three things that were harness faults rather than
# product faults: a window started while the previous one had not exited yet, a log file
# still held by the process that was just asked to close, and a launcher that was called
# in a way that never came back.
#
#   $url = ./tests/start-window.ps1 -Launcher "C:\...\Burhan.cmd" -Log "C:\...\ui.log" -Port 8811
#
# The launcher is started with Start-Process and given its own timeout. It used to be
# called as `& cmd /c "Burhan.cmd"`, which waits for everything the launcher started: the
# window it opened kept the call alive long after the launcher itself had exited, so the
# step sat there until the job's timeout and the panel never ran. Now a launch that does
# not return fails as a launch within -LaunchSeconds, and the window it may still have
# opened is checked for anyway, because the url in the log is the thing being waited on.
#
# When the launcher reports that a file is in use, it does not name the process holding
# it, so this prints the candidates: every process with that file on its command line,
# every burhan_ui.py process with the time it started, and whether the file can be opened
# for writing right now.
#
# It also waits until no burhan_ui.py process is left before it launches, and gives the
# launcher end-of-file on stdin so that a launcher which falls into its "python is not
# installed" path -- which ends with `pause` -- cannot wait for a keypress that never comes.

param(
    [Parameter(Mandatory = $true)][string]$Launcher,
    [Parameter(Mandatory = $true)][string]$Log,
    [int]$Port = 0,
    [int]$Attempts = 5,
    [int]$WaitSeconds = 30,
    [int]$LaunchSeconds = 20
)

function Get-AppProcesses {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and $_.CommandLine -match "burhan_ui\.py" }
}

function Get-HolderCandidates {
    param([string]$Path)
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -and
            $_.CommandLine.IndexOf($Path, [System.StringComparison]::OrdinalIgnoreCase) -ge 0
        }
}

function Show-FileHolders {
    param([string]$Path)
    Write-Host "  who could be holding $Path :"
    $named = $null
    try {
        $named = Get-HolderCandidates $Path
    } catch {
        Write-Host "    the process list could not be read: $($_.Exception.Message)"
    }
    if ($named) {
        foreach ($p in $named) {
            Write-Host ("    pid {0} {1} started {2}: {3}" -f $p.ProcessId, $p.Name, $p.CreationDate,
                        ($p.CommandLine -replace "\s+", " "))
        }
    } else {
        Write-Host "    no process has that file on its command line"
    }
    $apps = Get-AppProcesses
    if ($apps) {
        foreach ($p in $apps) {
            Write-Host ("    burhan_ui.py process: pid {0} started {1}" -f $p.ProcessId, $p.CreationDate)
        }
    } else {
        Write-Host "    no burhan_ui.py process is running"
    }
    # the lock itself, stated plainly: this is the same kind of open that failed
    try {
        $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::Append,
                                         [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
        $stream.Close()
        Write-Host "    opening it for writing works now, so whatever held it has let go"
    } catch {
        Write-Host "    opening it for writing fails: $($_.Exception.Message)"
    }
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

$startLog = $env:BURHAN_START_LOG
if (-not $startLog) { $startLog = Join-Path $env:TEMP "burhan-start.log" }
# pythonw's own output sits beside the launcher log, never inside it: the launcher has to
# be able to keep writing its log while the window it started is still running.
$pythonwLog = "$startLog.pythonw"
if ($Port -gt 0) { $env:BURHAN_UI_PORT = "$Port" }
$env:BURHAN_UI_LOG = $Log
$cmd = Join-Path $env:SystemRoot "System32\cmd.exe"
$noInput = Join-Path $env:TEMP "burhan-no-input.txt"
Set-Content -Path $noInput -Value "" -Encoding ASCII

for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
    # a fresh log per launch, so a stale file cannot be mistaken for this launch's answer
    foreach ($file in @($Log, $startLog, $pythonwLog)) {
        if (Test-Path $file) {
            try {
                Remove-Item $file -Force -ErrorAction Stop
            } catch {
                Write-Host "  $file could not be removed before the launch: $($_.Exception.Message)"
                Show-FileHolders $file
            }
        }
    }
    Write-Host "launch attempt $attempt of $Attempts through $Launcher"
    $out = Join-Path $env:TEMP "burhan-launch-$attempt.out"
    $err = Join-Path $env:TEMP "burhan-launch-$attempt.err"
    $launch = Start-Process -FilePath $cmd -ArgumentList "/c", "`"$Launcher`"" -PassThru -RedirectStandardInput $noInput -RedirectStandardOutput $out -RedirectStandardError $err
    $returned = $launch.WaitForExit($LaunchSeconds * 1000)
    if ($returned) {
        Write-Host "  the launcher returned $($launch.ExitCode)"
    } else {
        Write-Host "  the launcher did not return within $LaunchSeconds seconds (pid $($launch.Id) is still running). A launch that does not return is a failed launch; the window it may have opened is checked for next."
    }
    $said = ""
    foreach ($file in @($out, $err)) {
        if (Test-Path $file) {
            $text = Get-Content $file -Raw -ErrorAction SilentlyContinue
            if ($text -and $text.Trim()) {
                Write-Host "  launcher $(Split-Path $file -Leaf): $($text.Trim())"
                $said = $said + "`n" + $text
            }
        }
    }
    if ($said -match "being used by another process") {
        Show-FileHolders $startLog
        Show-FileHolders $Log
    }
    $url = $null
    for ($i = 0; $i -lt ($WaitSeconds * 2); $i++) {
        if (Test-Path $Log) {
            $raw = $null
            try { $raw = Get-Content $Log -Raw -ErrorAction Stop } catch { $raw = $null }
            if ($raw -and $raw.Trim()) {
                $first = $raw.Trim().Split("`n")[0]
                if ($first -match "^http://127\.0\.0\.1:\d+/\?k=") { $url = $first; break }
            }
        }
        Start-Sleep -Milliseconds 500
    }
    if ($url) {
        Write-Host "the window is open: $url"
        $who = Get-AppProcesses
        if ($who) { Write-Host "  the window's process: $(($who | ForEach-Object { $_.ProcessId }) -join ', ')" }
        if (-not $returned) { Write-Host "  the launcher was still running when the window opened; nothing waits on it from here" }
        return $url
    }
    Write-Host "  attempt $attempt produced no url"
    if (Test-Path $Log) { Write-Host "  the window log says: $((Get-Content $Log -Raw -ErrorAction SilentlyContinue))" } else { Write-Host "  (no window log at $Log)" }
    if (Test-Path $startLog) { Write-Host "  the launcher log says: $((Get-Content $startLog -Raw -ErrorAction SilentlyContinue))" } else { Write-Host "  (no launcher log at $startLog)" }
    if (Test-Path $pythonwLog) { Write-Host "  pythonw's own output: $((Get-Content $pythonwLog -Raw -ErrorAction SilentlyContinue))" }
    if (-not $returned -and -not $launch.HasExited) {
        Write-Host "  stopping the launcher wrapper, pid $($launch.Id); the window is a separate process"
        Stop-Process -Id $launch.Id -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2
}

throw "the window did not open after $Attempts attempts; the launcher log is in $startLog"
