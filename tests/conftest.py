from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import build_container
from backend.config.secrets import SecretStore
from backend.api.main import create_app
from backend.config.settings import Settings
from backend.models.base import ModelResponse


class FakeRouter:
    """Stands in for the model router; records prompts so tests can inspect them."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list]] = []

    def chat(self, system, messages):
        self.calls.append((system, messages))
        return ModelResponse(text=f"ok: {messages[-1]['content'][:40]}", provider="fake", model="fake-1")

    def status(self):
        return {"mode": "test", "active": "fake"}


@pytest.fixture
def settings(tmp_path) -> Settings:
    s = Settings()
    s.data_dir = tmp_path / "data"
    s.ollama_host = "http://127.0.0.1:9"  # nothing listens here
    s.background_jobs = False  # no Dream Engine thread in tests; tests call dream.run() directly
    s.ensure_dirs()
    return s


@pytest.fixture
def fake_router() -> FakeRouter:
    return FakeRouter()


@pytest.fixture
def container(settings, fake_router):
    return build_container(settings, router=fake_router,  # type: ignore[arg-type]
                           secrets=SecretStore(settings.profile_id, use_keyring=False))


@pytest.fixture
def client(container):
    with TestClient(create_app(container)) as c:
        yield c
