"""Wake-word detection for "Hey AURA" with openWakeWord.

The slot is pluggable: drop a custom-trained model at data/models/wake/hey_aura.onnx. AURA never
substitutes a different phrase (such as "hey jarvis"). With no model, wake mode reports itself
unavailable and the desktop app stays on push-to-talk.
"""
from __future__ import annotations

import inspect
import logging
import threading

from backend.config.settings import Settings

log = logging.getLogger("aura.voice.wake")
FRAME_SAMPLES = 1280  # 80 ms at 16 kHz, what openWakeWord expects


class WakeWordUnavailable(RuntimeError):
    pass


class WakeWordEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()

    @staticmethod
    def installed() -> bool:
        try:
            import openwakeword  # noqa: F401
            return True
        except ImportError:
            return False

    def status(self) -> dict:
        path = self.settings.wake_model_path
        ready = self.installed() and path.is_file()
        reason = None
        if not self.installed():
            reason = "openwakeword is not installed (pip install -r requirements-voice.txt)"
        elif not path.is_file():
            reason = f"No 'Hey AURA' model yet. Train one and save it as {path}"
        return {"phrase": "Hey AURA", "installed": self.installed(), "model_path": str(path),
                "model_present": path.is_file(), "ready": ready, "reason": reason,
                "threshold": self.settings.wake_threshold}

    def create_detector(self) -> "WakeDetector":
        st = self.status()
        if not st["ready"]:
            raise WakeWordUnavailable(st["reason"])
        return WakeDetector(str(self.settings.wake_model_path), self.settings.wake_threshold)


class WakeDetector:
    """One detector per listening session (holds the model's rolling audio state)."""

    def __init__(self, model_path: str, threshold: float) -> None:
        import numpy as np
        from openwakeword.model import Model

        params = inspect.signature(Model.__init__).parameters
        if "wakeword_models" in params:  # openwakeword >= 0.5
            self.model = Model(wakeword_models=[model_path], inference_framework="onnx")
        else:  # 0.4.x
            self.model = Model(wakeword_model_paths=[model_path])
        self.threshold = threshold
        self._np = np
        self._buffer = np.zeros(0, dtype=np.int16)

    def feed(self, pcm16: bytes) -> float | None:
        """Feed raw 16 kHz int16 PCM. Returns the score when the wake word is detected."""
        np = self._np
        self._buffer = np.concatenate([self._buffer, np.frombuffer(pcm16, dtype="<i2")])
        best = 0.0
        while len(self._buffer) >= FRAME_SAMPLES:
            frame, self._buffer = self._buffer[:FRAME_SAMPLES], self._buffer[FRAME_SAMPLES:]
            scores = self.model.predict(frame)
            best = max(best, max(scores.values()) if scores else 0.0)
        if best >= self.threshold:
            self.model.reset()
            return float(best)
        return None
