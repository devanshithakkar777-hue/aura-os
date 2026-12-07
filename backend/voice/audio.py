"""Audio helpers: decode 16-bit PCM WAV into float samples for speech recognition."""
from __future__ import annotations

import io
import struct
import wave

TARGET_RATE = 16000


class AudioError(ValueError):
    pass


def wav_to_float32(data: bytes):
    """Return (numpy float32 mono array at 16 kHz, duration seconds)."""
    import numpy as np  # numpy ships with faster-whisper

    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            channels, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(frames)
    except (wave.Error, EOFError) as exc:
        raise AudioError(f"expected a PCM WAV file: {exc}") from exc
    if width != 2:
        raise AudioError("expected 16-bit PCM audio")
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if rate != TARGET_RATE and len(samples):
        n = int(len(samples) * TARGET_RATE / rate)
        samples = np.interp(np.linspace(0, len(samples), n, endpoint=False), np.arange(len(samples)), samples)
        samples = samples.astype(np.float32)
    return samples, len(samples) / TARGET_RATE


def pcm16_to_wav(pcm: bytes, rate: int = TARGET_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def silence_wav(seconds: float = 0.2) -> bytes:
    return pcm16_to_wav(struct.pack("<h", 0) * int(TARGET_RATE * seconds))
