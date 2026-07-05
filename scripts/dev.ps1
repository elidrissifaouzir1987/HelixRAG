# Démarre l'environnement de dev natif : API (port 8000) + web (port 5173).
# Prérequis : .env complet à la racine (voir infra/compose/.env.example).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path (Join-Path $root ".env"))) {
    Write-Host "Aucun .env à la racine — copier infra\compose\.env.example et le renseigner." -ForegroundColor Red
    exit 1
}

$api = Start-Process -PassThru -WorkingDirectory $root -FilePath "uv" `
    -ArgumentList "run", "--package", "helixrag-api", "uvicorn", "helixrag_api.asgi:app", "--reload", "--port", "8000"
Write-Host "API démarrée (PID $($api.Id)) → http://localhost:8000/api/docs"

Set-Location (Join-Path $root "apps\web")
npm run dev
