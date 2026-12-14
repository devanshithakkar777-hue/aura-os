"""Runtime configuration for AURA, read from environment variables and an optional .env file.

Everything has a safe local default, so AURA starts with no configuration at all.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FROZEN = getattr(sys, "frozen", False)  # running as the bundled aura-backend.exe


def default_data_dir() -> Path:
    """Source checkout: <repo>/data. Installed app: %LOCALAPPDATA%\\AURA (survives updates/uninstall)."""
    if FROZEN:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "AURA"
    return REPO_ROOT / "data"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines). Existing environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Settings:
    data_dir: Path = field(default_factory=default_data_dir)
    profile_id: str = "default"  # every user's data lives under data/profiles/<profile_id>/
    edition: str = "personal"  # commercial seam: see backend/licensing
    api_token: str = ""  # set by the desktop shell per launch; empty = open (dev, 127.0.0.1 only)
    host: str = "127.0.0.1"
    port: int = 8765
    # Model routing
    provider: str = "auto"  # auto | ollama | anthropic | openai | offline
    ollama_host: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:8b"  # her choice (2026-12-08); falls back to any installed chat model
    allow_private_network: bool = False  # browser.fetch to localhost/LAN (tests/dev only)
    embed_model: str = "nomic-embed-text"  # optional; keyword retrieval when not installed
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    request_timeout: float = 120.0
    approval_ttl_hours: int = 72
    background_jobs: bool = True  # Dream Engine daily review while AURA runs
    # Voice (all optional; AURA runs without any voice packages installed)
    voice_enabled: bool = True
    whisper_model: str = "auto"  # auto (large-v3-turbo on GPU, small on CPU) | tiny | base | small | medium | large-v3-turbo
    whisper_device: str = "auto"  # auto | cuda | cpu
    voice_languages: tuple[str, ...] = ("en", "hi", "de")  # Gujarati voice left out for now (her call, 2026-12-08)
    piper_voices: dict = field(default_factory=lambda: {
        "en": "en_US-lessac-medium",
        "hi": "hi_IN-pratham-medium",
        "de": "de_DE-thorsten-medium",
    })
    wake_threshold: float = 0.5
    allowed_origins: tuple[str, ...] = (
        "http://localhost:1420",
        "http://127.0.0.1:1420",
        "tauri://localhost",
        "http://tauri.localhost",
        "https://tauri.localhost",
    )

    @property
    def profile_dir(self) -> Path:
        return self.data_dir / "profiles" / self.profile_id

    @property
    def db_path(self) -> Path:
        return self.profile_dir / "database" / "aura.db"

    @property
    def missions_dir(self) -> Path:
        return self.profile_dir / "missions"

    @property
    def documents_dir(self) -> Path:
        return self.profile_dir / "documents"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def piper_dir(self) -> Path:
        return self.models_dir / "piper"

    @property
    def wake_model_path(self) -> Path:
        return self.models_dir / "wake" / "hey_aura.onnx"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @classmethod
    def from_env(cls) -> "Settings":
        data_dir = Path(os.environ["AURA_DATA_DIR"]).expanduser() if os.environ.get("AURA_DATA_DIR") else default_data_dir()
        _load_dotenv(data_dir / "config" / ".env")
        if not FROZEN:
            _load_dotenv(REPO_ROOT / ".env")
        s = cls()
        s.data_dir = data_dir.resolve()
        s.profile_id = re.sub(r"[^a-zA-Z0-9_-]", "", _env("AURA_PROFILE", s.profile_id)) or "default"
        s.edition = _env("AURA_EDITION", s.edition).lower()
        s.api_token = _env("AURA_API_TOKEN")
        s.host = _env("AURA_HOST", s.host)
        s.port = int(_env("AURA_PORT", str(s.port)))
        ui_port = _env("AURA_UI_PORT")  # dev/test UI served on another local port (scripts/e2e_ui.py)
        if ui_port.isdigit():
            s.allowed_origins = (*s.allowed_origins, f"http://127.0.0.1:{ui_port}", f"http://localhost:{ui_port}")
        s.provider = _env("AURA_PROVIDER", s.provider).lower() or "auto"
        s.ollama_host = _env("OLLAMA_HOST", s.ollama_host).rstrip("/")
        if not s.ollama_host.startswith("http"):
            s.ollama_host = "http://" + s.ollama_host
        s.ollama_model = _env("AURA_OLLAMA_MODEL", s.ollama_model)
        s.embed_model = _env("AURA_EMBED_MODEL", s.embed_model)
        s.anthropic_api_key = _env("ANTHROPIC_API_KEY")
        s.anthropic_model = _env("AURA_ANTHROPIC_MODEL", s.anthropic_model)
        s.openai_api_key = _env("OPENAI_API_KEY")
        s.openai_model = _env("AURA_OPENAI_MODEL", s.openai_model)
        s.approval_ttl_hours = int(_env("AURA_APPROVAL_TTL_HOURS", str(s.approval_ttl_hours)))
        s.voice_enabled = _env("AURA_VOICE_ENABLED", "true").lower() not in ("0", "false", "no", "off")
        s.whisper_model = _env("AURA_WHISPER_MODEL", s.whisper_model)
        s.whisper_device = _env("AURA_WHISPER_DEVICE", s.whisper_device).lower()
        if _env("AURA_VOICE_LANGUAGES"):
            s.voice_languages = tuple(x.strip() for x in _env("AURA_VOICE_LANGUAGES").split(",") if x.strip())
        for lang in ("en", "hi", "de"):
            v = _env(f"AURA_PIPER_VOICE_{lang.upper()}")
            if v:
                s.piper_voices[lang] = v
        s.wake_threshold = float(_env("AURA_WAKE_THRESHOLD", str(s.wake_threshold)))
        return s

    def ensure_dirs(self) -> None:
        p = self.profile_dir
        for d in (self.db_path.parent, self.documents_dir, self.logs_dir, p / "vector_store", p / "memory",
                  p / "missions", p / "workspaces", self.piper_dir, self.wake_model_path.parent,
                  self.data_dir / "config"):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings.from_env()
    s.ensure_dirs()
    return s
