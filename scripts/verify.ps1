# Vérification complète du socle (SC-006 : < 5 min).
# Usage : .\scripts\verify.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$failed = @()

function Step($name, $block) {
    Write-Host "==> $name" -ForegroundColor Cyan
    & $block
    if ($LASTEXITCODE -ne 0) { $script:failed += $name }
}

Step "ruff"        { uv run ruff check . }
Step "mypy"        { uv run mypy }
Step "pytest"      { uv run pytest }

Set-Location (Join-Path $root "apps\web")
Step "eslint"      { npm run lint }
Step "tsc"         { npx tsc --noEmit }
Step "vitest"      { npm test -- --run }
Step "build"       { npm run build }

Set-Location $root
if ($failed.Count -gt 0) {
    Write-Host "ÉCHEC : $($failed -join ', ')" -ForegroundColor Red
    exit 1
}
Write-Host "Tout est vert." -ForegroundColor Green
