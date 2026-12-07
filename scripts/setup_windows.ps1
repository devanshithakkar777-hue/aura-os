# AURA developer setup for Windows 11. Safe to re-run. Installs nothing system-wide:
# it creates .venv in the repo and node_modules in apps\desktop. Requires Python 3.11+ and Node 20+.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "== AURA setup ==" -ForegroundColor Cyan
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $python = "py -3.12" } else { $python = "python" }
& cmd /c "$python --version" ; if ($LASTEXITCODE -ne 0) { throw "Python 3.11+ not found. Install from python.org (tick 'Add to PATH')." }
node --version ; if ($LASTEXITCODE -ne 0) { throw "Node.js not found. Install the LTS from nodejs.org." }

if (-not (Test-Path .venv)) { & cmd /c "$python -m venv .venv" }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

Push-Location apps\desktop
npm install
Pop-Location

Write-Host "`nRunning backend tests..." -ForegroundColor Cyan
& .\.venv\Scripts\python.exe -m pytest

Write-Host "`nHardware check (used to choose local models):" -ForegroundColor Cyan
$ram = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
Write-Host "  RAM: $ram GB"
try { nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader } catch { Write-Host "  nvidia-smi not found" }
$free = [math]::Round((Get-PSDrive C).Free / 1GB, 1); Write-Host "  Free disk on C: $free GB"
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) { ollama list } else { Write-Host "  Ollama not installed. Get it from https://ollama.com/download then: ollama pull qwen3:4b" -ForegroundColor Yellow }

Write-Host "`nDone. Start AURA with: .\scripts\start_aura.ps1" -ForegroundColor Green
Write-Host "Optional voice: .\scripts\setup_voice.ps1"
