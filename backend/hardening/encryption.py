"""Turn database encryption on or off (Settings > Security).

Turning it on: AURA generates a random 256-bit key, stores it in Windows Credential Manager,
writes an encrypted copy of the database, checks that the copy opens and has the same rows,
then replaces the plain file. A plain safety copy is never left behind.
Requires: the sqlcipher3-wheels package and a working Credential Manager."""
from __future__ import annotations

import json
from pathlib import Path

from backend.memory import driver
from backend.memory.store import now_iso

SECRET = "DB_KEY"


class EncryptionError(ValueError):
    pass


def _counts(path: str, key: str | None) -> dict[str, int]:
    conn = driver.connect(path, key)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
    finally:
        conn.close()


class EncryptionService:
    def __init__(self, db, secrets, missions) -> None:
        self.db, self.secrets, self.missions = db, secrets, missions
        self.require_keychain = True  # tests turn this off (they use an in-memory secret store)

    def status(self) -> dict:
        enabled = driver.is_encrypted(self.db.path)
        return {"enabled": enabled, "available": driver.sqlcipher_available(),
                "keychain": getattr(self.secrets, "backend", "") not in ("", "environment"),
                "key_present": bool(self.secrets.get(SECRET, env_fallback=False)) if enabled else None,
                "note": "AES-256 (SQLCipher). The key is only in Windows Credential Manager. Make a password "
                        "backup before moving to a new PC: without the key the database cannot be opened."}

    def _ready(self) -> None:
        if not driver.sqlcipher_available():
            raise EncryptionError("install the encryption driver first: py -m pip install sqlcipher3-wheels")
        if self.missions.list("active"):
            raise EncryptionError("finish or cancel running missions first")

    def _swap(self, new_key: str | None) -> None:
        path = self.db.path
        tmp = path + ".swap"
        driver.export(path, self.db.key, tmp, new_key)
        before, after = _counts(path, self.db.key), _counts(tmp, new_key)
        if before != after:
            driver.remove_db_files(tmp)
            raise EncryptionError("the converted copy did not match; nothing was changed")
        driver.remove_db_files(path)
        Path(tmp).replace(path)
        self.db.key = new_key

    def enable(self) -> dict:
        self._ready()
        if driver.is_encrypted(self.db.path):
            raise EncryptionError("database encryption is already on")
        if self.require_keychain and not self.status()["keychain"]:
            raise EncryptionError("Windows Credential Manager is not available, so the key could not be kept safely")
        key = driver.new_key()
        self.secrets.set(SECRET, key)
        if self.secrets.get(SECRET, env_fallback=False) != key:
            raise EncryptionError("could not store the key in Credential Manager")
        self._swap(key)
        driver.marker(self.db.path).write_text(json.dumps({"enabled": True, "since": now_iso()}), encoding="utf-8")
        self.db.log_activity("security.encryption", "Database encryption turned on", agent_id="security")
        return self.status()

    def disable(self) -> dict:
        self._ready()
        if not driver.is_encrypted(self.db.path):
            raise EncryptionError("database encryption is already off")
        self._swap(None)
        driver.marker(self.db.path).unlink(missing_ok=True)
        self.secrets.set(SECRET, "")
        self.db.log_activity("security.encryption", "Database encryption turned off", agent_id="security")
        return self.status()


def startup_key(db_path: str, secrets) -> str | None:
    """Key for opening the database at startup, or None when encryption is off."""
    if not driver.is_encrypted(db_path):
        return None
    key = secrets.get(SECRET, env_fallback=False)
    if not key:
        raise EncryptionError("The database is encrypted but its key is missing from Windows Credential Manager. "
                              "Restore a password backup to recover your data.")
    return driver.check_key(key)
