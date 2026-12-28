# LinguaMiner - install on Windows (PowerShell).
# No need to install Python or ffmpeg by hand: uv provides Python and
# static-ffmpeg downloads ffmpeg by itself. LinguaMiner-Setup.cmd runs it, with
# -Open: it opens the app at the end.
# The texts the user sees are in ASCII: PowerShell 5.1 reads .ps1 files without
# a BOM as ANSI and turned accents into garbage.
param([switch]$Open)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Write-Host "== LinguaMiner install (Windows) =="

# $ErrorActionPreference does NOT abort when an external program fails: it only
# affects cmdlets. Without looking at $LASTEXITCODE, a failing `uv` went
# unnoticed and the install ended saying "done" with the app broken.
function Assert-Ok([string]$What) {
  if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "ERROR: $What failed (code $LASTEXITCODE)." -ForegroundColor Red
    Write-Host "The install stops here. Please paste the lines above in"
    Write-Host "https://github.com/thecopybookhare-cmd/lingua-miner/issues"
    exit 1
  }
}

# 0) Windows locks the files of a program while it is open: updating with the app
# open would leave the libraries half changed.
function Test-AppOpen {
  [bool](Get-Process python, pythonw -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith("$PSScriptRoot\.venv", "OrdinalIgnoreCase") })
}
if (Test-AppOpen) {
  Write-Host "LinguaMiner is open. Close it and this continues by itself..." -ForegroundColor Yellow
  while (Test-AppOpen) { Start-Sleep 1 }
}

# 1) uv (Python manager; installed by itself if missing)
# With winget, not by downloading the uv script to run it: that is what sets off
# Windows Defender (it flags it as a trojan).
function Update-Path {
  # winget doesn't refresh this window's PATH. If it can't create its link in
  # WinGet\Links, it adds the package folder to the user's PATH: that is why it
  # is reread. ~\.local\bin is where this installer used to leave it.
  $env:Path = "$env:USERPROFILE\.local\bin;" + $env:Path + ";" +
              [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
              [Environment]::GetEnvironmentVariable("Path", "User") + ";" +
              "$env:LOCALAPPDATA\Microsoft\WinGet\Links"
}
Update-Path
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "-- Installing uv --"
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    winget install --id astral-sh.uv -e --source winget --accept-source-agreements --accept-package-agreements
    Update-Path
  }
  if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host ""
    Write-Host "ERROR: uv could not be installed." -ForegroundColor Red
    Write-Host "Install it from https://docs.astral.sh/uv/getting-started/installation/"
    Write-Host "and then run this installer again."
    exit 1
  }
}

# 2) environment + dependencies with the exact versions of uv.lock: the same
# combination that passed the tests, not the latest released today. That is how
# PyAV 19 (#8) and the yt-dlp with the 403 (#9) slipped in. uv installs Python
# 3.12 if needed. --inexact: don't delete the packages the app installs in the
# venv (the ones the Japanese, Chinese and Russian spaCy models ask for).
# Models are no longer downloaded here: the first-run wizard first asks which
# language you study. Before, everyone downloaded the Catalan ones.
Write-Host "-- Installing dependencies --"
uv sync --frozen --inexact --no-dev --python 3.12
Assert-Ok "installing the dependencies"

# 3) startup check
# If the app can't even be imported, the window came up blank and the user had
# no way of knowing why. Better to fail here, with the error in front.
Write-Host "-- Checking that the app starts --"
.\.venv\Scripts\python.exe -c "from app.main import app"
if ($LASTEXITCODE -ne 0) {
  Write-Host ""
  Write-Host "ERROR: the install finished but the app doesn't start." -ForegroundColor Red
  Write-Host "The error is right above. Please paste it in"
  Write-Host "https://github.com/thecopybookhare-cmd/lingua-miner/issues"
  exit 1
}
Write-Host "   ok"

# 4) icons in the Start menu and on the desktop, like any other program. pythonw
# has no black window; run.bat is still there for whoever wants the browser.
$Pythonw = Join-Path $PSScriptRoot ".venv\Scripts\pythonw.exe"
$Shell = New-Object -ComObject WScript.Shell
foreach ($Place in 'Programs', 'Desktop') {
  try {
    $Icon = $Shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath($Place)) "LinguaMiner.lnk"))
    $Icon.TargetPath = $Pythonw
    $Icon.Arguments = "-m app.desktop"
    $Icon.WorkingDirectory = $PSScriptRoot
    $Icon.IconLocation = (Join-Path $PSScriptRoot "assets\AppIcon.ico")
    $Icon.Description = "LinguaMiner"
    $Icon.Save()
  } catch { Write-Host "WARNING: could not create the icon in $Place ($_)" }
}

Write-Host ""
Write-Host "Done! LinguaMiner is on your desktop and in the Start menu." -ForegroundColor Green
if ($Open) {
  Write-Host "It is opening now."
  Start-Process $Pythonw -ArgumentList "-m", "app.desktop" -WorkingDirectory $PSScriptRoot
}
