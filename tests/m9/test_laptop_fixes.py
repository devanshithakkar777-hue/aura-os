"""Fixes found by end-to-end testing on Devanshi's laptop (2026-12-08)."""
from __future__ import annotations

import io
import json
import struct
import wave
from pathlib import Path

from backend.voice import stt

ROOT = Path(__file__).resolve().parents[2]


def test_urdu_is_merged_into_hindi_and_choice_stays_in_allowed():
    probs = [("ur", 0.5), ("hi", 0.2), ("en", 0.25), ("pa", 0.05)]
    assert stt.pick_language(probs, ("en", "hi", "de")) == ("hi", 0.7)
    assert stt.pick_language([("fr", 0.9), ("en", 0.1)], ("en", "hi")) == ("en", 0.1)


def _wav(seconds=1.0):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(struct.pack("<" + "h" * int(16000 * seconds), *([1000, -1000] * int(8000 * seconds))))
    return buf.getvalue()


class Seg:
    def __init__(self, t):
        self.text = t


class Info:
    language, language_probability, all_language_probs = "ur", 0.6, [("ur", 0.6), ("hi", 0.3), ("en", 0.1)]


def test_detects_hindi_and_falls_back_to_cpu_after_gpu_failure(settings, monkeypatch):
    loads = []

    class FakeModel:
        def __init__(self, device):
            self.device = device

        def detect_language(self, audio):
            return "ur", 0.6, [("ur", 0.6), ("hi", 0.3), ("en", 0.1)]

        def transcribe(self, audio, language=None, **kw):
            def gen():
                if self.device == "cuda":
                    raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
                yield Seg("kal mera exam hai")
            return gen(), Info()

    rec = stt.SpeechRecognizer(settings)

    def fake_load():
        if rec._model is None:
            dev = "cpu" if rec._cpu_only else "cuda"
            loads.append((dev, rec._model_name(dev)))
            rec._model, rec._device = FakeModel(dev), dev
        return rec._model
    monkeypatch.setattr(rec, "_load", fake_load)
    out = rec.transcribe(_wav())
    assert out["text"] == "kal mera exam hai" and out["language"] == "hi" and out["probability"] == 0.9
    assert loads == [("cuda", "large-v3-turbo"), ("cpu", "small")]  # auto model per device
    rec.transcribe(_wav())
    assert len(loads) == 2 and rec._cpu_only and "GPU failed" in rec.status()["error"]


def test_bundle_keeps_backend_tree_and_installer_never_uses_data_folder():
    bundle = json.loads((ROOT / "apps/desktop/src-tauri/tauri.bundle.json").read_text())
    assert bundle["bundle"]["resources"] == {"../../../dist-backend/aura-backend/": "backend/"}
    conf = json.loads((ROOT / "apps/desktop/src-tauri/tauri.conf.json").read_text())
    hooks = conf["bundle"]["windows"]["nsis"]["installerHooks"]
    nsh = (ROOT / "apps/desktop/src-tauri" / hooks).read_text()
    assert r'StrCpy $INSTDIR "$LOCALAPPDATA\Programs\AURA"' in nsh and r'RMDir /r "$INSTDIR\backend"' in nsh
    assert "profiles" not in nsh  # never touches your data
    spec = (ROOT / "scripts/aura-backend.spec").read_text()
    assert '"playwright"' in spec and "nvidia.cublas" in spec
    assert "release/" in (ROOT / ".gitignore").read_text()
    assert 'src-tauri/**' in (ROOT / "apps/desktop/vite.config.ts").read_text()


def test_main_survives_missing_std_streams():
    src = (ROOT / "backend/__main__.py").read_text()
    assert src.index("os.devnull") < src.index("from backend.api.main import run")


def test_short_pieces_and_calendar_escape():
    from backend.connectors.calendar import _esc
    from backend.missions.planner import objective_constraints
    assert objective_constraints("Write a haiku about monsoon in Pune")["min_chars"] == 30
    assert _esc("a;b,c") == "a\;b\\,c"


def test_gujarati_not_in_default_voice_languages():
    from backend.config.settings import Settings
    assert "gu" not in Settings().voice_languages
