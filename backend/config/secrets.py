"""Secret storage. API keys live in Windows Credential Manager (via `keyring`), scoped per profile,
never in plain config files. Environment variables remain a fallback for development."""
from __future__ import annotations

import logging
import os

log = logging.getLogger("aura.secrets")
SERVICE = "AURA"
ALLOWED = {"ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY",
           "LOCAL_GATEWAY_API_KEY",
           "GITHUB_TOKEN", "EMAIL_APP_PASSWORD", "DB_KEY",
           "SAMARTHYA_JOURNAL_KEY"}


class SecretStore:
    def __init__(self, profile_id: str, use_keyring: bool = True) -> None:
        self.profile_id = profile_id
        self._kr = None
        if use_keyring:
            try:
                import keyring
                from keyring.backends.fail import Keyring as FailKeyring

                if not isinstance(keyring.get_keyring(), FailKeyring):
                    self._kr = keyring
            except Exception as exc:  # noqa: BLE001
                log.warning("keyring unavailable: %s", exc)
        self._memory: dict[str, str] = {}

    @property
    def backend(self) -> str:
        return type(self._kr.get_keyring()).__name__ if self._kr else "environment"

    def _key(self, name: str) -> str:
        return f"{self.profile_id}:{name}"

    def get(self, name: str, env_fallback: bool = True) -> str:
        if name in self._memory:
            return self._memory[name]
        if self._kr:
            try:
                v = self._kr.get_password(SERVICE, self._key(name))
                if v:
                    return v
            except Exception as exc:  # noqa: BLE001
                log.warning("keyring read failed: %s", exc)
        return os.environ.get(name, "").strip() if env_fallback else ""

    def set(self, name: str, value: str) -> None:
        if name not in ALLOWED:
            raise ValueError(f"unknown secret {name}")
        if self._kr:
            if value:
                self._kr.set_password(SERVICE, self._key(name), value)
            else:
                try:
                    self._kr.delete_password(SERVICE, self._key(name))
                except Exception:  # noqa: BLE001
                    pass
            self._memory.pop(name, None)
        else:
            self._memory[name] = value  # no OS keychain: keep in memory only, never on disk

    def status(self) -> dict:
        return {"backend": self.backend, "configured": {n: bool(self.get(n)) for n in sorted(ALLOWED)}}
