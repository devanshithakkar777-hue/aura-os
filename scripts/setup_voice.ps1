# Optional: installs the local voice stack into .venv and downloads voices (~0.5-1.5 GB total).
# Nothing is sent to the cloud at runtime; downloads happen once.
param([string]$WhisperModel = "small")
# Continue: Windows PowerShell 5.1 treats stderr from pip/npm/cargo as fatal under Stop; exit codes are checked.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Run .\scripts\setup_windows.ps1 first." }

& $py -m pip install -r requirements-voice.txt

# Optional GPU speech recognition (RTX 4060). Falls back to CPU automatically if this is skipped.
$gpu = Read-Host "Install NVIDIA CUDA libraries for faster speech recognition (~1 GB)? [y/N]"
if ($gpu -eq "y") { & $py -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*" }

$voices = "data\models\piper"
New-Item -ItemType Directory -Force $voices | Out-Null
foreach ($v in @("en_US-lessac-medium", "hi_IN-pratham-medium", "de_DE-thorsten-medium")) {
  Write-Host "Downloading Piper voice $v"
  & $py -m piper_tts.download_voices --download-dir $voices $v
  if ($LASTEXITCODE -ne 0) { & $py -m piper.download_voices --download-dir $voices $v }
}
Write-Host "Gujarati speech output uses a Windows voice until a Piper voice is verified."

# openWakeWord feature models (melspectrogram/embedding). The 'Hey AURA' model itself must be trained.
& $py -c "import openwakeword.utils as u; u.download_models(model_names=['__none__'])" 2>$null

Write-Host "Pre-downloading faster-whisper '$WhisperModel'..."
& $py -c "from faster_whisper import WhisperModel; WhisperModel('$WhisperModel', device='cpu', compute_type='int8', download_root='data/models/whisper')"

Write-Host "`nVoice ready. Push-to-talk works now (hold Space)." -ForegroundColor Green
Write-Host "Wake word: train a 'Hey AURA' model (docs\VOICE.md) and save it as data\models\wake\hey_aura.onnx" -ForegroundColor Yellow
