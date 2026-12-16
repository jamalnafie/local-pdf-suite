# Stops PageForge processes: backend (:8000), vite preview (:4173), vite dev (:5173).
Write-Host "Stopping PageForge listeners..." -ForegroundColor Cyan
foreach ($p in 8000, 4173, 5173) {
    $lines = netstat -ano | Select-String ":$p\b.*(LISTEN|RUNNING)"
    foreach ($l in $lines) {
        $procId = ($l -split '\s+')[-1]
        if ($procId -match '^\d+$') {
            Stop-Process -Id ([int]$procId) -Force -ErrorAction SilentlyContinue
            Write-Host "Stopped PID $procId on port $p"
        }
    }
}
Write-Host "Done." -ForegroundColor Green
