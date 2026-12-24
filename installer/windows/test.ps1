# Instala, usa, actualiza y desinstala de verdad. Lo ejecuta windows-exe.yml en
# un Windows limpio: NO en un equipo con LinguaMiner, que lo desinstala.
param([string]$Setup, [string]$Shots = "shots")
$ErrorActionPreference = "Stop"
$App = "$env:LOCALAPPDATA\Programs\LinguaMiner"
$Data = "$env:APPDATA\LinguaMiner"
$Links = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\LinguaMiner.lnk",
         (Join-Path ([Environment]::GetFolderPath("Desktop")) "LinguaMiner.lnk")
if (-not $env:CI) { throw "Solo en CI" }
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
  if ($Ok) { Write-Host "OK    $What" } else { Shot "fallo"; throw "FAIL  $What" }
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

Write-Host "-- Sin internet: avisa, y no deja iconos que no abren --"
$env:HTTPS_PROXY = "http://127.0.0.1:9"
$p = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=$Shots\sin-internet.log" -PassThru -Wait
Remove-Item Env:\HTTPS_PROXY
Assert ($p.ExitCode -eq 20) "codigo de salida 20 (dio $($p.ExitCode))"
foreach ($l in $Links) { Assert (-not (Test-Path $l)) "no crea $l" }

Write-Host "-- Instalar con el asistente, como lo haria una persona --"
$t = Get-Date
$p = Start-Process $Setup -ArgumentList "/LANG=es", "/LOG=$Shots\instalar.log" -PassThru
Start-Sleep 6
Shot "1-bienvenida"
$sh = New-Object -ComObject WScript.Shell
$w = Get-Process | Where-Object { $_.MainWindowTitle -match "LinguaMiner" } | Select-Object -First 1
Assert ($null -ne $w) "se abre el asistente"
[void]$sh.AppActivate($w.Id); Start-Sleep 1
$sh.SendKeys("{ENTER}")
foreach ($n in 1..60) {
  Start-Sleep 10
  if ($n -in 1, 3, 6) { Shot "2-descargando-$n" }
  if ((Test-Path "$App\.venv\Scripts\pythonw.exe") -and -not (Test-Path "$App\uv-cache")) { break }
}
Start-Sleep 5
Shot "3-terminado"
Write-Host ("tardo {0:n0} s" -f ((Get-Date) - $t).TotalSeconds)
Assert (Test-Path "$App\.venv\Scripts\pythonw.exe") "Python y las librerias en la carpeta de la app"
[void]$sh.AppActivate($w.Id); Start-Sleep 1
$sh.SendKeys("{ENTER}")
Assert ($p.WaitForExit(30000)) "el asistente se cierra"
Assert ($p.ExitCode -eq 0) "codigo de salida 0 (dio $($p.ExitCode))"
foreach ($l in $Links) { Assert (Test-Path $l) "acceso directo $l" }
Assert (Wait-App) "la app se abre sola y responde"
Start-Sleep 12
Shot "4-la-app"
$win = Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq "LinguaMiner" }
Get-Content "$Data\desktop.log" -Tail 15
Assert ($null -ne $win) "en su propia ventana, no en el navegador"
$mb = (Get-ChildItem $App -Recurse -Force | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("ocupa {0:n0} MB" -f $mb)

Write-Host "-- Actualizar: la app lanza el instalador y se cierra --"
$p = Start-Process $Setup -ArgumentList "/SILENT", "/NORESTART", "/UPDATE=1", "/LOG=$Shots\actualizar.log" -PassThru
Start-Sleep 5
Assert (-not $p.HasExited) "espera a que la app se cierre"
Stop-App
Assert ($p.WaitForExit(400000)) "termina"
Assert ($p.ExitCode -eq 0) "codigo de salida 0 (dio $($p.ExitCode))"
Assert (Wait-App) "la vuelve a abrir"

Write-Host "-- Con la app abierta y sin nadie delante, no toca nada --"
$p = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -PassThru -Wait
Assert ($p.ExitCode -ne 0) "se niega (codigo $($p.ExitCode))"
Stop-App
Start-Sleep 2

Write-Host "-- El primer minuto de uso --"
New-Item -ItemType Directory -Force "$App\scripts" | Out-Null
Copy-Item scripts\smoke_install.py, scripts\youtube_canary.py "$App\scripts"
Push-Location $App
$env:LINGUAMINER_DIR = "$env:RUNNER_TEMP\lm-data"; $env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe scripts\smoke_install.py
$smoke = $LASTEXITCODE
Remove-Item Env:\LINGUAMINER_DIR
Pop-Location
Remove-Item -Recurse -Force "$App\scripts"
Assert ($smoke -eq 0) "voz, transcripcion y YouTube"

Write-Host "-- Desinstalar --"
Start-Process "$App\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
foreach ($n in 1..30) { if (-not (Test-Path $App)) { break }; Start-Sleep 1 }
if (Test-Path $App) { Get-ChildItem $App -Force | Select-Object -First 10 }
Assert (-not (Test-Path $App)) "no deja nada en la carpeta de la app"
foreach ($l in $Links) { Assert (-not (Test-Path $l)) "quita $l" }
Assert (Test-Path "$Data\settings.json") "las palabras y los ajustes se quedan"
