# Point d'entrée unique : démarre TOUTE la plateforme Omniscia en natif.
#
#   .\scripts\start.ps1            # tout démarrer + ouvrir le navigateur
#   .\scripts\start.ps1 -NoBrowser # sans ouvrir le navigateur
#
# Chaque service part dans SA fenêtre PowerShell (logs visibles, Ctrl+C individuel) :
#   - ml-inference :8100 (embeddings/reranker/Whisper/OCR — GPU, ~60 s au 1er départ)
#   - API          :8000 (FastAPI)
#   - web          :5173 (Vite)
# Ollama (:11434) n'est PAS géré ici : service utilisateur, signalé s'il manque.
# Un service dont le port répond déjà est réutilisé tel quel (relance sûre).
# Arrêt global : .\scripts\stop.ps1

param([switch]$NoBrowser)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path (Join-Path $root ".env"))) {
    Write-Host "Aucun .env à la racine — copier .env.example et le renseigner." -ForegroundColor Red
    exit 1
}

function Test-Http([string]$Url) {
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
        return $resp.StatusCode -lt 500
    } catch { return $false }
}

function Test-PortBusy([int]$Port) {
    return $null -ne (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

function Start-Service([string]$Title, [string]$WorkDir, [string]$Command) {
    # -NoExit : la fenêtre reste ouverte avec les logs ; son titre identifie le service.
    Start-Process powershell -WorkingDirectory $WorkDir -ArgumentList @(
        "-NoExit", "-Command",
        "`$host.UI.RawUI.WindowTitle = 'Omniscia — $Title'; $Command"
    ) | Out-Null
    Write-Host "  → $Title : démarrage lancé" -ForegroundColor Cyan
}

function Wait-Http([string]$Name, [string]$Url, [int]$TimeoutSec) {
    Write-Host -NoNewline "  … attente $Name "
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-Http $Url) { Write-Host "OK" -ForegroundColor Green; return $true }
        Write-Host -NoNewline "."
        Start-Sleep -Seconds 2
    }
    Write-Host " DÉLAI DÉPASSÉ ($TimeoutSec s)" -ForegroundColor Red
    return $false
}

Write-Host "`n=== Omniscia — démarrage de la plateforme ===`n" -ForegroundColor Magenta

# 0. Ollama (service utilisateur, non géré ici)
if (Test-Http "http://127.0.0.1:11434/api/tags") {
    Write-Host "  ✓ Ollama déjà actif (:11434)" -ForegroundColor Green
} else {
    Write-Host "  ! Ollama injoignable (:11434) — les modèles locaux du chat seront indisponibles." -ForegroundColor Yellow
    Write-Host "    Lancer « ollama serve » (ou l'application Ollama) si besoin." -ForegroundColor Yellow
}

# 1. ml-inference (GPU)
if (Test-PortBusy 8100) {
    Write-Host "  ✓ ml-inference déjà actif (:8100)" -ForegroundColor Green
} else {
    Start-Service "ml-inference (GPU)" (Join-Path $root "apps\ml-inference") `
        "uv run uvicorn helixrag_ml.main:app --host 127.0.0.1 --port 8100"
}

# 2. API
if (Test-PortBusy 8000) {
    Write-Host "  ✓ API déjà active (:8000)" -ForegroundColor Green
} else {
    Start-Service "API" $root `
        "uv run --package helixrag-api uvicorn helixrag_api.asgi:app --port 8000"
}

# 3. Web
if (Test-PortBusy 5173) {
    Write-Host "  ✓ Web déjà actif (:5173)" -ForegroundColor Green
} else {
    Start-Service "Web" (Join-Path $root "apps\web") "npm run dev"
}

# 4. Attentes de disponibilité (ml-inference charge ses modèles : patience)
Write-Host ""
$apiOk = Wait-Http "API (:8000)" "http://127.0.0.1:8000/api/v1/health" 60
# Vite n'écoute que sur ::1 (IPv6) : sonder via localhost, pas 127.0.0.1.
$webOk = Wait-Http "Web (:5173)" "http://localhost:5173" 60
$mlOk = Wait-Http "ml-inference (:8100, chargement des modèles)" "http://127.0.0.1:8100/health" 240

Write-Host ""
if ($apiOk -and $webOk) {
    Write-Host "=== Omniscia est prêt → http://localhost:5173 ===" -ForegroundColor Magenta
    if (-not $mlOk) {
        Write-Host "  ! ml-inference n'a pas répondu à temps : ingestion et recherche" -ForegroundColor Yellow
        Write-Host "    indisponibles tant que sa fenêtre n'affiche pas le démarrage complet." -ForegroundColor Yellow
    }
    if (-not $NoBrowser) { Start-Process "http://localhost:5173" }
} else {
    Write-Host "=== Démarrage incomplet — voir les fenêtres de service pour les logs ===" -ForegroundColor Red
    exit 1
}
