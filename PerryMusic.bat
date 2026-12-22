@echo off
title Perry's Music Server
color 0b
echo ========================================
echo   DANG KHOI DONG SERVER PERRY'S MUSIC...
echo ========================================
:: Tu dong giai phong cong 6868 neu co tien trinh cu bi ket
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :6868 ^| findstr LISTENING') do (
    taskkill /f /pid %%a >nul 2>&1
)

:: Thêm Deno vào PATH để yt-dlp dùng giải mã YouTube
set "PATH=%USERPROFILE%\.deno\bin;%PATH%"
call .\.venv\Scripts\activate
uvicorn main:app --host 0.0.0.0 --port 6868

:: Don dep lai cong khi ket thuc
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :6868 ^| findstr LISTENING') do (
    taskkill /f /pid %%a >nul 2>&1
)
pause