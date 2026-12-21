@echo off
setlocal
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0cle_elevenlabs.ps1"
if errorlevel 1 (
    pause
    exit /b 1
)
timeout /t 4 >nul
