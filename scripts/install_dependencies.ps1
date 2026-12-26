# Install Project Dependencies on Windows 10/11 (Does NOT download AI models)
$ErrorActionPreference = "Stop"

Write-Host "=== Installing Generic AI Video Creator Dependencies ===" -ForegroundColor Cyan

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Python is required. Install with: winget install Python.Python.3.12" -ForegroundColor Red
    exit 1
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Node.js is required. Install with: winget install OpenJS.NodeJS.LTS" -ForegroundColor Red
    exit 1
}

# Detect copied macOS/Linux .venv and recreate cleanly for Windows
if ((Test-Path ".venv") -and -not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Detected non-Windows .venv (probably copied from macOS/Linux). Recreating for Windows..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force ".venv"
}

# Create virtual environment
if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python virtual environment (.venv)..."
    python -m venv .venv
}

Write-Host "Installing Python backend dependencies..."
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\python.exe" -m pip install -r backend/requirements-dev.txt

Write-Host "Installing React frontend dependencies..."
Push-Location frontend
npm install
Pop-Location

# Initialize .env if missing (ZERO_COST_MODE=true, qwen2.5:1.5b default)
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "[OK] Created .env from .env.example (Zero-Cost Mode enabled)." -ForegroundColor Green
}

Write-Host "`n[DONE] Dependencies installed. No AI models were downloaded." -ForegroundColor Green
Write-Host "Next steps:"
Write-Host "  1. Run: .\scripts\check_environment.ps1"
Write-Host "  2. Manually install FFmpeg if missing: winget install Gyan.FFmpeg"
Write-Host "  3. Manually install Ollama + model if desired: winget install Ollama.Ollama ; ollama pull qwen2.5:1.5b"
Write-Host "  4. Launch both backend + frontend: .\scripts\start_app.ps1"
Write-Host "     (Or separately: .\scripts\start_backend.ps1 and .\scripts\start_frontend.ps1)"
