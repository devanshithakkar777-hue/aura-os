# PyInstaller spec: builds dist-backend/aura-backend/aura-backend.exe (one-folder, fast start).
# Run from the repo root:  pyinstaller scripts/aura-backend.spec --noconfirm --distpath dist-backend
from PyInstaller.utils.hooks import collect_all, collect_submodules

hidden = collect_submodules("backend") + collect_submodules("uvicorn") + ["keyring.backends.Windows", "sqlcipher3", "sqlcipher3.dbapi2"]
datas, binaries = [("../backend/memory/migrations/*.sql", "backend/memory/migrations")], []  # schema migrations are read from disk
# Voice, browser (Playwright) and CUDA (cuBLAS/cuDNN for GPU Whisper) packages are bundled only if installed.
for pkg in ("faster_whisper", "ctranslate2", "piper_tts", "piper", "openwakeword", "onnxruntime", "av", "tokenizers",
            "playwright", "nvidia.cublas", "nvidia.cudnn", "docx", "pptx", "openpyxl"):  # docx/pptx carry template files
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hidden += h
    except Exception:
        pass

a = Analysis(["../backend/__main__.py"], pathex=[".."], binaries=binaries, datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "matplotlib", "IPython", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="aura-backend", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="aura-backend")
