# Downloads the installer, and each of its pieces, the way a browser does, runs
# them, and says which one Defender blocks and with what name. After
# defender-on.ps1. Fails only if the installer itself, or it in a zip, is blocked.
param([string]$Dist = "dist")
$ErrorActionPreference = "Stop"
if (-not $env:CI) { throw "Only in CI" }

# When a download ends, the browser hands the file to Windows (IAttachmentExecute),
# which marks it as coming from the internet and has the antivirus scan it. A file
# can be thrown away there, before anybody opens it.
Add-Type @"
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("73DB1241-1E85-4581-8E4F-A81E1D0F8C57"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IAttachmentExecute {
  void SetClientTitle([MarshalAs(UnmanagedType.LPWStr)] string title);
  void SetClientGuid(ref Guid guid);
  void SetLocalPath([MarshalAs(UnmanagedType.LPWStr)] string path);
  void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string name);
  void SetSource([MarshalAs(UnmanagedType.LPWStr)] string source);
  void SetReferrer([MarshalAs(UnmanagedType.LPWStr)] string referrer);
  [PreserveSig] int CheckPolicy();
  void Prompt(IntPtr window, int prompt, out int action);
  [PreserveSig] int Save();
}
public static class Download {
  public static int Finish(string path, string source) {
    var type = Type.GetTypeFromCLSID(new Guid("4125DD96-E03A-4103-8F70-E0597D803B9C"));
    var file = (IAttachmentExecute)Activator.CreateInstance(type);
    try {
      var client = new Guid("5C0F6B0E-2B0B-4C0A-9C55-6B8E0A6C7A11");
      file.SetClientGuid(ref client);
      file.SetLocalPath(path);
      file.SetSource(source);
      return file.Save();
    } finally { Marshal.ReleaseComObject(file); }
  }
}
"@
$From = "https://github.com/thecopybookhare-cmd/lingua-miner/releases"

$Silent = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART"
$Parts = @(
  @{ File = "bare-setup.exe"; Params = $Silent; Good = 0 },
  @{ File = "no-uv-setup.exe"; Params = $Silent; Good = 0 },
  @{ File = "uv.exe"; Params = "--version"; Good = 0 },
  # With no internet it unpacks, runs uv, and ends with code 20
  @{ File = "guard-setup.exe"; Params = $Silent; Good = 20 },
  @{ File = "LinguaMiner-Setup.exe"; Params = $Silent; Good = 20 },
  # As it is sent to somebody in a chat. Only downloaded
  @{ File = "LinguaMiner-Setup.zip" }
)
Compress-Archive (Join-Path $Dist "LinguaMiner-Setup.exe") (Join-Path $Dist "LinguaMiner-Setup.zip") -Force
$Results = foreach ($part in $Parts) {
  $dir = Join-Path $env:USERPROFILE "Downloads\$($part.File -replace '\.exe$')"
  New-Item -ItemType Directory -Force $dir | Out-Null
  $exe = Join-Path $dir $part.File
  # Now: if Defender blocks it, it may take this one away too
  $hash = (Get-FileHash (Join-Path $Dist $part.File)).Hash.ToLower()
  $since = Get-Date
  $ran = $false
  try {
    Copy-Item (Join-Path $Dist $part.File) $exe
    $saved = [Download]::Finish($exe, $From)
    if ($saved -ne 0 -or -not (Test-Path $exe)) { throw ("thrown away when its download ended (0x{0:X8})" -f $saved) }
    # First sight only looks at files with the mark, and a server may not put it
    Set-Content -LiteralPath $exe -Stream Zone.Identifier -Value "[ZoneTransfer]", "ZoneId=3"
    if (-not $part.Params) {
      $ran = $true
      $said = "downloaded"
    } else {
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
    SHA256 = $hash
  }
}
$Results | Format-List
if ($Results | Where-Object { $_.File -like "LinguaMiner-Setup.*" -and $_.Blocked }) { exit 1 }
exit 0
