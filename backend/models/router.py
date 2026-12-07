"""Model router: picks a provider for each request.

Order in auto mode: Ollama (local) -> Claude -> OpenAI -> offline fallback. If the preferred
provider fails mid-request, the router falls back down the list so AURA always answers.
"""
from __future__ import annotations

import logging
import time

from backend.config.settings import Settings
from backend.models.base import ChatMessages, ModelResponse, ProviderError
from backend.models.ollama import OllamaProvider
from backend.models.providers import AnthropicProvider, OfflineProvider, OpenAIProvider

log = logging.getLogger("aura.models")


class ModelRouter:
    def __init__(self, settings: Settings, secrets=None) -> None:
        self.settings = settings
        self.secrets = secrets
        self.ollama = OllamaProvider(settings.ollama_host, settings.ollama_model, settings.request_timeout)
        self.anthropic = AnthropicProvider(settings.anthropic_api_key, settings.anthropic_model,
                                           settings.request_timeout)
        self.openai = OpenAIProvider(settings.openai_api_key, settings.openai_model, settings.request_timeout)
        self.offline = OfflineProvider()
        self._ollama_cache: tuple[float, bool] = (0.0, False)

    def _ollama_ok(self) -> bool:
        ts, ok = self._ollama_cache
        if time.monotonic() - ts > 15:
            ok = self.ollama.available()
            self._ollama_cache = (time.monotonic(), ok)
        return ok

    def _refresh_keys(self) -> None:
        """Keys are read from the secret store on each request, so a key saved in Settings works at once."""
        if self.secrets is not None:
            self.anthropic.api_key = self.secrets.get("ANTHROPIC_API_KEY")
            self.openai.api_key = self.secrets.get("OPENAI_API_KEY")

    def candidates(self) -> list:
        self._refresh_keys()
        order = {
            "ollama": [self.ollama],
            "anthropic": [self.anthropic],
            "openai": [self.openai],
            "offline": [],
        }.get(self.settings.provider)
        if order is None:  # auto
            order = []
            if self._ollama_ok():
                order.append(self.ollama)
            order += [p for p in (self.anthropic, self.openai) if p.available()]
        return [*order, self.offline]

    def chat(self, system: str, messages: ChatMessages) -> ModelResponse:
        errors: list[str] = []
        for provider in self.candidates():
            try:
                resp = provider.chat(system, messages)
                if errors:
                    resp.meta["fallback_errors"] = errors
                return resp
            except ProviderError as exc:
                log.warning("provider %s failed: %s", provider.name, exc)
                errors.append(f"{provider.name}: {exc}")
                if provider is self.ollama:
                    self._ollama_cache = (time.monotonic(), False)
        raise RuntimeError("unreachable: offline provider always answers")

    def status(self) -> dict:
        return {
            "mode": self.settings.provider,
            "active": self.candidates()[0].name,
            "ollama": {"host": self.settings.ollama_host, **(st := self.ollama.status()),
                       "model": st.get("active_model") or self.settings.ollama_model},
            "anthropic": {"configured": self.anthropic.available(), "model": self.settings.anthropic_model},
            "openai": {"configured": self.openai.available(), "model": self.settings.openai_model},
        }
