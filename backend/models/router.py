"""Model router: picks a model for each request.

- Local first: Ollama (qwen3:8b by default) answers everyday requests on your GPU.
- Harder requests (planning, research, writing, code, long questions) go to the cloud model you
  chose in Settings, if you added a key: Claude, or a free one (Gemini, Groq, OpenRouter).
- Sensitive requests (passwords, bank, health, ID numbers...) never leave the PC.
- Cloud models get no profile, memory or World Model facts unless you turn that on.
- A local gateway (FreeLLMAPI, OmniRoute) counts as a cloud model: it forwards to third parties.
- Any failure or rate limit falls through to the next option, ending with local, then offline,
  so AURA always answers and says which model it used.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from backend.config.settings import Settings
from backend.models.base import ChatMessages, ModelResponse, ProviderError
from backend.models.ollama import OllamaProvider
from backend.models.providers import CLOUD_ORDER, PRESETS, CloudProvider, OfflineProvider, is_loopback_url
from backend.models import quality

log = logging.getLogger("aura.models")


class Routing(BaseModel):
    local_model: str = ""                       # "" = settings.ollama_model
    cloud: str = Field("auto", pattern=r"^(auto|off|claude|gemini|groq|openrouter|gateway|openai)$")
    cloud_for: str = Field("hard", pattern=r"^(hard|all|fallback)$")  # which requests may use the cloud
    share_context: bool = False                 # send profile/memory facts to cloud models
    models: dict[str, str] = Field(default_factory=dict)  # preset id -> model override
    num_ctx: int = Field(8192, ge=2048, le=32768)
    gateway_url: str = PRESETS["gateway"].base_url  # local OpenAI-compatible gateway; must be on this PC

    @field_validator("gateway_url")
    @classmethod
    def _gateway_local(cls, v: str) -> str:
        v = (v or "").strip() or PRESETS["gateway"].base_url
        if not is_loopback_url(v):
            raise ValueError("the gateway address must be on this PC, for example http://127.0.0.1:3001/v1")
        return v


class ModelRouter:
    def __init__(self, settings: Settings, secrets=None) -> None:
        self.settings = settings
        self.secrets = secrets
        self.routing = self._load()
        self.ollama = OllamaProvider(settings.ollama_host, self.routing.local_model or settings.ollama_model,
                                     settings.request_timeout, num_ctx=self.routing.num_ctx)
        self.cloud: dict[str, CloudProvider] = {
            pid: CloudProvider(p, secrets, model=self.routing.models.get(pid) or self._legacy_model(pid),
                               timeout=settings.request_timeout,
                               api_key={"claude": settings.anthropic_api_key,
                                        "openai": settings.openai_api_key}.get(pid, "") if secrets is None else "")
            for pid, p in PRESETS.items()}
        self.cloud["gateway"].base_url = self.routing.gateway_url
        self.offline = OfflineProvider()
        self._ollama_cache: tuple[float, bool] = (0.0, False)

    # legacy attribute names used elsewhere
    @property
    def anthropic(self) -> CloudProvider:
        return self.cloud["claude"]

    @property
    def openai(self) -> CloudProvider:
        return self.cloud["openai"]

    def _legacy_model(self, pid: str) -> str | None:
        return {"claude": self.settings.anthropic_model, "openai": self.settings.openai_model}.get(pid)

    # ---- routing settings (per profile, a small JSON file next to the database) ---------------------
    @property
    def _path(self) -> Path:
        return self.settings.profile_dir / "models.json"

    def _load(self) -> Routing:
        try:
            return Routing(**json.loads(self._path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return Routing()

    def set_routing(self, r: Routing) -> dict:
        self.routing = r
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(r.model_dump_json(indent=2), encoding="utf-8")
        self.ollama.preferred = self.ollama.model = r.local_model or self.settings.ollama_model
        self.ollama.num_ctx = r.num_ctx
        self._ollama_cache = (0.0, False)
        for pid, p in self.cloud.items():
            p.model = r.models.get(pid) or self._legacy_model(pid) or PRESETS[pid].model
        self.cloud["gateway"].base_url = r.gateway_url
        self.cloud["gateway"].cooldown.until = 0.0
        return self.routing_status()

    # ---- provider choice ---------------------------------------------------------------------------
    def _ollama_ok(self) -> bool:
        ts, ok = self._ollama_cache
        if time.monotonic() - ts > 15:
            ok = self.ollama.available()
            self._ollama_cache = (time.monotonic(), ok)
        return ok

    def _clouds(self) -> list[CloudProvider]:
        if self.routing.cloud == "off":
            return []
        ids = CLOUD_ORDER if self.routing.cloud == "auto" else \
            [self.routing.cloud] + [i for i in CLOUD_ORDER if i != self.routing.cloud]
        return [self.cloud[i] for i in ids if self.cloud[i].available()]

    def candidates(self, level: str = "simple", sensitive: bool = False) -> list:
        mode = self.settings.provider
        if mode == "ollama":
            return [self.ollama, self.offline]
        if mode in ("anthropic", "claude"):
            return [self.cloud["claude"], self.offline]
        if mode == "openai":
            return [self.cloud["openai"], self.offline]
        if mode == "offline":
            return [self.offline]
        local = [self.ollama] if self._ollama_ok() else []
        clouds = [] if sensitive or getattr(self, "cloud_off", lambda: False)() else self._clouds()
        if clouds and (self.routing.cloud_for == "all" or (self.routing.cloud_for == "hard" and level == "hard")):
            return [*clouds, *local, self.offline]
        if not local:  # no local model running: the cloud is the fallback (never for sensitive requests)
            return [*clouds, self.offline]
        return [*local, *clouds, self.offline]

    def chat(self, system: str, messages: ChatMessages, *, level: str | None = None, sensitive: bool | None = None,
             cloud_system: str | None = None, on_delta=None, stop=None) -> ModelResponse:
        """on_delta(text): stream tokens as they arrive (local models stream; others send the whole answer
        at once). stop: a threading.Event; when set, a streaming model stops and the partial text is kept."""
        last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        level = level or quality.difficulty(last, len(messages))
        sensitive = quality.is_sensitive(last) if sensitive is None else sensitive
        errors: list[str] = []
        for provider in self.candidates(level, sensitive):
            prompt = system
            if isinstance(provider, CloudProvider) and cloud_system is not None and not self.routing.share_context:
                prompt = cloud_system
            try:
                if on_delta is not None and hasattr(provider, "stream"):
                    resp = provider.stream(prompt, messages, on_delta, stop)
                else:
                    resp = provider.chat(prompt, messages)
                    if on_delta is not None:
                        on_delta(resp.text)
            except ProviderError as exc:
                log.warning("provider %s failed: %s", provider.name, exc)
                errors.append(f"{provider.name}: {exc}")
                if provider is self.ollama:
                    self._ollama_cache = (time.monotonic(), False)
                continue
            resp.text = quality.clean_response(resp.text) if provider is not self.offline else resp.text
            resp.meta.update(level=level, sensitive=sensitive, **({"fallback_errors": errors} if errors else {}))
            return resp
        raise RuntimeError("unreachable: offline provider always answers")

    # ---- status ------------------------------------------------------------------------------------
    def routing_status(self) -> dict[str, Any]:
        return {"routing": self.routing.model_dump(), "default_local_model": self.settings.ollama_model,
                "providers": [{"id": p.id, "label": p.label, "model": self.cloud[p.id].model, "default_model": p.model,
                               "key_set": bool(self.cloud[p.id].api_key), "cooling_down": self.cloud[p.id].cooldown.cooling(),
                               "free": p.free, "key_url": p.key_url, "note": p.note, "secret": p.secret,
                               **({"base_url": self.cloud[p.id].base_url} if p.local_gateway else {})}
                              for p in PRESETS.values()],
                "free_tier_notice": "Free tiers (Gemini, Groq, OpenRouter, and whatever a local gateway forwards to) may use what you send to improve their "
                                    "models. AURA keeps sensitive requests on this PC and, unless you allow it, "
                                    "sends cloud models no profile or memory facts."}

    def status(self) -> dict:
        first = self.candidates()[0]
        return {
            "mode": self.settings.provider,
            "active": first.name,
            "active_model": first.model,
            "hard_requests": self.candidates("hard")[0].name,
            "ollama": {"host": self.settings.ollama_host, **(st := self.ollama.status()),
                       "model": st.get("active_model") or self.ollama.preferred},
            "anthropic": {"configured": bool(self.cloud["claude"].api_key), "model": self.cloud["claude"].model},
            "openai": {"configured": bool(self.cloud["openai"].api_key), "model": self.cloud["openai"].model},
            "cloud": [{"id": i, "configured": bool(self.cloud[i].api_key), "model": self.cloud[i].model}
                      for i in CLOUD_ORDER],
        }
