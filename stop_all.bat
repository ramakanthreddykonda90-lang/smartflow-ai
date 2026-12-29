@echo off
title SmartFlow AI – System Stopper
echo Stopping all SmartFlow AI services...

taskkill /F /IM uvicorn.exe 2>nul
taskkill /F /IM node.exe /FI "WINDOWTITLE eq SmartFlow AI*" 2>nul
taskkill /F /IM java.exe /FI "WINDOWTITLE eq SmartFlow AI*" 2>nul

echo All SmartFlow AI services stopped.
pause
