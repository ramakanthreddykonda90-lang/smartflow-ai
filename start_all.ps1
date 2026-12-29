# SmartFlow AI – PowerShell Launcher
Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "                SmartFlow AI – Microservices Launch Script" -ForegroundColor Green
Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host ""

$rootDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "[1/3] Starting Python FastAPI AI Service on port 8000..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$rootDir\ai-service'; python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

Start-Sleep -Seconds 3

Write-Host "[2/3] Starting Java Spring Boot 3 Backend on port 8080..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$rootDir\backend'; java -jar target\smartflow-backend-1.0.0.jar"

Start-Sleep -Seconds 5

Write-Host "[3/3] Starting React 19 Frontend Dashboard on port 5173..." -ForegroundColor Yellow
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$rootDir\frontend'; npm run dev"

Write-Host ""
Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "All three microservices launched! Access dashboard at: http://localhost:5173" -ForegroundColor Green
Write-Host "===============================================================================" -ForegroundColor Cyan
