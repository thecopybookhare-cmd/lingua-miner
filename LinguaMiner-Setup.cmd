@echo off
rem LinguaMiner - instalador de doble clic para Windows.
rem
rem Baja el codigo con Git a tu carpeta de usuario y ejecuta el install.ps1 que
rem viene en esa copia. Git y uv salen de winget, el instalador de programas de
rem Microsoft. No baja scripts para ejecutarlos en memoria ni desactiva las
rem protecciones de PowerShell: asi se descargan muchos troyanos, y Windows
rem Defender bloqueaba este archivo por hacerlo igual.
rem
rem Solo ASCII: cmd.exe lee este archivo con la pagina de codigos OEM.
setlocal
title LinguaMiner setup
set "DEST=%USERPROFILE%\LinguaMiner"
if defined LINGUAMINER_HOME set "DEST=%LINGUAMINER_HOME%"
set "REPO=https://github.com/thecopybookhare-cmd/lingua-miner.git"
if defined LINGUAMINER_REPO set "REPO=%LINGUAMINER_REPO%"

echo Installing LinguaMiner. This takes a few minutes: keep this window open.
echo.

rem winget no refresca el PATH de esta ventana: las carpetas de Git van a mano.
set "PATH=%PATH%;%ProgramFiles%\Git\cmd;%LocalAppData%\Programs\Git\cmd"
where git >nul 2>nul
if not errorlevel 1 goto install
echo LinguaMiner needs Git, and it is not on this PC. Installing it with winget.
winget install --id Git.Git -e --source winget --accept-source-agreements --accept-package-agreements
where git >nul 2>nul
if not errorlevel 1 goto install
echo.
echo Git could not be installed. Get it from https://git-scm.com/download/win
echo and then double-click this file again.
echo.
pause
exit /b 1

:install
rem Todo lo que sigue va en un solo bloque. Al actualizar, git reemplaza este
rem mismo archivo mientras corre, y cmd.exe solo lee entero lo que va entre
rem parentesis.
(
  if exist "%DEST%\.git" (
    echo -- Updating your copy --
    git -C "%DEST%" pull --ff-only || echo Could not update. Continuing with the copy you have.
  ) else (
    echo -- Downloading LinguaMiner --
    git clone --depth 1 "%REPO%" "%DEST%"
  )
  if not exist "%DEST%\install.ps1" (
    echo.
    echo ERROR: LinguaMiner could not be downloaded to this folder:
    echo   "%DEST%"
    echo Check your connection. If that folder has something else, move it.
    echo.
    pause
    exit /b 1
  )
  powershell -NoProfile -ExecutionPolicy RemoteSigned -File "%DEST%\install.ps1"
  if errorlevel 1 (
    echo.
    pause
    exit /b 1
  )
  echo.
  echo You can close this window.
  pause
  exit /b 0
)
