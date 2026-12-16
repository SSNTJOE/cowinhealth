# Start tip SoT uvicorn from this Health-ing tree only (port 8000).
# Asserts recipe-grid dialog, diet_advice hide, and designer teaching gates.
# Siblings: never leave :8000 on a checkout that fails these asserts.
# Durable tip SoT: cursor/designer-gates-durable-6df5 (or harden successor with same asserts).
# Also run: python tools/_verify_designer_gates.py
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$verifyPy = Join-Path $Root "tools\_verify_designer_gates.py"
if (Test-Path $verifyPy) {
  $pyCheck = Join-Path $Root ".venv\Scripts\python.exe"
  if (-not (Test-Path $pyCheck)) { $pyCheck = "python" }
  & $pyCheck $verifyPy
  if ($LASTEXITCODE -ne 0) {
    throw "tools/_verify_designer_gates.py failed — tip/App gates missing or wiped"
  }
}

$index = Join-Path $Root "app\static\index.html"
$appJs = Join-Path $Root "app\static\app.js"
$css = Join-Path $Root "app\static\styles.css"
if (-not (Test-Path $index)) {
  throw "Missing tip index: $index"
}
if (-not (Test-Path $appJs)) {
  throw "Missing tip app.js: $appJs"
}
$html = Get-Content -Raw -Encoding UTF8 $index
$js = Get-Content -Raw -Encoding UTF8 $appJs
$cssText = if (Test-Path $css) { Get-Content -Raw -Encoding UTF8 $css } else { "" }

if ($html -notmatch 'id="recipe-grid-dialog"') {
  throw "Tip index missing #recipe-grid-dialog — wrong tree or stale checkout: $index"
}
if ($html -notmatch 'id="affiliate-disclosure"' -or $html -notmatch '聯盟行銷揭露') {
  throw "Tip index missing Affiliate Disclosure footer (#affiliate-disclosure / zh copy): $index"
}
if ($cssText -and ($cssText -notmatch '\.affiliate-disclosure')) {
  throw "Tip styles.css missing .affiliate-disclosure: $css"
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

# Designer gates (HIRE-108): tip checkout must keep these or ssnt.joe sees expands/grids/Excel again.
if ($js -notmatch 'DESIGNER_EMAIL\s*=\s*"cowin\.parts@gmail\.com"') {
  throw "Tip app.js missing DESIGNER_EMAIL gate — checkout wiped designer gates: $appJs"
}
if ($js -notmatch 'function applyDesignerDetailFolds') {
  throw "Tip app.js missing applyDesignerDetailFolds — checkout wiped designer gates: $appJs"
}
if ($js -notmatch 'backup-detail-fold') {
  throw "Tip app.js must gate #backup-detail-fold (共用資料庫備存 Excel): $appJs"
}
if ($js -notmatch 'face-grid-wrap' -or $js -notmatch 'tongue-grid-wrap') {
  throw "Tip app.js must gate face/tongue teaching wraps: $appJs"
}
foreach ($id in @(
  'face-detail-fold',
  'tongue-detail-fold',
  'findings-detail-fold',
  'organ-score-detail-fold',
  'backup-detail-fold'
)) {
  if ($html -notmatch ("id=`"{0}`"[^>]*\bhidden\b" -f $id)) {
    throw "Tip index #$id must start hidden (designer gate missing): $index"
  }
}
foreach ($id in @('face-grid-wrap', 'tongue-grid-wrap')) {
  if ($html -notmatch ("id=`"{0}`"[^>]*\bhidden\b" -f $id)) {
    throw "Tip index #$id must start hidden (teaching grid gate missing): $index"
  }
}
if ($html -notmatch 'is-designer-details' -or $html -notmatch 'backup-detail-fold') {
  throw "Tip index inline CSS must lock designer folds including backup: $index"
}
if ($cssText -and ($cssText -notmatch 'is-designer-details' -or $cssText -notmatch 'backup-detail-fold')) {
  throw "Tip styles.css missing designer CSS lock for backup/grids: $css"
}
if ($html -notmatch 'designer-gates') {
  throw "Tip cache-bust must include designer-gates tag (i18n/feature checkout wiped it): $index"
}
if ($js -notmatch '__healthingUser\s*=\s*Object\.assign\([\s\S]{0,80}email:\s*loginEmail') {
  throw "Tip app.js must set login email on __healthingUser immediately (account switch): $appJs"
}
if ($js -notmatch 'logout-btn[\s\S]{0,400}__healthingUser\s*=\s*\{\}[\s\S]{0,80}applyDesignerDetailFolds') {
  throw "Tip logout must clear __healthingUser and re-apply designer folds: $appJs"
}

# App designer gates (HIRE-108): side-branch APK rebuilds must not wipe these.
$designerAccess = Join-Path $Root "android\app\src\main\java\com\tube\healthing\DesignerAccess.kt"
$mainActivity = Join-Path $Root "android\app\src\main\java\com\tube\healthing\MainActivity.kt"
$mainLayout = Join-Path $Root "android\app\src\main\res\layout\activity_main.xml"
if (-not (Test-Path $designerAccess)) {
  throw "Tip missing DesignerAccess.kt (App email gate): $designerAccess"
}
$accessText = Get-Content -Raw -Encoding UTF8 $designerAccess
$mainText = Get-Content -Raw -Encoding UTF8 $mainActivity
$layoutText = Get-Content -Raw -Encoding UTF8 $mainLayout
if ($accessText -notmatch 'cowin\.parts@gmail\.com') {
  throw "DesignerAccess missing DESIGNER_EMAIL: $designerAccess"
}
# KDoc may mention BuildConfig.DEBUG; forbid executable use in DesignerAccess.
$accessCode = [regex]::Replace($accessText, '(?ms)/\*.*?\*/', '')
$accessCode = [regex]::Replace($accessCode, '(?m)^\s*//.*$', '')
if ($accessCode -match 'BuildConfig\.DEBUG') {
  throw "DesignerAccess must not use BuildConfig.DEBUG (pass isDebugBuild from caller): $designerAccess"
}
if ($mainText -notmatch 'DesignerAccess\.canShowDesignerUi') {
  throw "MainActivity missing DesignerAccess gate call: $mainActivity"
}
if ($mainText -notmatch 'canShowDetailExpand' -or $mainText -notmatch 'canShowPulseMeasure') {
  throw "MainActivity missing detail/pulse designer gates: $mainActivity"
}
if ($mainText -notmatch 'clearLoggedInEmail' -or $mainText -notmatch 'refreshDesignerOnlyUi') {
  throw "MainActivity missing clearLoggedInEmail/refreshDesignerOnlyUi (account-switch harden): $mainActivity"
}
if ($accessText -notmatch 'canShowPulseUi') {
  throw "DesignerAccess missing canShowPulseUi (release hide + designer email): $designerAccess"
}
if ($mainText -notmatch 'DesignerAccess\.canShowPulseUi\(\s*BuildConfig\.DEBUG') {
  throw "canShowPulseMeasure must call canShowPulseUi(BuildConfig.DEBUG, ...) so release always hides: $mainActivity"
}
if ($mainText -match 'fun canShowPulseMeasure\(\)[\s\S]{0,80}return\s+BuildConfig\.DEBUG\s*\}') {
  throw "canShowPulseMeasure must not unlock on BuildConfig.DEBUG alone: $mainActivity"
}
if ($layoutText -notmatch 'android:id="@\+id/openPulse"[\s\S]*?android:visibility="gone"') {
  throw "activity_main openPulse must start gone: $mainLayout"
}
if ($layoutText -notmatch 'android:id="@\+id/faceDetailToggle"[\s\S]*?android:visibility="gone"') {
  throw "faceDetailToggle must start gone: $mainLayout"
}
if ($layoutText -notmatch 'android:id="@\+id/tongueDetailToggle"[\s\S]*?android:visibility="gone"') {
  throw "tongueDetailToggle must start gone: $mainLayout"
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

Write-Host "Serving tip from $Root on :8000 (designer gates + diet-hide required)"
& $py -m uvicorn app.main:app --host 0.0.0.0 --port 8000
