# Check Windows 10/11 Environment for Generic AI Video Creation Agent
param()
$ErrorActionPreference = "Continue"

Write-Host "=== Generic AI Video Creator — Environment Check (Windows) ===" -ForegroundColor Cyan

# OS & RAM
$os = Get-CimInstance Win32_OperatingSystem
$ramGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
Write-Host "OS: $($os.Caption) ($($os.Version))"
Write-Host "Total RAM: $ramGB GB"
if ($ramGB -lt 8) {
    Write-Host "[WARN] Less than 8 GB RAM detected. Use AI_MODEL=qwen2.5:1.5b and VIDEO_QUALITY_PRESET=lightweight_480p." -ForegroundColor Yellow
}

# Disk Space
$drive = Get-PSDrive -Name ($PWD.Path.Substring(0,1))
$freeGB = [math]::Round($drive.Free / 1GB, 1)
Write-Host "Free Disk Space ($($drive.Name):): $freeGB GB"
if ($freeGB -lt 10) {
    Write-Host "[WARN] Less than 10 GB free disk space. Free space before generating videos." -ForegroundColor Yellow
}

# Python
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
    Write-Host "[OK] Python: $(& python --version 2>&1)" -ForegroundColor Green
} else {
    Write-Host "[MISSING] Python 3.11+ not found. Install via: winget install Python.Python.3.12" -ForegroundColor Red
}

# Node.js
$node = Get-Command node -ErrorAction SilentlyContinue
if ($node) {
    Write-Host "[OK] Node.js: $(& node --version 2>&1)" -ForegroundColor Green
} else {
    Write-Host "[MISSING] Node.js 20+ not found. Install via: winget install OpenJS.NodeJS.LTS" -ForegroundColor Red
}

# FFmpeg
$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
if ($ffmpeg) {
    $ver = (& ffmpeg -version 2>&1 | Select-Object -First 1)
    Write-Host "[OK] FFmpeg: $ver" -ForegroundColor Green
} else {
    Write-Host "[MISSING] FFmpeg not found. Install via: winget install Gyan.FFmpeg" -ForegroundColor Yellow
}

# Writable directory test
try {
    $probe = Join-Path $PWD.Path ".write_test_tmp"
    "ok" | Out-File -FilePath $probe -Encoding ascii
    Remove-Item $probe -Force
    Write-Host "[OK] Workspace directory is writable." -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Workspace directory is NOT writable: $_" -ForegroundColor Red
}

# Check AI runtime separately
& (Join-Path $PSScriptRoot "check_ai_runtime.ps1")
