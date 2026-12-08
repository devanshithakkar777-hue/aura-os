# AURA developer setup for Windows 11. Safe to re-run. Installs nothing system-wide:
# it creates .venv in the repo and node_modules in apps\desktop. Requires Python 3.11+ and Node 20+.
# Continue (not Stop): Windows PowerShell 5.1 treats any stderr from python/pip/npm as a fatal
# error under Stop. Each step checks $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "== AURA setup ==" -ForegroundColor Cyan
# Pick an installed Python 3.11+. 3.12 / 3.13 / 3.11 first: the optional voice packages
# (faster-whisper, onnxruntime) may not have wheels for the newest Python yet.
$python = $null
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) {
  foreach ($v in @("3.12", "3.13", "3.11", "3.14", "3.15")) {
    $null = & cmd /c "py -$v -c ""import sys"" 2>nul"
    if ($LASTEXITCODE -eq 0) { $python = "py -$v"; break }
  }
}
if (-not $python) {
  $plain = Get-Command python -ErrorAction SilentlyContinue
  if ($plain) {
    $null = & cmd /c "python -c ""import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"" 2>nul"
    if ($LASTEXITCODE -eq 0) { $python = "python" }
  }
}
if (-not $python) { throw "Python 3.11+ not found. Install it from python.org (tick 'Add to PATH')." }
& cmd /c "$python --version"
if ($python -match "3\.1[45]") { Write-Host "  Note: voice extras may not install on this Python yet; core AURA works." -ForegroundColor Yellow }

# A CA-bundle variable pointing at a missing file breaks pip and HTTPS (seen on real machines).
foreach ($name in @("CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "SSL_CERT_FILE")) {
  $val = [Environment]::GetEnvironmentVariable($name)
  if ($val -and -not (Test-Path $val)) {
    Write-Host "  Warning: $name points to a missing file ($val). pip and AURA's HTTPS calls may fail." -ForegroundColor Yellow
    Write-Host "  Fix: remove it in System Properties > Environment Variables, or point it at a real certificate file." -ForegroundColor Yellow
    Write-Host "  (Ignoring it for this setup run only.)" -ForegroundColor Yellow
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
  }
}
node --version ; if ($LASTEXITCODE -ne 0) { throw "Node.js not found. Install the LTS from nodejs.org." }

if (-not (Test-Path .venv)) { & cmd /c "$python -m venv .venv"; if ($LASTEXITCODE -ne 0) { throw "Could not create .venv" } }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed (see the messages above)" }

Push-Location apps\desktop
npm install
$npmOk = $LASTEXITCODE -eq 0
Pop-Location
if (-not $npmOk) { throw "npm install failed (see the messages above)" }

Write-Host "`nRunning backend tests..." -ForegroundColor Cyan
& .\.venv\Scripts\python.exe -m pytest

Write-Host "`nHardware check (used to choose local models):" -ForegroundColor Cyan
$ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
Write-Host "  RAM: $ram GB"
try { nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader } catch { Write-Host "  nvidia-smi not found" }
$free = [math]::Round((Get-PSDrive C).Free / 1GB, 1); Write-Host "  Free disk on C: $free GB"
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) { ollama list } else { Write-Host "  Ollama not installed. Get it from https://ollama.com/download then: ollama pull qwen3:8b" -ForegroundColor Yellow }

Write-Host "`nDone. Start AURA with: .\scripts\start_aura.ps1" -ForegroundColor Green
Write-Host "Optional voice: .\scripts\setup_voice.ps1"
