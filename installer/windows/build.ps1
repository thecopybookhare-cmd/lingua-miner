# Compila dist\LinguaMiner-Setup.exe. Necesita Windows con Inno Setup 6.3+ y Git.
#   powershell -File installer\windows\build.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\..")

# uv va dentro del instalador: version y huella fijadas, como las librerias en
# uv.lock. Para subirlo: https://github.com/astral-sh/uv/releases
$UvVersion = "0.14.0"
$UvSha256 = "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"

$Version = (Select-String -Path pyproject.toml -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
Write-Host "== LinguaMiner $Version =="

$Stage = "build\stage"
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force $Stage | Out-Null
# Solo lo que esta en git, y solo lo que la app usa
git archive --format=zip -o build\src.zip HEAD app static extension assets/AppIcon.ico pyproject.toml uv.lock LICENSE THIRD_PARTY_NOTICES.md README.md
if ($LASTEXITCODE -ne 0) { throw "git archive" }
Expand-Archive build\src.zip $Stage

$Zip = "build\uv-$UvVersion.zip"
if (-not (Test-Path $Zip)) {
  Invoke-WebRequest "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip" -OutFile $Zip
}
$Got = (Get-FileHash $Zip -Algorithm SHA256).Hash.ToLower()
if ($Got -ne $UvSha256) { throw "uv no es el esperado: $Got" }
Expand-Archive $Zip build\uv -Force
Copy-Item build\uv\uv.exe $Stage

# Las imagenes del asistente salen del icono: si cambia, cambian con el
Add-Type -AssemblyName System.Drawing
function New-WizardImage([int]$W, [int]$H, [int]$Icon, [string]$Color, [string]$Out) {
  $bmp = New-Object System.Drawing.Bitmap $W, $H, ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.InterpolationMode = "HighQualityBicubic"
  $g.Clear([System.Drawing.ColorTranslator]::FromHtml($Color))
  $img = [System.Drawing.Image]::FromFile((Resolve-Path assets\AppIcon-1024.png).Path)
  $g.DrawImage($img, [int](($W - $Icon) / 2), [int](($H - $Icon) / 2), $Icon, $Icon)
  $bmp.Save((Join-Path (Get-Location) $Out), [System.Drawing.Imaging.ImageFormat]::Bmp)
  $g.Dispose(); $img.Dispose(); $bmp.Dispose()
}
New-WizardImage 328 628 200 "#EFEDFB" "build\wizard.bmp"
New-WizardImage 138 140 120 "#FFFFFF" "build\wizard-small.bmp"

$Iscc = Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $Iscc) { $Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
& $Iscc "/DAppVersion=$Version" installer\windows\LinguaMiner.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup" }
Get-Item dist\LinguaMiner-Setup.exe | Select-Object Name, @{n="MB"; e={[math]::Round($_.Length / 1MB, 1)}}
