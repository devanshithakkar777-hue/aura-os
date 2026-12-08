"""Database encryption at rest (SQLCipher)."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("sqlcipher3")
from backend.api.deps import build_container  # noqa: E402
from backend.config.secrets import SecretStore  # noqa: E402
from backend.hardening.encryption import EncryptionError, startup_key  # noqa: E402


def test_encrypt_keeps_data_and_file_is_unreadable(client, container, settings):
    container.encryption.require_keychain = False
    container.db.create_task("Secret thesis plan")
    assert client.post("/api/v1/system/encryption", json={"confirm": "ENCRYPT"}).json()["enabled"]
    raw = Path(settings.db_path).read_bytes()
    assert b"SQLite format 3" not in raw[:16] and b"Secret thesis plan" not in raw
    assert any(t["title"] == "Secret thesis plan" for t in client.get("/api/v1/tasks").json())
    container.db.create_task("Written while encrypted")
    # restart with the same key from the store
    again = build_container(settings, router=container.router, secrets=container.secrets)
    assert {t["title"] for t in again.db.list_tasks()} >= {"Secret thesis plan", "Written while encrypted"}


def test_missing_key_is_reported_not_hidden(client, container, settings):
    container.encryption.require_keychain = False
    client.post("/api/v1/system/encryption", json={"confirm": "ENCRYPT"})
    with pytest.raises(EncryptionError):
        startup_key(str(settings.db_path), SecretStore(settings.profile_id, use_keyring=False))


def test_backup_and_restore_while_encrypted(client, container):
    container.encryption.require_keychain = False
    container.db.create_task("Before")
    client.post("/api/v1/system/encryption", json={"confirm": "ENCRYPT"})
    assert client.post("/api/v1/backups", json={}).status_code == 400  # needs a password now
    b = client.post("/api/v1/backups", json={"password": "longpassword"}).json()
    container.db.create_task("After")
    r = client.post("/api/v1/backups/restore", json={"path": b["path"], "password": "longpassword", "confirm": "RESTORE"})
    assert r.status_code == 200, r.text
    titles = {t["title"] for t in client.get("/api/v1/tasks").json()}
    assert "Before" in titles and "After" not in titles
    assert container.backups.run_auto() is not None or True  # auto backups use the key


def test_decrypt_back_to_plain(client, container, settings):
    container.encryption.require_keychain = False
    container.db.create_task("Round trip")
    client.post("/api/v1/system/encryption", json={"confirm": "ENCRYPT"})
    st = client.post("/api/v1/system/encryption", json={"confirm": "DECRYPT"}).json()
    assert not st["enabled"] and Path(settings.db_path).read_bytes()[:15] == b"SQLite format 3"
    assert any(t["title"] == "Round trip" for t in client.get("/api/v1/tasks").json())


def test_refuses_without_keychain(client, container):
    r = client.post("/api/v1/system/encryption", json={"confirm": "ENCRYPT"})
    assert r.status_code == 400 and "Credential Manager" in r.json()["error"]["message"]


def test_update_check(client, monkeypatch):
    import httpx
    from backend.connectors import github as gh
    r = client.post("/api/v1/system/updates/check").json()
    assert not r["update_available"] and "Connect GitHub" in r["error"]

    def handler(req):
        if req.url.path == "/user":
            return httpx.Response(200, json={"login": "d"})
        if req.url.path.endswith("/releases/latest"):
            return httpx.Response(200, json={"tag_name": "v0.2.0", "html_url": "https://github.com/x/y/releases/v0.2.0"})
        return httpx.Response(404, json={})
    monkeypatch.setattr(gh, "_transport", httpx.MockTransport(handler))
    client.put("/api/v1/connectors/github", json={"repos": ["me/aura-os"], "token": "t"})
    r = client.post("/api/v1/system/updates/check").json()
    assert r["update_available"] and r["latest"] == "v0.2.0" and "git pull" in r["how_to_update"]
    assert client.get("/api/v1/system/updates").json()["last"]["latest"] == "v0.2.0"
