# Arrêt global d'Omniscia : tue les services sur leurs ports (web, API, ml-inference).
# Ollama (:11434) n'est volontairement PAS touché (service utilisateur, partagé).

$services = @(
    @{ Name = "Web";          Port = 5173 },
    @{ Name = "API";          Port = 8000 },
    @{ Name = "ml-inference"; Port = 8100 }
)

Write-Host "`n=== Omniscia — arrêt ===`n" -ForegroundColor Magenta
foreach ($svc in $services) {
    $conns = Get-NetTCPConnection -LocalPort $svc.Port -State Listen -ErrorAction SilentlyContinue
    if ($conns) {
        $conns | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object {
            try { Stop-Process -Id $_ -Force -Confirm:$false -ErrorAction Stop } catch {}
        }
        Write-Host "  ✓ $($svc.Name) (:$($svc.Port)) arrêté" -ForegroundColor Green
    } else {
        Write-Host "  - $($svc.Name) (:$($svc.Port)) n'était pas actif" -ForegroundColor DarkGray
    }
}
Write-Host ""
