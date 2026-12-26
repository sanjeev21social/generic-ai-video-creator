# One-click Windows launcher for Generic AI Video Creation Agent
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

if (-not (Test-Path (Join-Path $Root ".venv\Scripts\uvicorn.exe"))) {
    Write-Host "[ERROR] Windows .venv not found. Run .\scripts\install_dependencies.ps1 first." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path (Join-Path $Root "frontend\node_modules"))) {
    Write-Host "[ERROR] frontend\node_modules not found. Run .\scripts\install_dependencies.ps1 first." -ForegroundColor Red
    exit 1
}

Write-Host "=== Launching Generic AI Video Creator ===" -ForegroundColor Cyan
Write-Host "Starting backend window (http://127.0.0.1:8000)..."
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$Root'; .\scripts\start_backend.ps1"

Start-Sleep -Seconds 2

Write-Host "Starting frontend window (http://localhost:5173)..."
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", "Set-Location '$Root'; .\scripts\start_frontend.ps1"

Write-Host "`n[OK] App launched! Open http://localhost:5173 in your browser." -ForegroundColor Green
Write-Host "Tip: Close the two PowerShell windows to stop the app."
