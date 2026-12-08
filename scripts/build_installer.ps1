# Builds AURA-Setup.exe on Windows:
#  1. PyInstaller bundles the Python backend into dist-backend\aura-backend\
#  2. Tauri bundles the UI + backend into an NSIS installer.
# Prerequisites: setup_windows.ps1 done, Rust (rustup.rs) with the MSVC toolchain,
# and Visual Studio Build Tools "Desktop development with C++". WebView2 ships with Windows 11.
param([switch]$NoVoice)
# Continue: Windows PowerShell 5.1 treats stderr from pip/npm/cargo as fatal under Stop; exit codes are checked.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$py = ".\.venv\Scripts\python.exe"
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
  throw "Rust is not installed. Install it from https://rustup.rs (MSVC toolchain) and Visual Studio Build Tools 'Desktop development with C++', then re-run."
}

if (-not $NoVoice) { & $py -m pip install -r requirements-voice.txt }
& $py -m pytest
if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }

Write-Host "== Building backend ==" -ForegroundColor Cyan
# Record this build's commit so AURA's update check can compare it with GitHub.
$commit = (git rev-parse HEAD 2>$null)
if ($commit) { Set-Content -Path backend\_build.py -Value "COMMIT = `"$commit`"" -Encoding ascii }
& $py -m PyInstaller scripts\aura-backend.spec --noconfirm --distpath dist-backend --workpath build\pyinstaller
if (-not (Test-Path dist-backend\aura-backend\aura-backend.exe)) { throw "Backend build failed." }

Write-Host "== Building desktop installer ==" -ForegroundColor Cyan
Set-Location apps\desktop
npm install
npx tauri build --config src-tauri\tauri.bundle.json
if ($LASTEXITCODE -ne 0) { Set-Location $Root; throw "Tauri build failed (see the messages above)." }
$out = Get-ChildItem src-tauri\target\release\bundle\nsis\*.exe | Select-Object -First 1
New-Item -ItemType Directory -Force "$Root\release" | Out-Null
Copy-Item $out.FullName "$Root\release\AURA-Setup.exe" -Force
Write-Host "`nInstaller: $Root\release\AURA-Setup.exe" -ForegroundColor Green
Write-Host "Note: unsigned builds trigger Windows SmartScreen. Code signing is a Milestone task."
