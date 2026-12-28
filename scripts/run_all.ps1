# Single-window Windows bundle script: starts backend + frontend together and stops both on Ctrl+C.
param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvUvicorn = Join-Path $Root ".venv\Scripts\uvicorn.exe"
$FrontendDir = Join-Path $Root "frontend"
$FrontendModules = Join-Path $FrontendDir "node_modules"
$EnvFile = Join-Path $Root ".env"
$EnvExample = Join-Path $Root ".env.example"

if (-not (Test-Path $VenvUvicorn)) {
    Write-Host "[ERROR] Windows .venv not found. Run .\scripts\install_dependencies.ps1 first." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $FrontendModules)) {
    Write-Host "[ERROR] frontend\node_modules not found. Run .\scripts\install_dependencies.ps1 first." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
}

$backendProc = $null
$frontendProc = $null

function Stop-ProcessTree {
    param([System.Diagnostics.Process]$Proc, [string]$Label)
    if ($null -ne $Proc) {
        try {
            if (-not $Proc.HasExited) {
                Write-Host "Stopping $Label (PID $($Proc.Id))..." -ForegroundColor Yellow
                & taskkill /PID $Proc.Id /T /F 2>&1 | Out-Null
            }
        } catch {
            # Ignore if process already exited
        }
    }
}

Write-Host "=== Generic AI Video Creator (Single-Command Bundle) ===" -ForegroundColor Cyan
Write-Host "Backend : http://127.0.0.1:8000  (API docs: /docs)" -ForegroundColor Gray
Write-Host "Frontend: http://localhost:5173" -ForegroundColor Gray
Write-Host "Press Ctrl+C to stop both services.`n" -ForegroundColor Yellow

try {
    # Start FastAPI backend in current terminal
    $backendProc = Start-Process -FilePath $VenvUvicorn `
        -ArgumentList @("backend.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload") `
        -WorkingDirectory $Root `
        -NoNewWindow `
        -PassThru

    Start-Sleep -Seconds 2

    if ($backendProc.HasExited) {
        Write-Host "[ERROR] Backend exited early with code $($backendProc.ExitCode)." -ForegroundColor Red
        exit 1
    }

    # Use cmd.exe /c so npm.cmd works reliably on Windows PowerShell 5.1
    $frontendProc = Start-Process -FilePath "cmd.exe" `
        -ArgumentList @("/c", "npm", "run", "dev") `
        -WorkingDirectory $FrontendDir `
        -NoNewWindow `
        -PassThru

    if (-not $NoBrowser) {
        Start-Sleep -Seconds 3
        Start-Process "http://localhost:5173" | Out-Null
    }

    # Keep running until user hits Ctrl+C or either process stops
    while ($true) {
        Start-Sleep -Seconds 1
        if ($backendProc.HasExited) {
            Write-Host "`n[WARN] Backend stopped (exit code $($backendProc.ExitCode)). Shutting down frontend..." -ForegroundColor Yellow
            break
        }
        if ($frontendProc.HasExited) {
            Write-Host "`n[WARN] Frontend stopped (exit code $($frontendProc.ExitCode)). Shutting down backend..." -ForegroundColor Yellow
            break
        }
    }
} finally {
    Write-Host "`nShutting down services..." -ForegroundColor Cyan
    Stop-ProcessTree -Proc $frontendProc -Label "frontend"
    Stop-ProcessTree -Proc $backendProc -Label "backend"
    Write-Host "[OK] Both services stopped." -ForegroundColor Green
}
