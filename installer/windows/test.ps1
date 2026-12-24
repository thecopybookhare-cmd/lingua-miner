# Instala, usa, actualiza y desinstala de verdad. Lo ejecuta windows-exe.yml en
# un Windows limpio: NO en un equipo con LinguaMiner, que lo desinstala.
param([string]$Setup, [string]$Shots = "shots")
$ErrorActionPreference = "Stop"
$App = "$env:LOCALAPPDATA\Programs\LinguaMiner"
$Data = "$env:APPDATA\LinguaMiner"
$Links = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\LinguaMiner.lnk",
         (Join-Path ([Environment]::GetFolderPath("Desktop")) "LinguaMiner.lnk")
if (-not $env:CI) { throw "Only in CI" }
New-Item -ItemType Directory -Force $Shots | Out-Null
$Shots = (Resolve-Path $Shots).Path
Add-Type -AssemblyName System.Windows.Forms, System.Drawing

function Shot([string]$Name) {
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
  $bmp.Save("$Shots\$Name.png")
}
function Assert([bool]$Ok, [string]$What) {
  if ($Ok) { Write-Host "OK    $What" } else { Shot "failure"; throw "FAIL  $What" }
}
function Wait-App([int]$Secs = 120) {
  $t = Get-Date
  while (((Get-Date) - $t).TotalSeconds -lt $Secs) {
    try { if ((Invoke-WebRequest http://127.0.0.1:8977/api/health -TimeoutSec 3 -UseBasicParsing).StatusCode -eq 200) { return $true } } catch { }
    Start-Sleep 1
  }
  return $false
}
function Stop-App {
  Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$App\*" } | Stop-Process -Force
}

Write-Host "-- No internet: it says so and leaves no icon that cannot open --"
$env:HTTPS_PROXY = "http://127.0.0.1:9"
$p = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=$Shots\offline.log" -PassThru -Wait
Remove-Item Env:\HTTPS_PROXY
Assert ($p.ExitCode -eq 20) "exit code 20 (got $($p.ExitCode))"
foreach ($l in $Links) { Assert (-not (Test-Path $l)) "does not create $l" }

Write-Host "-- Install with the wizard, as a person would --"
$t = Get-Date
$p = Start-Process $Setup -ArgumentList "/LANG=es", "/LOG=$Shots\install.log" -PassThru
Start-Sleep 6
Shot "1-welcome"
$sh = New-Object -ComObject WScript.Shell
$w = Get-Process | Where-Object { $_.MainWindowTitle -match "LinguaMiner" } | Select-Object -First 1
Assert ($null -ne $w) "the wizard opens"
[void]$sh.AppActivate($w.Id); Start-Sleep 1
$sh.SendKeys("{ENTER}")
foreach ($n in 1..60) {
  Start-Sleep 10
  if ($n -in 1, 3, 6) { Shot "2-downloading-$n" }
  if ((Test-Path "$App\.venv\Scripts\pythonw.exe") -and -not (Test-Path "$App\uv-cache")) { break }
}
Start-Sleep 5
Shot "3-finished"
Write-Host ("took {0:n0} s" -f ((Get-Date) - $t).TotalSeconds)
Assert (Test-Path "$App\.venv\Scripts\pythonw.exe") "Python and the libraries in the app folder"
[void]$sh.AppActivate($w.Id); Start-Sleep 1
$sh.SendKeys("{ENTER}")
Assert ($p.WaitForExit(30000)) "the wizard closes"
Assert ($p.ExitCode -eq 0) "exit code 0 (got $($p.ExitCode))"
foreach ($l in $Links) { Assert (Test-Path $l) "shortcut $l" }
Assert (Wait-App) "the app opens by itself and answers"
Start-Sleep 12
Shot "4-the-app"
$win = Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq "LinguaMiner" }
Get-Content "$Data\desktop.log" -Tail 15
Assert ($null -ne $win) "in its own window, not in the browser"
$mb = (Get-ChildItem $App -Recurse -Force | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("takes up {0:n0} MB" -f $mb)

Write-Host "-- Update: the app starts the installer and closes --"
$p = Start-Process $Setup -ArgumentList "/SILENT", "/NORESTART", "/UPDATE=1", "/LOG=$Shots\update.log" -PassThru
Start-Sleep 5
Assert (-not $p.HasExited) "waits until the app closes"
Stop-App
Assert ($p.WaitForExit(400000)) "finishes"
Assert ($p.ExitCode -eq 0) "exit code 0 (got $($p.ExitCode))"
Assert (Wait-App) "opens it again"

Write-Host "-- With the app open and nobody there, it touches nothing --"
$p = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -PassThru -Wait
Assert ($p.ExitCode -ne 0) "it refuses (code $($p.ExitCode))"
Stop-App
Start-Sleep 2

Write-Host "-- The first minute of use --"
New-Item -ItemType Directory -Force "$App\scripts" | Out-Null
Copy-Item scripts\smoke_install.py, scripts\youtube_canary.py "$App\scripts"
Push-Location $App
$env:LINGUAMINER_DIR = "$env:RUNNER_TEMP\lm-data"; $env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe scripts\smoke_install.py
$smoke = $LASTEXITCODE
Remove-Item Env:\LINGUAMINER_DIR
Pop-Location
Remove-Item -Recurse -Force "$App\scripts"
Assert ($smoke -eq 0) "voice, transcription and YouTube"

Write-Host "-- Uninstall --"
Start-Process "$App\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
foreach ($n in 1..30) { if (-not (Test-Path $App)) { break }; Start-Sleep 1 }
if (Test-Path $App) { Get-ChildItem $App -Force | Select-Object -First 10 }
Assert (-not (Test-Path $App)) "leaves nothing in the app folder"
foreach ($l in $Links) { Assert (-not (Test-Path $l)) "removes $l" }
Assert (Test-Path "$Data\settings.json") "words and settings stay"
