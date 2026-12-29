@echo off
title SmartFlow AI – System Launcher
echo ===============================================================================
echo                SmartFlow AI – Microservices Launch Script
echo ===============================================================================
echo.

cd /d "%~dp0"

echo [1/3] Starting Python FastAPI AI Service on port 8000...
start "SmartFlow AI - Python AI Service (:8000)" cmd /k "cd ai-service && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

timeout /t 3 /nobreak >nul

echo [2/3] Starting Java Spring Boot 3 Backend on port 8080...
start "SmartFlow AI - Spring Boot Backend (:8080)" cmd /k "cd backend && java -jar target\smartflow-backend-1.0.0.jar"

timeout /t 5 /nobreak >nul

echo [3/3] Starting React 19 Frontend Dashboard on port 5173...
start "SmartFlow AI - React Dashboard (:5173)" cmd /k "cd frontend && npm run dev"

echo.
echo ===============================================================================
echo All three microservices have been initiated!
echo Access the web dashboard at: http://localhost:5173
echo ===============================================================================
pause
