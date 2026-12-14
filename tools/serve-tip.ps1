# Canonical tip for :8000 — ALWAYS start from C:\Tube\Health-ing (this repo).
# Do not serve Health-ing-recipe-grid separately; sync popup/features INTO this tree.
$ErrorActionPreference = "Stop"
$TipRoot = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $TipRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "python" }

Write-Host "Canonical tip: $TipRoot"
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object {
    Write-Host "Stopping PID $($_.OwningProcess) on :8000"
    Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
  }
Start-Sleep -Seconds 1

$logDir = Join-Path $TipRoot "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$out = Join-Path $logDir "uvicorn-tip.out.log"
$err = Join-Path $logDir "uvicorn-tip.err.log"
Start-Process -FilePath $Py `
  -ArgumentList "-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000" `
  -WorkingDirectory $TipRoot `
  -RedirectStandardOutput $out `
  -RedirectStandardError $err `
  -WindowStyle Hidden | Out-Null

$ok = $false
for ($i = 0; $i -lt 20; $i++) {
  Start-Sleep -Milliseconds 500
  try {
    $html = (Invoke-WebRequest -Uri "http://127.0.0.1:8000/" -UseBasicParsing -TimeoutSec 2).Content
    if ($html -match "recipe-grid-dialog") { $ok = $true; break }
    Write-Host "WARN: :8000 up but missing recipe-grid-dialog"
  } catch { }
}
if (-not $ok) { throw "uvicorn did not serve #recipe-grid-dialog from $TipRoot" }
Write-Host "OK: canonical tip on http://0.0.0.0:8000 (hard-refresh ?v=tip-unify1)"
