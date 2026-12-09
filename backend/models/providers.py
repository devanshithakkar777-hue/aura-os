"""Cloud providers (all optional) and the always-available offline fallback.

Cloud models are used only when you add a key in Settings (stored in Windows Credential Manager,
never in env files). Several are free: Gemini (Google AI Studio free tier), Groq and OpenRouter's
free models. They all speak the OpenAI chat format, so one adapter serves them; Claude has its own.

Free tiers may use your prompts to improve their models. AURA therefore keeps sensitive requests
local and, by default, sends cloud models no profile, memory or World Model facts.

A 429 (rate limit) or 5xx puts that provider on a short cool-down and AURA falls back to the next
one, ending with your local model.

A local LLM gateway (FreeLLMAPI, OmniRoute or any OpenAI-compatible router running on this PC) is
one more optional provider. Its address must be on this machine (127.0.0.1 / localhost), but the
gateway itself forwards prompts to third-party free tiers, so AURA treats it exactly like a cloud
model: never used for sensitive requests, no profile or memory unless allowed, free-tier notice on."""
from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from backend.models.base import ChatMessages, ModelResponse, ProviderError


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    kind: str          # "openai" (OpenAI-compatible) | "anthropic"
    base_url: str
    model: str         # default model, editable in Settings
    secret: str        # name in the secret store
    free: bool         # has a free tier that may train on prompts
    key_url: str       # where you get a key
    note: str = ""
    local_gateway: bool = False  # base_url is user-set and must be loopback


PRESETS: dict[str, Preset] = {p.id: p for p in [
    Preset("claude", "Claude (Anthropic)", "anthropic", "https://api.anthropic.com/v1/messages", "claude-sonnet-5-5",
           "ANTHROPIC_API_KEY", False, "https://console.anthropic.com/settings/keys",
           "Paid per use. Strongest for planning, writing and reasoning."),
    Preset("gemini", "Gemini (Google AI Studio)", "openai", "https://generativelanguage.googleapis.com/v1beta/openai",
           "gemini-flash-latest", "GEMINI_API_KEY", True, "https://aistudio.google.com/apikey",
           "Free tier with daily limits. Google may use free-tier prompts to improve its products."),
    Preset("groq", "Groq", "openai", "https://api.groq.com/openai/v1", "openai/gpt-oss-120b", "GROQ_API_KEY", True,
           "https://console.groq.com/keys", "Free tier with per-minute limits. Very fast open models."),
    Preset("openrouter", "OpenRouter (free models)", "openai", "https://openrouter.ai/api/v1", "openrouter/free",
           "OPENROUTER_API_KEY", True, "https://openrouter.ai/settings/keys",
           "openrouter/free picks a free model automatically. Free providers may log prompts."),
    Preset("gateway", "Local LLM gateway (FreeLLMAPI, OmniRoute...)", "openai", "http://127.0.0.1:3001/v1", "auto",
           "LOCAL_GATEWAY_API_KEY", True, "your gateway's dashboard (FreeLLMAPI: 127.0.0.1:31415)",
           "Optional router you run yourself. It forwards prompts to free tiers of many providers, some of which "
           "train on or log prompts, so AURA never sends it sensitive requests. Off until you set its key.",
           local_gateway=True),
    Preset("openai", "OpenAI", "openai", "https://api.openai.com/v1", "gpt-4o-mini", "OPENAI_API_KEY", False,
           "https://platform.openai.com/api-keys", "Paid per use."),
]}
CLOUD_ORDER = ["claude", "gemini", "groq", "openrouter", "gateway", "openai"]
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def is_loopback_url(url: str) -> bool:
    """True for an http(s) URL whose host is this machine. Used for the local gateway address."""
    from urllib.parse import urlsplit
    try:
        u = urlsplit(url.strip())
    except ValueError:
        return False
    return u.scheme in ("http", "https") and (u.hostname or "") in LOOPBACK_HOSTS and not u.username and not u.password


class _Cooldown:
    def __init__(self) -> None:
        self.until = 0.0

    def cooling(self) -> bool:
        return time.monotonic() < self.until

    def hit(self, seconds: float) -> None:
        self.until = time.monotonic() + max(5.0, min(seconds, 900.0))


def _retry_after(r: httpx.Response) -> float:
    try:
        return float(r.headers.get("retry-after", "60"))
    except ValueError:
        return 60.0


class CloudProvider:
    """One cloud preset. Reads its key from the secret store on every call, so a key saved in
    Settings works at once and a removed key stops it at once."""

    def __init__(self, preset: Preset, secrets=None, model: str | None = None, timeout: float = 120.0,
                 api_key: str = "") -> None:
        self.preset, self.secrets, self.timeout = preset, secrets, timeout
        self.name = preset.id
        self.model = model or preset.model
        self.base_url = preset.base_url
        self._fixed_key = api_key  # tests / legacy env configuration
        self.cooldown = _Cooldown()
        self.transport: httpx.BaseTransport | None = None  # tests

    @property
    def api_key(self) -> str:
        if self.secrets is not None:
            v = self.secrets.get(self.preset.secret, env_fallback=False)
            if v:
                return v
        return self._fixed_key

    @api_key.setter
    def api_key(self, value: str) -> None:  # legacy callers
        self._fixed_key = value or ""

    def available(self) -> bool:
        return bool(self.api_key) and not self.cooldown.cooling()

    def _post(self, url: str, headers: dict, body: dict) -> httpx.Response:
        try:
            # a local gateway is on this PC: never route it through a system proxy
            with httpx.Client(timeout=self.timeout, transport=self.transport,
                              trust_env=not self.preset.local_gateway) as c:
                r = c.post(url, headers=headers, json=body)
        except httpx.HTTPError as exc:
            if self.preset.local_gateway:  # gateway not running: skip it for a while instead of waiting each turn
                self.cooldown.hit(60)
            raise ProviderError(f"{self.preset.label} unreachable: {type(exc).__name__}") from exc
        if r.status_code == 429 or r.status_code >= 500:
            self.cooldown.hit(_retry_after(r) if r.status_code == 429 else 60)
            raise ProviderError(f"{self.preset.label} {'rate limit' if r.status_code == 429 else 'error'} "
                                f"({r.status_code}); using the next model for a while")
        if r.status_code in (401, 403):
            raise ProviderError(f"{self.preset.label} rejected the key ({r.status_code})")
        if r.status_code >= 400:
            raise ProviderError(f"{self.preset.label} said {r.status_code}: {r.text[:200]}")
        return r

    def chat(self, system: str, messages: ChatMessages, max_tokens: int = 2000) -> ModelResponse:
        if self.preset.local_gateway and not is_loopback_url(self.base_url):
            raise ProviderError("the local gateway address must be on this PC (127.0.0.1 or localhost)")
        if not self.api_key:
            raise ProviderError(f"no {self.preset.label} key")
        if self.preset.kind == "anthropic":
            r = self._post(self.preset.base_url, {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                                                  "content-type": "application/json"},
                           {"model": self.model, "max_tokens": max_tokens, "system": system, "messages": messages})
            data = r.json()
            text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
        else:
            headers = {"Authorization": f"Bearer {self.api_key}"}
            if self.name == "openrouter":
                headers |= {"X-Title": "AURA personal assistant"}
            r = self._post(self.base_url.rstrip("/") + "/chat/completions", headers,
                           {"model": self.model, "max_tokens": max_tokens, "temperature": 0.5,
                            "messages": [{"role": "system", "content": system}, *messages]})
            data = r.json()
            choice = (data.get("choices") or [{}])[0]
            text = (choice.get("message", {}) or {}).get("content") or ""
            text = text.strip()
        if not text:
            raise ProviderError(f"{self.preset.label} returned an empty answer")
        return ModelResponse(text=text, provider=self.name, model=data.get("model") or self.model,
                             meta={"usage": data.get("usage"), "free_tier": self.preset.free,
                                   **({"via_gateway": True} if self.preset.local_gateway else {})})


def AnthropicProvider(api_key: str, model: str, timeout: float = 120.0) -> CloudProvider:  # noqa: N802 (legacy)
    return CloudProvider(PRESETS["claude"], model=model, timeout=timeout, api_key=api_key)


def OpenAIProvider(api_key: str, model: str, timeout: float = 120.0) -> CloudProvider:  # noqa: N802 (legacy)
    return CloudProvider(PRESETS["openai"], model=model, timeout=timeout, api_key=api_key)


class OfflineProvider:
    """Deterministic fallback so AURA works before any model is installed. It never pretends to
    answer: it says plainly that no model is connected."""

    name = "offline"
    model = "rules"

    def available(self) -> bool:
        return True

    def chat(self, system: str, messages: ChatMessages) -> ModelResponse:
        last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        text = (
            "I'm running in offline mode because no language model is connected, so I can't give a real answer yet.\n\n"
            f"I saved your message: \"{last[:300]}\"\n\n"
            "To fix this: start Ollama (with qwen3:8b installed), or add a free Gemini or Groq key in Settings, "
            "then ask again. Tasks, memory and approvals still work offline."
        )
        return ModelResponse(text=text, provider=self.name, model=self.model)
