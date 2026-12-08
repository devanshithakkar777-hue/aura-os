"""Acceptance test 6: two profiles with different preferences, memories and agent configurations,
and no leakage between them: separate databases and folders, separate keychain entries, and one
profile's facts never reach the other's prompts."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.deps import build_container
from backend.api.main import create_app
from backend.config.secrets import SecretStore
from backend.config.settings import Settings
from backend.models.base import ModelResponse


class Keychain:
    """Stands in for Windows Credential Manager: ONE store shared by both profiles."""

    def __init__(self) -> None:
        self.data: dict[tuple[str, str], str] = {}

    def get_password(self, service, key):
        return self.data.get((service, key))

    def set_password(self, service, key, value):
        self.data[(service, key)] = value

    def delete_password(self, service, key):
        self.data.pop((service, key), None)

    def get_keyring(self):
        return self


class Recorder:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def chat(self, system, messages):
        self.prompts.append(system + "\n" + "\n".join(m["content"] for m in messages))
        return ModelResponse(text="Noted.", provider="fake", model="m")

    def status(self):
        return {"active": "fake"}


def profile(tmp_path, pid, keychain):
    s = Settings()
    s.data_dir, s.profile_id = tmp_path / "data", pid  # same AURA install, different profile
    s.ollama_host, s.background_jobs = "http://127.0.0.1:9", False
    s.ensure_dirs()
    secrets = SecretStore(pid, use_keyring=False)
    secrets._kr = keychain
    router = Recorder()
    ct = build_container(s, router=router, secrets=secrets, threaded_missions=False)
    return ct, router, TestClient(create_app(ct))


def test_two_profiles_do_not_leak(tmp_path):
    kc = Keychain()
    a, ra, ca = profile(tmp_path, "devanshi", kc)
    b, rb, cb = profile(tmp_path, "guest", kc)
    api = "/api/v1"
    with ca, cb:
        ca.put(f"{api}/profile", json={"display_name": "Devanshi", "preferences": ["Formal tone", "Hindi replies"],
                                       "goals": ["Finish MIT-WPU thesis"], "onboarding_complete": True})
        cb.put(f"{api}/profile", json={"display_name": "Guest", "preferences": ["Casual tone"],
                                       "goals": ["Learn guitar"], "onboarding_complete": True})
        ca.post(f"{api}/memories", json={"namespace": "personal", "content": "Bank PIN hint: favourite mango"})
        cb.post(f"{api}/memories", json={"namespace": "personal", "content": "Guest likes jazz"})
        agent = ca.post(f"{api}/studio/agents", json={"name": "Thesis Coach", "description": "Helps with my thesis",
                                                      "keywords": ["thesis", "chapter"], "allowed_tools": []})
        assert agent.status_code in (200, 201), agent.text
        a.secrets.set("GITHUB_TOKEN", "devanshi-token")
        ca.post(f"{api}/tasks", json={"title": "Thesis chapter 3"})

        # preferences, memories, agents, tasks: each profile sees only its own
        assert cb.get(f"{api}/profile").json()["preferences"] == ["Casual tone"]
        assert not any("mango" in m["content"] for m in cb.get(f"{api}/memories").json())
        assert not any("jazz" in m["content"] for m in ca.get(f"{api}/memories").json())
        assert any(x["id"] == "custom_thesis_coach" for x in ca.get(f"{api}/agents").json())
        assert not any(x["id"] == "custom_thesis_coach" for x in cb.get(f"{api}/agents").json())
        assert not cb.get(f"{api}/tasks").json()
        assert not cb.get(f"{api}/search", params={"q": "mango"}).json()

        # keychain entries are per profile even in one shared Credential Manager
        assert b.secrets.get("GITHUB_TOKEN", env_fallback=False) == ""
        assert ("AURA", "devanshi:GITHUB_TOKEN") in kc.data and ("AURA", "guest:GITHUB_TOKEN") not in kc.data

        # prompts: chatting as guest never carries Devanshi's facts
        ca.post(f"{api}/chat", json={"message": "help with my thesis chapter"})
        cb.post(f"{api}/chat", json={"message": "what do you know about me? anything about mango or a thesis?"})
        guest = "\n".join(rb.prompts)
        for secret in ("favourite mango", "PIN hint", "Devanshi", "Formal tone", "Thesis Coach", "MIT-WPU"):
            assert secret not in guest, secret
        assert "Casual tone" in guest or "Guest" in guest  # its own profile is used
        assert "Formal tone" in "\n".join(ra.prompts) or "Devanshi" in "\n".join(ra.prompts)

        # separate files on disk
        assert a.settings.db_path != b.settings.db_path and a.settings.db_path.is_file() and b.settings.db_path.is_file()
        assert a.settings.documents_dir != b.settings.documents_dir
        assert b"favourite mango" not in b.settings.db_path.read_bytes()
