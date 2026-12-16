# PageForge launcher.
# Usage:
#   powershell -File scripts/start.ps1            # backend on http://127.0.0.1:8000 (creates .venv + installs deps if missing)
#   powershell -File scripts/start.ps1 -Frontend  # also builds + serves the UI on http://localhost:4173
param([switch]$Frontend)
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path "$root\.venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment and installing backend dependencies..." -ForegroundColor Cyan
    python -m venv .venv
    & "$root\.venv\Scripts\python.exe" -m pip install -q -r backend/requirements.txt
    Write-Host "Installing local OCR engine (needed only for OCR tools; takes a few minutes)..." -ForegroundColor Cyan
    & "$root\.venv\Scripts\python.exe" scripts\setup_tesseract.py
}

$backend = Start-Process -FilePath "$root\.venv\Scripts\python.exe" `
    -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
    -WorkingDirectory "$root\backend" -PassThru -WindowStyle Hidden
Write-Host "Backend PID $($backend.Id) -> http://127.0.0.1:8000 (API docs at /docs)" -ForegroundColor Green

if ($Frontend) {
    if (-not (Test-Path "$root\frontend\node_modules")) {
        Push-Location "$root\frontend"
        npm install
        Pop-Location
    }
    Push-Location "$root\frontend"
    npm run build
    $fe = Start-Process -FilePath "npm" -ArgumentList @("run", "preview", "--", "--port", "4173") `
        -PassThru -WindowStyle Hidden
    Pop-Location
    Write-Host "Front PID $($fe.Id) -> http://localhost:4173" -ForegroundColor Green
}

Write-Host "PageForge is local-only: your files never leave this machine." -ForegroundColor Green
