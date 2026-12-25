@echo off
REM Starts LinguaMiner and opens the app in the browser (Windows).
cd /d "%~dp0"
.venv\Scripts\python.exe -m app.desktop --browser
