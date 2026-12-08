"""Ollama adapter: local inference on the RTX 4060 via http://127.0.0.1:11434."""
from __future__ import annotations

import re

import httpx

from backend.models.base import ChatMessages, ModelResponse, ProviderError

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


EMBEDDING_HINTS = ("embed", "bge", "minilm", "e5-", "gte-", "nomic")
PREFERENCE = ("qwen3", "qwen2.5", "llama3", "gemma", "mistral", "phi")


def _matches(preferred: str, name: str) -> bool:
    return name == preferred or name.split(":")[0] == preferred or name.startswith(preferred)


def pick_model(preferred: str, installed: list[str]) -> str | None:
    """Your configured model if installed; otherwise the best installed chat model (embedding models
    are never used for chat). Nothing is downloaded."""
    for name in installed:
        if _matches(preferred, name):
            return name
    chat = [m for m in installed if not any(h in m.lower() for h in EMBEDDING_HINTS)]
    for family in PREFERENCE:
        for m in chat:
            if m.lower().startswith(family):
                return m
    return chat[0] if chat else None


class OllamaProvider:
    name = "ollama"

    def __init__(self, host: str, model: str, timeout: float = 120.0, num_ctx: int = 8192) -> None:
        self.num_ctx = num_ctx  # Ollama's default window is small and silently cuts long prompts
        self.host = host.rstrip("/")
        self.preferred = model  # what you configured
        self.model = model      # what is actually used (may fall back to an installed model)
        self.timeout = timeout

    def status(self) -> dict:
        try:
            r = httpx.get(f"{self.host}/api/tags", timeout=2.0)
            r.raise_for_status()
            models = [m.get("name", "") for m in r.json().get("models", [])]
            chosen = pick_model(self.preferred, models)
            if chosen:
                self.model = chosen
            return {"reachable": True, "models": models, "model_installed": chosen is not None,
                    "preferred": self.preferred, "active_model": chosen,
                    "fallback": bool(chosen) and not _matches(self.preferred, chosen)}
        except Exception as exc:  # noqa: BLE001
            return {"reachable": False, "models": [], "model_installed": False, "error": str(exc)[:200]}

    def available(self) -> bool:
        s = self.status()
        return bool(s["reachable"] and s["model_installed"])

    def chat(self, system: str, messages: ChatMessages) -> ModelResponse:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, *messages],
            "stream": False,
            "think": False,          # qwen3: answer directly; reasoning text never reaches you
            "keep_alive": "30m",     # stay loaded on the GPU between questions
            "options": {"temperature": 0.5, "top_p": 0.9, "num_ctx": self.num_ctx, "repeat_penalty": 1.05},
        }
        try:
            r = httpx.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
            if r.status_code == 400 and "think" in r.text.lower():  # older Ollama or a non-thinking model
                payload.pop("think")
                r = httpx.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama request failed: {exc}") from exc
        data = r.json()
        from backend.models.quality import clean_response
        text = clean_response(_THINK.sub("", data.get("message", {}).get("content", "")))
        if not text:
            raise ProviderError("Ollama returned an empty response")
        return ModelResponse(text=text, provider=self.name, model=self.model,
                             meta={"eval_count": data.get("eval_count"), "total_duration": data.get("total_duration")})
