# AURA Windows verification (Phase 1 hard gate). See docs\WINDOWS_VERIFICATION_PLAN.md.
#
# What it does, in order. Nothing here deletes or edits your AURA data:
#   1. Makes sure AURA is not running.
#   2. Copies your data folder (%LOCALAPPDATA%\AURA, without the large models folder) to a dated backup.
#   3. Records a fingerprint (path, size, SHA-256) of every file in your profiles.
#   4. Installs AURA-Setup.exe silently (per-user) unless -SkipInstall.
#   5. Checks the program went to %LOCALAPPDATA%\Programs\AURA and your data fingerprint is unchanged.
#   6. Runs the backend self-check (aura-backend.exe --verify --restart [--deep]).
#   7. Starts the AURA app (aura-desktop.exe; AURA.exe in older builds), waits for the backend, stops it, starts it again (app restart check).
#   8. Optional -TestUninstall: uninstalls and confirms your data folder is still there.
# Writes everything to verify-results\<timestamp>\summary.json in the repo.
param(
  [string]$Installer = "",
  [switch]$SkipInstall,
  [switch]$Deep,
  [switch]$TestUninstall
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$Out = Join-Path $Root "verify-results\$Stamp"
New-Item -ItemType Directory -Force $Out | Out-Null
$Data = Join-Path $env:LOCALAPPDATA "AURA"
$Prog = Join-Path $env:LOCALAPPDATA "Programs\AURA"
$Results = [ordered]@{ started = (Get-Date).ToString("s"); steps = @() }

function Step($id, $status, $detail) {
  $Results.steps += [ordered]@{ id = $id; status = $status; detail = $detail }
  $color = @{ pass = "Green"; fail = "Red"; skip = "Yellow" }[$status]
  Write-Host ("[{0}] {1}: {2}" -f $status.ToUpper(), $id, $detail) -ForegroundColor $color
}

function Fingerprint($dir) {
  if (-not (Test-Path (Join-Path $dir "profiles"))) { return @{} }
  $map = @{}
  Get-ChildItem (Join-Path $dir "profiles") -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($dir.Length + 1)
    $map[$rel] = "{0}:{1}" -f $_.Length, (Get-FileHash $_.FullName -Algorithm SHA256).Hash
  }
  return $map
}

# 1. AURA must be closed (otherwise the database is in use and files can't be replaced)
$running = Get-Process -Name "AURA", "aura-backend" -ErrorAction SilentlyContinue
if ($running) {
  Write-Host "AURA is running. Quit it from the tray icon (right-click > Quit), then run this again." -ForegroundColor Yellow
  exit 2
}
Step "aura_closed" "pass" "AURA is not running"

# 2. Backup copy of your data (models excluded: they can be downloaded again)
if (Test-Path $Data) {
  $Backup = Join-Path $env:USERPROFILE "AURA-data-backup-$Stamp"
  robocopy $Data $Backup /E /XD (Join-Path $Data "models") /NFL /NDL /NJH /NJS /NP | Out-Null
  if ($LASTEXITCODE -ge 8) { Step "data_backup" "fail" "robocopy exit $LASTEXITCODE"; exit 1 }
  Step "data_backup" "pass" "copied to $Backup"
} else {
  Step "data_backup" "skip" "no data folder yet ($Data)"
}

# 3. Fingerprint before
$before = Fingerprint $Data
Step "fingerprint_before" "pass" ("{0} files in your profiles" -f $before.Count)

# 4. Install
if (-not $SkipInstall) {
  if (-not $Installer) { $Installer = Join-Path $Root "release\AURA-Setup.exe" }
  if (-not (Test-Path $Installer)) { Step "install" "fail" "installer not found: $Installer (run scripts\build_installer.ps1)"; exit 1 }
  $p = Start-Process -FilePath $Installer -ArgumentList "/S" -PassThru -Wait
  if ($p.ExitCode -ne 0) { Step "install" "fail" "installer exit code $($p.ExitCode)" } else { Step "install" "pass" "silent install finished" }
} else {
  Step "install" "skip" "-SkipInstall given"
}

# 5. Location and data safety
# The Tauri binary is named after the Cargo package (aura-desktop.exe); very old builds used AURA.exe.
$exe = @("aura-desktop.exe", "AURA.exe") | ForEach-Object { Join-Path $Prog $_ } | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $exe) { $exe = Join-Path $Prog "aura-desktop.exe" }
$exeName = [System.IO.Path]::GetFileNameWithoutExtension($exe)
$backend = Join-Path $Prog "backend\aura-backend.exe"
if ((Test-Path $exe) -and (Test-Path $backend)) { Step "install_location" "pass" "$exe and backend present" }
else { Step "install_location" "fail" "expected $exe and $backend" }
$stray = @("AURA.exe", "aura-desktop.exe", "uninstall.exe", "backend") | Where-Object { Test-Path (Join-Path $Data $_) }
if ($stray) { Step "old_files_cleaned" "fail" ("still in the data folder: " + ($stray -join ", ")) }
else { Step "old_files_cleaned" "pass" "no program files left in the data folder" }
$after = Fingerprint $Data
$changed = @($before.Keys | Where-Object { $after[$_] -ne $before[$_] })
if ($changed.Count -eq 0) { Step "data_unchanged" "pass" ("all {0} files identical after install" -f $before.Count) }
else { Step "data_unchanged" "fail" ("changed or missing: " + (($changed | Select-Object -First 10) -join ", ")) }

# 6. Backend self-check (uses a throwaway folder in %TEMP%; read-only look at your data)
if (Test-Path $backend) {
  $vargs = @("--verify", "--restart", "--json", (Join-Path $Out "selfcheck.json"))
  if ($Deep) { $vargs += "--deep" }
  $sc = Start-Process -FilePath $backend -ArgumentList $vargs -PassThru -Wait -WindowStyle Hidden
  $rep = Get-Content (Join-Path $Out "selfcheck.json") -Raw | ConvertFrom-Json
  foreach ($c in $rep.checks) { Step ("selfcheck." + $c.id) $c.status $c.detail }
} else {
  Step "selfcheck" "skip" "backend not installed"
}

# 7. App start, stop, start (the shell starts the backend with a fresh token each time)
function Wait-Backend {
  for ($i = 0; $i -lt 90; $i++) {
    try { Invoke-RestMethod "http://127.0.0.1:8765/api/v1/health" -TimeoutSec 2 | Out-Null; return $true } catch { Start-Sleep 1 }
  }
  return $false
}
if (Test-Path $exe) {
  foreach ($round in 1, 2) {
    $app = Start-Process -FilePath $exe -PassThru
    if (Wait-Backend) { Step "app_start_$round" "pass" "backend answered on 127.0.0.1:8765" }
    else { Step "app_start_$round" "fail" "backend did not answer within 90 s" }
    try {
      Invoke-RestMethod "http://127.0.0.1:8765/api/v1/tasks" -TimeoutSec 3 | Out-Null
      Step "token_required_$round" "fail" "API answered without a token"
    } catch {
      if ($_.Exception.Response.StatusCode.value__ -eq 401) { Step "token_required_$round" "pass" "API refuses calls without the launch token" }
      else { Step "token_required_$round" "fail" $_.Exception.Message }
    }
    Get-Process -Name $exeName -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep 3
    $left = Get-Process -Name "aura-backend" -ErrorAction SilentlyContinue
    if ($left) { Step "backend_stops_$round" "fail" "aura-backend still running after AURA was force-closed (orphaned backend)"; $left | Stop-Process -Force }
    else { Step "backend_stops_$round" "pass" "backend stopped after AURA was force-closed" }
  }
} else {
  # Never skip silently: a missing app means the start/token/watchdog checks did not run.
  Step "app_start" "fail" "app not found in $Prog (looked for aura-desktop.exe and AURA.exe)"
}

# 8. Optional uninstall: data must stay
if ($TestUninstall) {
  $un = Join-Path $Prog "uninstall.exe"
  if (Test-Path $un) {
    Start-Process -FilePath $un -ArgumentList "/S" -Wait
    Start-Sleep 3
    if (Test-Path (Join-Path $Data "profiles")) { Step "uninstall_keeps_data" "pass" "data folder kept" }
    else { Step "uninstall_keeps_data" "fail" "data folder missing after uninstall (restore from the backup copy)" }
  } else { Step "uninstall_keeps_data" "skip" "uninstall.exe not found" }
}

$fails = @($Results.steps | Where-Object { $_.status -eq "fail" }).Count
$Results.finished = (Get-Date).ToString("s")
$Results.failures = $fails
$Results | ConvertTo-Json -Depth 6 | Set-Content (Join-Path $Out "summary.json") -Encoding utf8
Write-Host "`nResults: $Out\summary.json  ($fails failure(s))" -ForegroundColor Cyan
if ($fails -gt 0) { exit 1 }
