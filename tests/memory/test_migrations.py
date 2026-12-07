import sqlite3

import pytest

from backend.memory import migrations
from backend.memory.migrations import MigrationError, current_version, discover, migrate
from backend.memory.store import Database

V01_SCHEMA = """
CREATE TABLE activity (id TEXT PRIMARY KEY, kind TEXT NOT NULL, agent_id TEXT, summary TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL);
CREATE TABLE conversations (id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
INSERT INTO activity VALUES ('act_1', 'system.start', NULL, 'old row', '{}', '2026-12-01T00:00:00+00:00');
"""


def test_fresh_database_reaches_latest(tmp_path):
    db = Database(tmp_path / "a.db")
    assert db.schema_version() == len(discover())
    assert db.applied_migrations == list(range(1, len(discover()) + 1))
    assert Database(tmp_path / "a.db").applied_migrations == []  # idempotent


def test_upgrade_from_v01_database_keeps_data_and_backs_up(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(V01_SCHEMA)
    conn.close()
    db = Database(path)  # v0.1 had no schema_migrations table
    assert db.schema_version() == len(discover())
    rows = db.list_activity()
    assert any(r["summary"] == "old row" and r["request_id"] is None for r in rows)


def test_backup_written_before_pending_migration(tmp_path, monkeypatch):
    path = str(tmp_path / "b.db")
    first = tmp_path / "m"
    first.mkdir()
    (first / "0001_one.sql").write_text("CREATE TABLE t (id INTEGER);")
    migrate(path, first)
    (first / "0002_two.sql").write_text("ALTER TABLE t ADD COLUMN name TEXT;")
    assert migrate(path, first) == [2]
    assert (tmp_path / "b.db.bak-0001").exists()


def test_edited_migration_is_refused(tmp_path):
    d = tmp_path / "m"
    d.mkdir()
    (d / "0001_one.sql").write_text("CREATE TABLE t (id INTEGER);")
    migrate(str(tmp_path / "c.db"), d)
    (d / "0001_one.sql").write_text("CREATE TABLE t (id INTEGER, x TEXT);")
    with pytest.raises(MigrationError, match="edited"):
        migrate(str(tmp_path / "c.db"), d)


def test_failed_migration_rolls_back(tmp_path):
    d = tmp_path / "m"
    d.mkdir()
    (d / "0001_bad.sql").write_text("CREATE TABLE ok (id INTEGER); CREATE TABLE broken (;")
    with pytest.raises(MigrationError):
        migrate(str(tmp_path / "d.db"), d)
    conn = sqlite3.connect(tmp_path / "d.db")
    assert current_version(conn) == 0
    assert conn.execute("SELECT name FROM sqlite_master WHERE name='ok'").fetchone() is None


def test_gap_in_versions_rejected(tmp_path):
    d = tmp_path / "m"
    d.mkdir()
    (d / "0001_a.sql").write_text("SELECT 1;")
    (d / "0003_c.sql").write_text("SELECT 1;")
    with pytest.raises(MigrationError, match="contiguous"):
        discover(d)


def test_shipped_migrations_are_well_formed():
    assert migrations.discover()[0].name == "initial"
