"""Text-to-speech with Piper (local). Voice models live in data/models/piper/<voice>.onnx(.json).

If Piper or a voice for the language is missing, synthesize() returns None and the desktop app
speaks with a Windows system voice instead, so speech always works.
"""
from __future__ import annotations

import io
import logging
import threading
import wave
from pathlib import Path

from backend.config.settings import Settings

log = logging.getLogger("aura.voice.tts")


def _piper_voice_class():
    try:
        from piper_tts import PiperVoice  # piper-tts >= 1.3
    except ImportError:
        from piper import PiperVoice  # older piper-tts
    return PiperVoice


class SpeechSynthesizer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._voices: dict[str, object] = {}
        self._lock = threading.Lock()

    @staticmethod
    def installed() -> bool:
        try:
            _piper_voice_class()
            return True
        except ImportError:
            return False

    def voice_path(self, language: str) -> Path | None:
        name = self.settings.piper_voices.get(language)
        if not name:
            return None
        path = self.settings.piper_dir / f"{name}.onnx"
        return path if path.is_file() else None

    def status(self) -> dict:
        return {
            "installed": self.installed(),
            "voices": {lang: {"voice": self.settings.piper_voices.get(lang), "ready": self.voice_path(lang) is not None}
                       for lang in self.settings.voice_languages},
            "voices_dir": str(self.settings.piper_dir),
        }

    def can_speak(self, language: str) -> bool:
        return self.installed() and self.voice_path(language) is not None

    def synthesize(self, text: str, language: str = "en") -> bytes | None:
        if not text.strip() or not self.can_speak(language):
            return None
        with self._lock:
            voice = self._voices.get(language)
            if voice is None:
                voice = _piper_voice_class().load(str(self.voice_path(language)))
                self._voices[language] = voice
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wav_file:
                if hasattr(voice, "synthesize_wav"):
                    voice.synthesize_wav(text, wav_file)
                else:  # piper-tts < 1.3
                    voice.synthesize(text, wav_file)
            return buf.getvalue()
