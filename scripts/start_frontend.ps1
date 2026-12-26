# Start React + Vite Frontend Server on Windows
$ErrorActionPreference = "Stop"

if (-not (Test-Path "frontend\node_modules")) {
    Write-Host "[ERROR] node_modules not found. Run .\scripts\install_dependencies.ps1 first." -ForegroundColor Red
    exit 1
}

Write-Host "Starting frontend at http://localhost:5173..." -ForegroundColor Cyan
Push-Location frontend
npm run dev
Pop-Location
