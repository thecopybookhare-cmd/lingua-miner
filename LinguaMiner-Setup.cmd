@echo off
rem LinguaMiner - installer for Windows: the line in the guide ends here.
rem
rem Downloads the code with Git to your user folder and runs the install.ps1 that
rem comes in that copy. Git and uv come from winget, Microsoft's program
rem installer. It does not download scripts to run them in memory or disable
rem PowerShell protections: that is how many trojans are downloaded, and Windows
rem Defender blocked this file for doing the same.
rem
rem ASCII only: cmd.exe reads this file with the OEM code page.
setlocal
title LinguaMiner setup
set "DEST=%USERPROFILE%\LinguaMiner"
rem In a copy of LinguaMiner, that copy: the line in the guide runs it from there.
if exist "%~dp0.git" for %%I in ("%~dp0.") do set "DEST=%%~fI"
if defined LINGUAMINER_HOME set "DEST=%LINGUAMINER_HOME%"
set "REPO=https://github.com/thecopybookhare-cmd/lingua-miner.git"
if defined LINGUAMINER_REPO set "REPO=%LINGUAMINER_REPO%"

echo Installing LinguaMiner. This takes a few minutes: keep this window open.
echo.

rem winget doesn't refresh this window's PATH: the Git folders are added by hand.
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
rem Everything that follows goes in a single block. On updating, git replaces this
rem very file while it runs, and cmd.exe only reads in full what is between
rem parentheses.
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
  powershell -NoProfile -ExecutionPolicy RemoteSigned -File "%DEST%\install.ps1" -Open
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
