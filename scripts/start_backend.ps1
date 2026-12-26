# Start FastAPI Backend Server on Windows
$ErrorActionPreference = "Stop"

if (-not (Test-Path ".venv\Scripts\uvicorn.exe")) {
    Write-Host "[ERROR] Virtual environment not found. Run .\scripts\install_dependencies.ps1 first." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
}

Write-Host "Starting backend at http://127.0.0.1:8000 (API docs: /docs)..." -ForegroundColor Cyan
& ".venv\Scripts\uvicorn.exe" backend.main:app --host 127.0.0.1 --port 8000 --reload
