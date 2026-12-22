@echo off
cd /d "%~dp0"
title Perry's Music Server
color 0b
echo ========================================
echo   DANG KHOI DONG SERVER PERRY'S MUSIC...
echo ========================================
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :6868 ^| findstr LISTENING') do (
    taskkill /f /pid %%a >nul 2>&1
)

set "PATH=%USERPROFILE%\.deno\bin;%PATH%"
if not exist ".\.venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay moi truong ao .venv\Scripts\python.exe
    pause
    exit /b 1
)
".\.venv\Scripts\python.exe" -m uvicorn main:app --host 0.0.0.0 --port 6868 --ws websockets

for /f "tokens=5" %%a in ('netstat -aon ^| findstr :6868 ^| findstr LISTENING') do (
    taskkill /f /pid %%a >nul 2>&1
)
pause