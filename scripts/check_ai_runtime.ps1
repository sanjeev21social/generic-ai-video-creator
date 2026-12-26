# Check Local AI Runtime (Ollama) and Configured Model Availability
param(
    [string]$Model = $(if ($env:AI_MODEL) { $env:AI_MODEL } else { "qwen2.5:1.5b" }),
    [string]$BaseUrl = $(if ($env:AI_BASE_URL) { $env:AI_BASE_URL } else { "http://localhost:11434" })
)

Write-Host "`n=== Local AI Runtime Check ===" -ForegroundColor Cyan
Write-Host "Configured Endpoint: $BaseUrl"
Write-Host "Configured Model:    $Model"

$ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollamaCmd) {
    Write-Host "[MISSING] Ollama CLI not found." -ForegroundColor Yellow
    Write-Host "  Install manually: winget install Ollama.Ollama"
    Write-Host "  Or download from: https://ollama.com/download/windows"
    Write-Host "  For offline testing without Ollama, set AI_PROVIDER=mock in .env"
    exit 0
}

Write-Host "[OK] Ollama CLI found: $($ollamaCmd.Source)" -ForegroundColor Green

try {
    $resp = Invoke-RestMethod -Uri "$BaseUrl/api/tags" -Method Get -TimeoutSec 5
    $models = @($resp.models | ForEach-Object { $_.name })
    Write-Host "[OK] Ollama API reachable. Installed models: $($models -join ', ')" -ForegroundColor Green
    if ($models -contains $Model) {
        Write-Host "[OK] Configured model '$Model' is installed." -ForegroundColor Green
    } else {
        Write-Host "[MISSING] Model '$Model' is NOT installed." -ForegroundColor Yellow
        Write-Host "  To install manually (approx 1.0 GB for qwen2.5:1.5b):"
        Write-Host "    ollama pull $Model"
        Write-Host "  Optional larger model for 8 GB RAM (approx 1.9 GB):"
        Write-Host "    ollama pull qwen2.5:3b"
    }
} catch {
    Write-Host "[WARN] Ollama API unreachable at $BaseUrl. Start Ollama and re-run this script." -ForegroundColor Yellow
}
