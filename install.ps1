# LinguaMiner - install on Windows (PowerShell).
# No need to install Python or ffmpeg by hand: uv provides Python and
# static-ffmpeg downloads ffmpeg by itself. Run with:
#   powershell -ExecutionPolicy Bypass -File install.ps1
# The texts the user sees are in ASCII: PowerShell 5.1 reads .ps1 files without
# a BOM as ANSI and turned accents into garbage.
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

# 4) shortcut in the Start menu (with its own icon)
try {
  $StartDir = [Environment]::GetFolderPath('StartMenu')
  $Lnk = Join-Path $StartDir "Programs\LinguaMiner.lnk"
  $Shell = New-Object -ComObject WScript.Shell
  $Sc = $Shell.CreateShortcut($Lnk)
  $Sc.TargetPath = (Join-Path (Get-Location) "run.bat")
  $Sc.WorkingDirectory = (Get-Location).Path
  $Sc.IconLocation = (Join-Path (Get-Location) "assets\AppIcon.ico")
  $Sc.Description = "LinguaMiner - mine languages from video"
  $Sc.Save()
  Write-Host "Shortcut created: Start menu > LinguaMiner"
} catch { Write-Host "WARNING: could not create the shortcut ($_)" }

Write-Host ""
Write-Host "Done! Start it with:  .\run.bat   (or from the Start menu > LinguaMiner)"
Write-Host "Optional: install Anki (https://apps.ankiweb.net) + the AnkiConnect add-on (2055492159)."
Write-Host "When the app opens, pick the language you're learning: it downloads what that language needs."
