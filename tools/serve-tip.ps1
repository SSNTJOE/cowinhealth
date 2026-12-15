# Start tip SoT uvicorn from this Health-ing tree only (port 8000).
# Asserts #recipe-grid-dialog and that diet_advice summary injector is gone.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$index = Join-Path $Root "app\static\index.html"
$appJs = Join-Path $Root "app\static\app.js"
if (-not (Test-Path $index)) {
  throw "Missing tip index: $index"
}
if (-not (Test-Path $appJs)) {
  throw "Missing tip app.js: $appJs"
}
$html = Get-Content -Raw -Encoding UTF8 $index
$js = Get-Content -Raw -Encoding UTF8 $appJs
if ($html -notmatch 'id="recipe-grid-dialog"') {
  throw "Tip index missing #recipe-grid-dialog — wrong tree or stale checkout: $index"
}
if ($html -notmatch 'app\.js\?v=') {
  throw "Tip index missing app.js cache-bust query: $index"
}
if ($html -notmatch 'id="advice"[^>]*\bhidden\b') {
  throw "Tip index #advice must start hidden (diet summary hide missing): $index"
}
if ($js -match 'localizeTcmText\("食療整理：') {
  throw "Tip app.js still injects 食療整理 into #advice — checkout wiped hide: $appJs"
}
if ($js -match 'withoutUterusStatement\(r\.diet_advice') {
  throw "Tip app.js still renders diet_advice in history 食療 cells: $appJs"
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
