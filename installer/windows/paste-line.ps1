# Pastes in PowerShell the line that the guide gives for Windows, read from the guide
# itself, and checks what it leaves. Only the address changes: this checkout, so that
# what is tried is what is about to be published. After defender-on.ps1.
$ErrorActionPreference = "Stop"
if (-not $env:CI) { throw "Only in CI" }
$Line = @(Get-Content docs\install-guide.md | Where-Object { $_ -like "winget install --id Git.Git*" })
if ($Line.Count -ne 1) { throw "the guide has $($Line.Count) lines for Windows" }
$Line = $Line[0].Replace("https://github.com/thecopybookhare-cmd/lingua-miner", "`"$PWD`"")
Write-Host $Line
git switch -q -C pasted                          # a clone of a loose commit can't update
$App = "$HOME\LinguaMiner"
$Icons = "Programs", "Desktop" | ForEach-Object { Join-Path ([Environment]::GetFolderPath($_)) "LinguaMiner.lnk" }

function Assert([bool]$Ok, [string]$What) {
  if ($Ok) { Write-Host "OK    $What" } else { throw "FAIL  $What" }
}
function Get-App { Get-Process python, pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$App\*" -or $_.Path -like "*\uv\python\*" } }
function Paste {
  # What is typed in the window: the line, and Enter for "press any key"
  Set-Content "$env:RUNNER_TEMP\typed.txt" $Line, "", "exit" -Encoding ascii
  $p = Start-Process powershell -ArgumentList "-NoLogo" -NoNewWindow -PassThru -RedirectStandardInput "$env:RUNNER_TEMP\typed.txt"
  $null = $p.Handle
  # not -Wait: that also waits for the app, which it opens at the end
  if (-not $p.WaitForExit(900000)) { throw "FAIL  the line doesn't finish" }
}
function Wait-App {
  foreach ($n in 1..120) {
    try { if ((Invoke-WebRequest http://127.0.0.1:8977/api/health -TimeoutSec 3 -UseBasicParsing).StatusCode -eq 200) { return $true } } catch { }
    Start-Sleep 1
  }
  return $false
}

$t = Get-Date
Paste
Write-Host ("took {0:n0} s" -f ((Get-Date) - $t).TotalSeconds)
Assert (Test-Path "$App\.venv\Scripts\pythonw.exe") "Python and the libraries in the app folder"
foreach ($i in $Icons) { Assert (Test-Path $i) "icon $i" }
Assert (Wait-App) "the app opens by itself and answers"
Get-App | Stop-Process -Force
Start-Sleep 3

Write-Host "-- From the icon, another day --"
Start-Process $Icons[1]
Assert (Wait-App) "the icon opens it"
Get-App | Stop-Process -Force
Start-Sleep 3

Write-Host "-- The same line again: it updates --"
git -C $App reset -q --hard HEAD~1
Paste
Assert ((git -C $App rev-parse HEAD) -eq (git rev-parse HEAD)) "it has the latest version"
Assert (Wait-App) "and it opens"
Get-App | Stop-Process -Force
