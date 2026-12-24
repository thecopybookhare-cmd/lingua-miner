@echo off
REM Starts LinguaMiner and opens the app in the browser (Windows).
cd /d "%~dp0"
start "" /b cmd /c "timeout /t 2 >nul & start http://localhost:8977"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8977
