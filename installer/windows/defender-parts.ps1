# Runs the installer, and each of its pieces, as files just downloaded from the
# internet, and says which one Defender blocks and with what name. After
# defender-on.ps1. Fails only if the installer itself is blocked.
param([string]$Dist = "dist")
$ErrorActionPreference = "Stop"
if (-not $env:CI) { throw "Only in CI" }

$Silent = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART"
$Parts = @(
  @{ File = "bare-setup.exe"; Params = $Silent; Good = 0 },
  @{ File = "no-uv-setup.exe"; Params = $Silent; Good = 0 },
  @{ File = "uv.exe"; Params = "--version"; Good = 0 },
  # With no internet it unpacks, runs uv, and ends with code 20
  @{ File = "LinguaMiner-Setup.exe"; Params = $Silent; Good = 20 }
)
$Results = foreach ($part in $Parts) {
  $dir = Join-Path $env:USERPROFILE "Downloads\$($part.File -replace '\.exe$')"
  New-Item -ItemType Directory -Force $dir | Out-Null
  $exe = Join-Path $dir $part.File
  $since = Get-Date
  $ran = $false
  try {
    Copy-Item (Join-Path $Dist $part.File) $exe
    # The mark Windows puts on a download: first sight only looks at those
    Set-Content -LiteralPath $exe -Stream Zone.Identifier -Value "[ZoneTransfer]", "ZoneId=3"
    $info = New-Object System.Diagnostics.ProcessStartInfo $exe, $part.Params
    # Not through the shell: SmartScreen would open its window, and nobody is here
    $info.UseShellExecute = $false
    $info.EnvironmentVariables["HTTPS_PROXY"] = "http://127.0.0.1:9"
    $p = [System.Diagnostics.Process]::Start($info)
    if ($p.WaitForExit(180000)) {
      $ran = $p.ExitCode -eq $part.Good
      $said = "ended with code $($p.ExitCode)"
    } else {
      $p.Kill()
      $said = "did not end in 3 minutes"
    }
  } catch { $said = $_.Exception.GetBaseException().Message }
  Start-Sleep 20
  $found = @(Get-MpThreatDetection | Where-Object { $_.InitialDetectionTime -ge $since })
  $names = @($found | ForEach-Object { $id = $_.ThreatID; (Get-MpThreat | Where-Object { $_.ThreatID -eq $id }).ThreatName } | Sort-Object -Unique)
  $found | ForEach-Object { $_.Resources } | ForEach-Object { Write-Host "  $($part.File): $_" }
  [pscustomobject]@{
    File = $part.File
    Blocked = ($found.Count -gt 0) -or -not $ran
    Threat = $names -join ", "
    Said = $said
    SHA256 = (Get-FileHash (Join-Path $Dist $part.File)).Hash.ToLower()
  }
}
$Results | Format-List
if (($Results | Where-Object { $_.File -eq "LinguaMiner-Setup.exe" }).Blocked) { exit 1 }
exit 0
