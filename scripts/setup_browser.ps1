# AURA: install the private JavaScript browser (Playwright + Chromium, about 150 MB).
# Run from the repo root in PowerShell:  powershell -ExecutionPolicy Bypass -File scripts\setup_browser.ps1
# It installs into your user profile only and does not touch your own Chrome or Edge.
$ErrorActionPreference = "Stop"
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "py -3.11" }
Write-Host "Installing Playwright for $py ..."
& cmd /c "$py -m pip install --upgrade playwright"
if ($LASTEXITCODE -ne 0) { Write-Error "pip install playwright failed"; exit 1 }
Write-Host "Downloading Chromium (about 150 MB) ..."
& cmd /c "$py -m playwright install chromium"
if ($LASTEXITCODE -ne 0) { Write-Error "Chromium download failed"; exit 1 }
Write-Host "Done. Restart AURA; System Monitor > Health should show 'browser: ok'."
