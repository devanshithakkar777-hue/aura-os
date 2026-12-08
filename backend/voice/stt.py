"""Speech-to-text with faster-whisper (multilingual, local). Silero VAD is applied through
faster-whisper's built-in vad_filter to trim silence and detect speech boundaries."""
from __future__ import annotations

import glob
import logging
import os
import sys
import threading

from backend.config.settings import Settings
from backend.voice.audio import wav_to_float32

log = logging.getLogger("aura.voice.stt")


def add_cuda_dll_dirs() -> list[str]:
    """GPU Whisper (CTranslate2) needs cuBLAS/cuDNN DLLs. pip's nvidia-cublas-cu12 / nvidia-cudnn-cu12
    put them in site-packages/nvidia/*/bin, which Windows does not search; the packaged app has them
    under _internal/nvidia. Without this, CUDA fails with "cublas64_12.dll not found"."""
    if os.name != "nt":
        return []
    roots = [p for p in sys.path if p.endswith("site-packages")] + [getattr(sys, "_MEIPASS", "")]
    added = []
    for root in filter(None, roots):
        for d in glob.glob(os.path.join(root, "nvidia", "*", "bin")):
            try:
                os.add_dll_directory(d)
                os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
                added.append(d)
            except OSError:
                pass
    return added


def pick_language(probs: list[tuple[str, float]] | dict, allowed: tuple[str, ...]) -> tuple[str, float]:
    """Whisper often labels Hindi and Hinglish speech as Urdu (same spoken language, different script).
    Merge Urdu into Hindi, then choose the most likely language you enabled."""
    scores = dict(probs)
    if "ur" in scores:
        scores["hi"] = scores.get("hi", 0.0) + scores.pop("ur")
    best = max((lang for lang in allowed if lang in scores), key=lambda lang: scores[lang], default=None)
    return (best, round(scores[best], 3)) if best else ((allowed[0] if allowed else "en"), 0.0)


class SpeechRecognizer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model = None
        self._device = None
        self._lock = threading.Lock()
        self._error: str | None = None
        self._cpu_only = False  # set after a GPU failure: stay on CPU instead of failing every request

    @staticmethod
    def installed() -> bool:
        try:
            import faster_whisper  # noqa: F401
            return True
        except ImportError:
            return False

    def status(self) -> dict:
        return {"installed": self.installed(), "model": self._model_name(self._device or ""), "loaded": self._model is not None,
                "device": self._device, "languages": list(self.settings.voice_languages), "error": self._error}

    def _model_name(self, device: str) -> str:
        """'auto' = large-v3-turbo on a CUDA GPU (accurate for Hindi/Hinglish), small on CPU (fast)."""
        name = self.settings.whisper_model
        if name != "auto":
            return name
        return "large-v3-turbo" if device == "cuda" else "small"

    def _load(self):
        if self._model is not None:
            return self._model
        add_cuda_dll_dirs()
        from faster_whisper import WhisperModel

        wanted = "cpu" if self._cpu_only else self.settings.whisper_device
        attempts = [("cuda", "float16"), ("cpu", "int8")] if wanted == "auto" else \
            [(wanted, "float16" if wanted == "cuda" else "int8")]
        last: Exception | None = None
        for device, compute in attempts:
            try:
                name = self._model_name(device)
                model = WhisperModel(name, device=device, compute_type=compute,
                                     download_root=str(self.settings.models_dir / "whisper"))
                self._model, self._device, self._error = model, device, None
                log.info("Loaded whisper %s on %s", name, device)
                return model
            except Exception as exc:  # noqa: BLE001 - CUDA libs missing etc.
                last = exc
                log.warning("whisper on %s failed: %s", device, exc)
        self._error = str(last)[:300]
        raise RuntimeError(f"Could not load speech model: {last}")

    def _run(self, audio, language: str | None) -> dict:
        model = self._load()
        allowed = tuple(self.settings.voice_languages)
        lang, prob = (language, 1.0) if language in allowed else (None, 0.0)
        if lang is None and hasattr(model, "detect_language"):
            try:
                _, _, all_probs = model.detect_language(audio)
                lang, prob = pick_language(all_probs, allowed)
            except Exception as exc:  # noqa: BLE001 - older faster-whisper or a VAD edge case
                log.info("language detection failed, letting whisper decide: %s", exc)
        segments, info = model.transcribe(audio, language=lang, vad_filter=True, beam_size=5,
                                          condition_on_previous_text=False)
        text = " ".join(seg.text.strip() for seg in segments).strip()  # decoding happens here (may hit CUDA)
        if lang is None:
            lang, prob = pick_language(getattr(info, "all_language_probs", None) or [(info.language, info.language_probability)],
                                       allowed)
        return {"text": text, "language": lang, "probability": round(prob or info.language_probability, 3)}

    def transcribe(self, wav_bytes: bytes, language: str | None = None) -> dict:
        audio, duration = wav_to_float32(wav_bytes)
        if duration < 0.3:
            return {"text": "", "language": language or "en", "probability": 0.0, "duration": duration}
        with self._lock:
            try:
                out = self._run(audio, language)
            except Exception as exc:  # noqa: BLE001
                if self._device != "cuda":
                    raise
                # GPU inference failed (missing cuBLAS/cuDNN, out of memory...): switch to CPU for good
                # rather than failing, or hanging, on every request.
                log.warning("GPU transcription failed, switching to CPU: %s", exc)
                self._error = f"GPU failed, using CPU: {str(exc)[:200]}"
                self._model, self._device, self._cpu_only = None, None, True
                out = self._run(audio, language)
        return {**out, "duration": round(duration, 2)}
