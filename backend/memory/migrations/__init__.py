"""Versioned SQLite migrations.

Files are named NNNN_description.sql and applied in order inside a transaction. Applied versions
and their SHA-256 checksums are recorded in `schema_migrations`; editing an applied migration is
detected and refused (add a new migration instead). Downgrades are not supported: the database is
backed up to `aura.db.bak-<version>` before any pending migration runs.
"""
from __future__ import annotations

import hashlib
import logging
import re
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("aura.migrations")
MIGRATIONS_DIR = Path(__file__).parent
_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    found = []
    for path in sorted(directory.glob("*.sql")):
        m = _NAME.match(path.name)
        if not m:
            raise MigrationError(f"bad migration filename: {path.name}")
        found.append(Migration(int(m.group(1)), m.group(2), path.read_text(encoding="utf-8")))
    versions = [m.version for m in found]
    if versions != list(range(1, len(found) + 1)):
        raise MigrationError(f"migration versions must be contiguous from 0001, got {versions}")
    return found


def _split(sql: str) -> list[str]:
    body = "\n".join(line for line in sql.splitlines() if not line.strip().startswith("--"))
    return [stmt.strip() for stmt in body.split(";") if stmt.strip()]


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def current_version(conn: sqlite3.Connection) -> int:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, "
                 "checksum TEXT NOT NULL, applied_at TEXT NOT NULL)")
    row = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
    return row[0] or 0


def migrate(db_path: str, directory: Path = MIGRATIONS_DIR, key: str | None = None) -> list[int]:
    """Apply pending migrations. Returns the versions applied."""
    from backend.memory import driver
    migrations = discover(directory)
    conn = driver.connect(db_path, key, timeout=10, isolation_level=None)
    try:
        current = current_version(conn)
        applied = {r[0]: r[1] for r in conn.execute("SELECT version, checksum FROM schema_migrations")}
        for m in migrations:
            if m.version in applied and applied[m.version] != m.checksum:
                raise MigrationError(f"migration {m.version:04d}_{m.name} was edited after being applied")
        pending = [m for m in migrations if m.version > current]
        if pending and current > 0 and db_path != ":memory:" and Path(db_path).exists():
            shutil.copy2(db_path, f"{db_path}.bak-{current:04d}")
        for m in pending:
            conn.execute("BEGIN")
            try:
                for stmt in _split(m.sql):
                    # Make ADD COLUMN idempotent for databases created before migrations existed.
                    add = re.match(r"ALTER TABLE (\w+) ADD COLUMN (\w+)", stmt, re.I)
                    if add and add.group(2) in _columns(conn, add.group(1)):
                        continue
                    conn.execute(stmt)
                conn.execute("INSERT INTO schema_migrations VALUES (?, ?, ?, ?)",
                             (m.version, m.name, m.checksum, datetime.now(timezone.utc).isoformat(timespec="seconds")))
                conn.execute("COMMIT")
                log.info("applied migration %04d_%s", m.version, m.name)
            except Exception as exc:
                conn.execute("ROLLBACK")
                raise MigrationError(f"migration {m.version:04d}_{m.name} failed: {exc}") from exc
        return [m.version for m in pending]
    finally:
        conn.close()
