# Installs as a person without administrator rights, which is how it goes at home.
# GitHub's own user is an administrator, and Windows trusts the folder links one of
# those makes: that is why an installer that couldn't download Python on a normal PC
# passed every check here (os error 448, see RedirectionGuard in LinguaMiner.iss).
param([string]$Setup)
$ErrorActionPreference = "Stop"
if (-not $env:CI) { throw "Only in CI" }
$Name = "lm-plain"
$Pass = ConvertTo-SecureString ("Aa1!" + [guid]::NewGuid().ToString("N")) -AsPlainText -Force
New-LocalUser $Name -Password $Pass | Out-Null
Add-LocalGroupMember Users $Name
$Who = New-Object System.Management.Automation.PSCredential "$env:COMPUTERNAME\$Name", $Pass
$Dir = "$env:PUBLIC\lm"
New-Item -ItemType Directory -Force $Dir | Out-Null
icacls $Dir /grant "${Name}:(OI)(CI)M" | Out-Null
Copy-Item $Setup "$Dir\Setup.exe"
# Start-Process hands down the folders of whoever calls it, and in the administrator's
# TEMP this person can't write
@"
@echo off
set "USERNAME=$Name"
set "USERPROFILE=C:\Users\$Name"
set "HOMEPATH=\Users\$Name"
set "APPDATA=C:\Users\$Name\AppData\Roaming"
set "LOCALAPPDATA=C:\Users\$Name\AppData\Local"
set "TEMP=C:\Users\$Name\AppData\Local\Temp"
set "TMP=C:\Users\$Name\AppData\Local\Temp"
if not exist "%TEMP%" mkdir "%TEMP%"
"$Dir\Setup.exe" %*
exit /b %ERRORLEVEL%
"@ | Set-Content "$Dir\setup.cmd" -Encoding ascii

function Install([string]$Log, [string[]]$More) {
  $p = Start-Process "$env:SystemRoot\System32\cmd.exe" -Credential $Who -LoadUserProfile -WorkingDirectory $Dir -PassThru `
    -ArgumentList (@("/c", "$Dir\setup.cmd", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=$Dir\$Log") + $More)
  $null = $p.Handle                              # without it there is no exit code
  # not -Wait: that also waits for the app, which it opens at the end
  if (-not $p.WaitForExit(900000)) { throw "the installer doesn't finish" }
  if (-not (Test-Path "$Dir\$Log")) { throw "the installer didn't even start (exit code $($p.ExitCode))" }
  return $p.ExitCode
}

Write-Host "-- With the guard on it fails: this check does see the problem --"
$code = Install "guard.log" @("/REDIRECTIONGUARD")
$seen = Select-String "$Dir\guard.log" -Pattern "os error 448" -SimpleMatch -Quiet
if ($code -ne 20 -or -not $seen) {
  Get-Content "$Dir\guard.log" -Tail 40
  throw "FAIL  it should have failed with os error 448 (exit code $code)"
}
Write-Host "OK    os error 448"

Write-Host "-- As it is handed out --"
$code = Install "plain.log" @()
if ($code -ne 0) { Get-Content "$Dir\plain.log" -Tail 40; throw "FAIL  exit code $code" }
Write-Host "OK    installs"
foreach ($n in 1..120) {
  try { if ((Invoke-WebRequest http://127.0.0.1:8977/api/health -TimeoutSec 3 -UseBasicParsing).StatusCode -eq 200) { Write-Host "OK    the app opens and answers"; exit 0 } } catch { }
  Start-Sleep 1
}
throw "FAIL  the app doesn't answer"
