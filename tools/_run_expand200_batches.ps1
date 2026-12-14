# Continue expand-to-200 until underfilled countries are gone (or max batches).
$ErrorActionPreference = "Continue"
Set-Location C:\Tube\Health-ing-recipe-grid
$env:PYTHONPATH = "C:\Tube\Health-ing-recipe-grid"
$py = "C:\Python314\python.exe"
$logDir = "logs\country_recipe_200"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# Wait for any existing expand process to finish
while ($true) {
  $running = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -match "expand_country_recipes_to_200" }
  if (-not $running) { break }
  Start-Sleep -Seconds 20
}

$maxBatches = 12
for ($i = 1; $i -le $maxBatches; $i++) {
  $report = & $py tools\expand_country_recipes_to_200.py --report-only 2>&1 | Out-String
  $report | Out-File -Append -Encoding utf8 "$logDir\continual.log"
  if ($report -match "under200=0") {
    "ALL DONE under200=0" | Tee-Object -FilePath "$logDir\continual.log" -Append
    break
  }
  "=== BATCH $i start $(Get-Date -Format o) ===" | Tee-Object -FilePath "$logDir\continual.log" -Append
  & $py tools\expand_country_recipes_to_200.py --resume --limit 40 --no-web --export-every 10 *>> "$logDir\batch_continual_$i.log"
  "=== BATCH $i end exit=$LASTEXITCODE $(Get-Date -Format o) ===" | Tee-Object -FilePath "$logDir\continual.log" -Append
}

& $py tools\expand_country_recipes_to_200.py --report-only *>> "$logDir\final_report.log"
