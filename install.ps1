# install.ps1 -- one command, then the tool proves itself.
#
#   irm https://raw.githubusercontent.com/MohamedHasan211/burhan/main/install.ps1 | iex
#
# It downloads the repository archive, extracts it to a temporary folder, and
# runs install.py from there, which copies the tool to %USERPROFILE%\burhan and
# runs the installed copy's self-test. If the self-test fails, this script exits
# with 1 and says so; it never reports a success it did not see.
#
#   -Offline   do not touch the network; use the files next to this script
#   -Target    install somewhere other than %USERPROFILE%\burhan

param(
  [switch]$Offline,
  [string]$Target = ""
)

$ErrorActionPreference = "Stop"
$repo = "MohamedHasan211/burhan"
$archive = "https://codeload.github.com/$repo/zip/refs/heads/main"
$temp = Join-Path $env:TEMP ("burhan-install-" + [guid]::NewGuid().ToString("N"))

function Fail($message) {
  Write-Host ""
  Write-Host "failed: $message" -ForegroundColor Red
  exit 1
}

$python = (Get-Command python -ErrorAction SilentlyContinue)
if (-not $python) {
  Write-Host "python is not on PATH."
  if ($Offline) {
    Fail "python is needed and -Offline was given, so nothing was downloaded. Install Python 3 from python.org and run this again."
  }
  Write-Host "opening the Python download page; install it, then run this command again."
  Start-Process "https://www.python.org/downloads/windows/"
  Fail "python is not installed yet."
}

if ($Offline) {
  $here = Split-Path -Parent $MyInvocation.MyCommand.Path
  if (-not (Test-Path (Join-Path $here "install.py"))) {
    Fail "install.py is not next to this script. Extract the repository first, then run: powershell -ExecutionPolicy Bypass -File install.ps1 -Offline"
  }
  $source = $here
} else {
  Write-Host "downloading $repo ..."
  try {
    Invoke-WebRequest -Uri $archive -OutFile "$temp.zip" -UseBasicParsing
  } catch {
    Fail "could not download the archive: $($_.Exception.Message)"
  }
  Expand-Archive -Path "$temp.zip" -DestinationPath $temp -Force
  $source = Get-ChildItem -Path $temp -Directory | Select-Object -First 1
  if (-not $source) { Fail "the archive did not contain a folder." }
  $source = $source.FullName
}

$installArgs = @((Join-Path $source "install.py"))
if ($Target -ne "") { $installArgs += @("--target", $Target) }
& python @installArgs
if ($LASTEXITCODE -ne 0) { Fail "install.py exited with $LASTEXITCODE" }

if (Test-Path $temp) { Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path "$temp.zip") { Remove-Item "$temp.zip" -Force -ErrorAction SilentlyContinue }

Write-Host ""
Write-Host "done. open a new terminal and run:  burhan doctor" -ForegroundColor Green
