"""Speech-to-text with faster-whisper (multilingual, local). Silero VAD is applied through
faster-whisper's built-in vad_filter to trim silence and detect speech boundaries."""
from __future__ import annotations

import logging
import threading

from backend.config.settings import Settings
from backend.voice.audio import wav_to_float32

log = logging.getLogger("aura.voice.stt")


class SpeechRecognizer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model = None
        self._device = None
        self._lock = threading.Lock()
        self._error: str | None = None

    @staticmethod
    def installed() -> bool:
        try:
            import faster_whisper  # noqa: F401
            return True
        except ImportError:
            return False

    def status(self) -> dict:
        return {"installed": self.installed(), "model": self.settings.whisper_model, "loaded": self._model is not None,
                "device": self._device, "languages": list(self.settings.voice_languages), "error": self._error}

    def _load(self):
        if self._model is not None:
            return self._model
        from faster_whisper import WhisperModel

        wanted = self.settings.whisper_device
        attempts = [("cuda", "float16"), ("cpu", "int8")] if wanted == "auto" else \
            [(wanted, "float16" if wanted == "cuda" else "int8")]
        last: Exception | None = None
        for device, compute in attempts:
            try:
                model = WhisperModel(self.settings.whisper_model, device=device, compute_type=compute,
                                     download_root=str(self.settings.models_dir / "whisper"))
                self._model, self._device, self._error = model, device, None
                log.info("Loaded whisper %s on %s", self.settings.whisper_model, device)
                return model
            except Exception as exc:  # noqa: BLE001 - CUDA libs missing etc.
                last = exc
                log.warning("whisper on %s failed: %s", device, exc)
        self._error = str(last)[:300]
        raise RuntimeError(f"Could not load speech model: {last}")

    def transcribe(self, wav_bytes: bytes, language: str | None = None) -> dict:
        audio, duration = wav_to_float32(wav_bytes)
        if duration < 0.3:
            return {"text": "", "language": language or "en", "probability": 0.0, "duration": duration}
        with self._lock:
            model = self._load()
            lang = language if language in self.settings.voice_languages else None
            segments, info = model.transcribe(audio, language=lang, vad_filter=True, beam_size=5,
                                              condition_on_previous_text=False)
            text = " ".join(s.text.strip() for s in segments).strip()
        detected = info.language
        if detected not in self.settings.voice_languages:
            # Keep AURA within the configured languages; Whisper sometimes mislabels Gujarati/Hindi.
            detected = lang or "en"
        return {"text": text, "language": detected, "probability": round(info.language_probability, 3),
                "duration": round(duration, 2)}
