# The pieces of LinguaMiner-Setup.exe on their own, for defender-parts.ps1 to tell
# which one Defender dislikes. After build.ps1. They are never published.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\..")
$Iscc = Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $Iscc) { $Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }

function New-Setup([string]$Name, [string]$Source) {
  # Inno resolves relative paths from where the .iss is
  $iss = "build\$Name.iss"
  Set-Content $iss @"
[Setup]
AppName=LinguaMiner check
AppVersion=1
DefaultDirName={localappdata}\Programs\$Name
PrivilegesRequired=lowest
Uninstallable=no
OutputDir=..\dist
OutputBaseFilename=$Name
[Files]
$Source
"@
  & $Iscc /Q $iss
  if ($LASTEXITCODE -ne 0) { throw "Inno Setup: $Name" }
}

# An installer with one text file: what Inno Setup itself gets
New-Setup "bare-setup" 'Source: "..\LICENSE"; DestDir: "{app}"'
# Our files without the program inside
New-Setup "no-uv-setup" 'Source: "stage\*"; Excludes: "uv.exe"; DestDir: "{app}"; Flags: recursesubdirs'
Copy-Item build\stage\uv.exe dist\uv.exe
Get-Item dist\bare-setup.exe, dist\no-uv-setup.exe, dist\uv.exe | Select-Object Name, Length
