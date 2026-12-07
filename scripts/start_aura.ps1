# Development launch: backend in its own window, then the Tauri desktop app (hot reload).
$Root = Split-Path -Parent $PSScriptRoot
Start-Process -FilePath "$Root\scripts\start_backend.bat" -WindowStyle Minimized
Set-Location "$Root\apps\desktop"
npm run tauri dev
