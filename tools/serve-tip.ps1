# Start tip SoT uvicorn from this Health-ing tree only (port 8000).
# Asserts #recipe-grid-dialog so a wrong/stale tree fails loudly.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$index = Join-Path $Root "app\static\index.html"
if (-not (Test-Path $index)) {
  throw "Missing tip index: $index"
}
$html = Get-Content -Raw -Encoding UTF8 $index
if ($html -notmatch 'id="recipe-grid-dialog"') {
  throw "Tip index missing #recipe-grid-dialog — wrong tree or stale checkout: $index"
}
if ($html -notmatch 'app\.js\?v=') {
  throw "Tip index missing app.js cache-bust query: $index"
}

# Stop anything already bound to :8000 so we do not serve a stale process.
$listeners = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($c in @($listeners)) {
  $procId = $c.OwningProcess
  if ($procId) {
    Write-Host "Stopping PID $procId on :8000"
    Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
  }
}
Start-Sleep -Seconds 1

$py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

Write-Host "Serving tip from $Root on :8000"
& $py -m uvicorn app.main:app --host 0.0.0.0 --port 8000
