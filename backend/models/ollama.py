"""Ollama adapter: local inference on the RTX 4060 via http://127.0.0.1:11434."""
from __future__ import annotations

import re

import httpx

from backend.models.base import ChatMessages, ModelResponse, ProviderError

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


class OllamaProvider:
    name = "ollama"

    def __init__(self, host: str, model: str, timeout: float = 120.0) -> None:
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout

    def status(self) -> dict:
        try:
            r = httpx.get(f"{self.host}/api/tags", timeout=2.0)
            r.raise_for_status()
            models = [m.get("name", "") for m in r.json().get("models", [])]
            installed = any(m == self.model or m.split(":")[0] == self.model for m in models) or \
                any(m.startswith(self.model) for m in models)
            return {"reachable": True, "models": models, "model_installed": installed}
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
            "options": {"temperature": 0.4},
        }
        try:
            r = httpx.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama request failed: {exc}") from exc
        data = r.json()
        text = _THINK.sub("", data.get("message", {}).get("content", "")).strip()
        if not text:
            raise ProviderError("Ollama returned an empty response")
        return ModelResponse(text=text, provider=self.name, model=self.model,
                             meta={"eval_count": data.get("eval_count"), "total_duration": data.get("total_duration")})
