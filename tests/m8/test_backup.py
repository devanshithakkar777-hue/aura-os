"""Milestone 8: backup and restore."""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from backend.hardening.backup import BackupError, decrypt, encrypt


def test_backup_restore_round_trip_encrypted(client, container):
    container.db.create_task("Keep me")
    (container.settings.documents_dir / "notes.md").write_text("hello", encoding="utf-8")
    b = client.post("/api/v1/backups", json={"password": "correct horse"}).json()
    assert b["encrypted"] and b["path"].endswith(".aurabak")
    blob = Path(b["path"]).read_bytes()
    assert b"Keep me" not in blob and b"hello" not in blob  # really encrypted

    container.db.create_task("Added after backup")
    (container.settings.documents_dir / "notes.md").write_text("changed", encoding="utf-8")
    assert client.post("/api/v1/backups/verify", json={"path": b["path"], "password": "wrong pass"}).status_code == 400
    assert client.post("/api/v1/backups/restore", json={"path": b["path"], "password": "correct horse"}).status_code == 422
    r = client.post("/api/v1/backups/restore", json={"path": b["path"], "password": "correct horse",
                                                       "confirm": "RESTORE"})
    assert r.status_code == 200, r.text
    titles = [t["title"] for t in client.get("/api/v1/tasks").json()]
    assert "Keep me" in titles and "Added after backup" not in titles
    assert (container.settings.documents_dir / "notes.md").read_text(encoding="utf-8") == "hello"
    assert Path(r.json()["safety_backup"]).is_file()  # the state before restore is kept


def test_plain_backup_has_manifest_and_no_secrets(client, container):
    container.secrets.set("ANTHROPIC_API_KEY", "sk-secret-123")
    b = client.post("/api/v1/backups", json={}).json()
    z = zipfile.ZipFile(b["path"])
    m = json.loads(z.read("manifest.json"))
    assert "database/aura.db" in m["files"] and m["schema_version"] >= 6
    assert all(b"sk-secret-123" not in z.read(n) for n in z.namelist())
    assert client.get("/api/v1/backups").json()["backups"][0]["path"] == b["path"]


def test_tampered_or_unsafe_backups_rejected(client, container, tmp_path):
    b = client.post("/api/v1/backups", json={}).json()
    src = zipfile.ZipFile(b["path"])
    bad = tmp_path / "AURA-backup-bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        for n in src.namelist():
            data = src.read(n)
            z.writestr(n, data + b"x" if n == "database/aura.db" else data)
    r = client.post("/api/v1/backups/verify", json={"path": str(bad)})
    assert r.status_code == 400 and "damaged" in r.json()["error"]["message"]
    evil = tmp_path / "AURA-backup-evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("database/aura.db", b"x")
        z.writestr("../../evil.txt", b"x")
        z.writestr("manifest.json", json.dumps({"files": {"database/aura.db": "0", "../../evil.txt": "0"}}))
    r = client.post("/api/v1/backups/verify", json={"path": str(evil)})
    assert r.status_code == 400 and "unsafe" in r.json()["error"]["message"]


def test_restore_refused_while_mission_active(client, container):
    from backend.missions.models import MissionIn
    b = client.post("/api/v1/backups", json={}).json()
    container.missions.threaded = False
    m = container.missions.create(MissionIn(objective="Plan my semester exams"))
    assert m["status"] == "awaiting_approval"
    r = client.post("/api/v1/backups/restore", json={"path": b["path"], "confirm": "RESTORE"})
    assert r.status_code == 400 and "mission" in r.json()["error"]["message"]


def test_auto_backup_rotation(container):
    svc = container.backups
    svc._save({**svc.config(), "keep": 2})
    for _ in range(3):
        svc._save({**svc.config(), "last_auto": None})
        assert svc.run_auto()
    assert len([b for b in svc.list() if "-auto-" in b["name"]]) <= 2
    assert svc.run_auto() is None  # not due again today


def test_encrypt_round_trip_and_short_password(container):
    assert decrypt(encrypt(b"data", "pw123456"), "pw123456") == b"data"
    with pytest.raises(BackupError):
        decrypt(encrypt(b"data", "pw123456"), "other-pass")
    with pytest.raises(BackupError):
        container.backups.create(password="short")


def test_config_folder_must_be_allowed(client, tmp_path):
    r = client.put("/api/v1/backups/config", json={"auto": True, "keep": 5, "folder": str(tmp_path)})
    assert r.status_code == 400
    client.put("/api/v1/system/folders", json={"folders": [str(tmp_path)]})
    assert client.put("/api/v1/backups/config", json={"auto": False, "keep": 5, "folder": str(tmp_path)}).status_code == 200
