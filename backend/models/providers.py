"""Optional cloud providers (Claude, OpenAI) and the always-available offline fallback.

Cloud providers are used only when you add an API key to .env. Your data stays local otherwise.
"""
from __future__ import annotations

import httpx

from backend.models.base import ChatMessages, ModelResponse, ProviderError


class AnthropicProvider:
    name = "anthropic"
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str, model: str, timeout: float = 120.0) -> None:
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def available(self) -> bool:
        return bool(self.api_key)

    def chat(self, system: str, messages: ChatMessages) -> ModelResponse:
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        body = {"model": self.model, "max_tokens": 1500, "system": system, "messages": messages}
        try:
            r = httpx.post(self.URL, headers=headers, json=body, timeout=self.timeout)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(f"Claude request failed: {exc}") from exc
        data = r.json()
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
        return ModelResponse(text=text, provider=self.name, model=self.model, meta={"usage": data.get("usage")})


class OpenAIProvider:
    name = "openai"
    URL = "https://api.openai.com/v1/chat/completions"

    def __init__(self, api_key: str, model: str, timeout: float = 120.0) -> None:
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def available(self) -> bool:
        return bool(self.api_key)

    def chat(self, system: str, messages: ChatMessages) -> ModelResponse:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        body = {"model": self.model, "messages": [{"role": "system", "content": system}, *messages]}
        try:
            r = httpx.post(self.URL, headers=headers, json=body, timeout=self.timeout)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError(f"OpenAI request failed: {exc}") from exc
        data = r.json()
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
        return ModelResponse(text=text, provider=self.name, model=self.model, meta={"usage": data.get("usage")})


class OfflineProvider:
    """Deterministic fallback so AURA works before Ollama is installed."""

    name = "offline"
    model = "rules"

    def available(self) -> bool:
        return True

    def chat(self, system: str, messages: ChatMessages) -> ModelResponse:
        last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        agent = system.split("You are the ", 1)[-1].split(" inside", 1)[0] if "You are the " in system else "AURA"
        text = (
            f"{agent} here, running in offline mode because no language model is connected yet.\n\n"
            f"I have saved your request: \"{last[:300]}\"\n\n"
            "To get full answers, install Ollama and run `ollama pull qwen3:4b`, then ask again. "
            "Tasks and approvals still work in offline mode."
        )
        return ModelResponse(text=text, provider=self.name, model=self.model)
