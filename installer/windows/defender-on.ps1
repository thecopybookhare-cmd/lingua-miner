# Turns Microsoft Defender on in GitHub Actions the way it is on a home PC. GitHub
# ships it turned off.
#
# Sample submission stays on, as Windows has it by default: without it "block at
# first sight" does not work, and that is what judges a file nobody has seen yet.
# With it off, a check here said "No threats." of an installer that a person's
# Windows blocked. The only files here are the ones built from this repository.
$ErrorActionPreference = "Stop"
if (-not $env:CI) { throw "Only in CI" }
$Mp = "$env:ProgramFiles\Windows Defender\MpCmdRun.exe"

Remove-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows Advanced Threat Protection' -Name ForceDefenderPassiveMode -ErrorAction SilentlyContinue
(Get-MpPreference).ExclusionPath | Where-Object { $_ } | ForEach-Object { Remove-MpPreference -ExclusionPath $_ }
& $Mp -SignatureUpdate
# On some machines it takes a while to start: asked for until it is on
foreach ($n in 1..12) {
  Set-MpPreference -DisableRealtimeMonitoring $false -DisableScriptScanning $false -DisableBehaviorMonitoring $false -DisableIOAVProtection $false -DisableBlockAtFirstSeen $false -MAPSReporting Advanced -SubmitSamplesConsent SendSafeSamples -PUAProtection Enabled
  if ((Get-MpComputerStatus).RealTimeProtectionEnabled) { break }
  Write-Host "Defender is still off ($n)"
  Start-Sleep 10
}
if (-not (Get-MpComputerStatus).RealTimeProtectionEnabled) { throw "Defender is still off" }

# Without the cloud a clean result proves nothing: better to fail
& $Mp -ValidateMapsConnection
if ($LASTEXITCODE -ne 0) { throw "Defender can't reach Microsoft's cloud (code $LASTEXITCODE)" }

$now = Get-MpPreference
Write-Host "Cloud: $($now.MAPSReporting)  samples: $($now.SubmitSamplesConsent)  first sight off: $($now.DisableBlockAtFirstSeen)"
exit 0
