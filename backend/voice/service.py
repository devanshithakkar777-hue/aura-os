"""Facade the API uses for everything voice."""
from __future__ import annotations

from backend.config.settings import Settings
from backend.voice.stt import SpeechRecognizer
from backend.voice.tts import SpeechSynthesizer
from backend.voice.wake import WakeWordEngine

PERSONA = {
    "voice": "professional executive assistant",
    "personality": "adaptive: professional for work, warmer for personal topics",
}


class VoiceService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.stt = SpeechRecognizer(settings)
        self.tts = SpeechSynthesizer(settings)
        self.wake = WakeWordEngine(settings)

    def status(self) -> dict:
        stt, tts, wake = self.stt.status(), self.tts.status(), self.wake.status()
        return {
            "enabled": self.settings.voice_enabled,
            "push_to_talk": self.settings.voice_enabled and stt["installed"],
            "wake_word": self.settings.voice_enabled and wake["ready"],
            "stt": stt,
            "tts": tts,
            "wake": wake,
            "persona": PERSONA,
            "spoken_approvals": True,
        }
