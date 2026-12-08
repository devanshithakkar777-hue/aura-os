"""Backup and restore of everything AURA keeps for your profile: the database (conversations,
memories, tasks, missions, approvals, World Model, skills...), mission folders and AURA's
documents folder.

- Snapshots use SQLite's online backup API, so a backup is consistent even while AURA runs.
- A backup can be encrypted with a password (AES-256-GCM, key from scrypt). Without the
  password it cannot be opened; AURA does not keep the password.
- Secrets (API keys, tokens, app passwords) are NOT in backups: they stay in Windows
  Credential Manager. After a restore on a new PC you connect accounts again.
- Restore checks every file against the manifest first, saves a safety backup of the current
  state, and refuses while a mission is running."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend import __version__
from backend.memory import driver
from backend.memory.migrations import current_version, migrate
from backend.memory.store import now_iso

MAGIC = b"AURABAK1"
SETTINGS_KEY = "backup_settings"
FOLDERS = ("missions", "documents")
MAX_FILE = 200 * 1024 * 1024


class BackupError(ValueError):
    pass


def _key(password: str, salt: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(password.encode("utf-8"))


def encrypt(data: bytes, password: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, nonce = os.urandom(16), os.urandom(12)
    return MAGIC + salt + nonce + AESGCM(_key(password, salt)).encrypt(nonce, data, MAGIC)


def decrypt(blob: bytes, password: str) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not blob.startswith(MAGIC):
        raise BackupError("not an encrypted AURA backup")
    salt, nonce, ct = blob[8:24], blob[24:36], blob[36:]
    try:
        return AESGCM(_key(password, salt)).decrypt(nonce, ct, MAGIC)
    except InvalidTag as exc:
        raise BackupError("wrong password, or the file is damaged") from exc


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BackupService:
    def __init__(self, db, settings, missions) -> None:
        self.db, self.settings, self.missions = db, settings, missions
        self._stop = threading.Event()

    # ---- settings (only you change these, from Settings > Backups) ---------------------------
    @property
    def default_dir(self) -> Path:
        return self.settings.profile_dir / "backups"

    def config(self) -> dict[str, Any]:
        row = self.db._one("SELECT value FROM profile WHERE key = ?", (SETTINGS_KEY,))
        conf = {"auto": True, "keep": 7, "folder": str(self.default_dir), "last_auto": None}
        return {**conf, **(json.loads(row["value"]) if row else {})}

    def set_config(self, auto: bool, keep: int, folder: str | None, allowed: list[str]) -> dict[str, Any]:
        f = Path(folder).expanduser().resolve() if folder else self.default_dir
        if folder and str(f) not in allowed and f != self.default_dir:
            raise BackupError("choose one of the folders you allowed in Settings, or the default backups folder")
        conf = {**self.config(), "auto": auto, "keep": max(1, min(keep, 60)), "folder": str(f)}
        self._save(conf)
        return conf

    def _save(self, conf: dict) -> None:
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profile (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE "
                         "SET value = excluded.value, updated_at = excluded.updated_at",
                         (SETTINGS_KEY, json.dumps(conf), now_iso()))

    # ---- create -----------------------------------------------------------------------------
    def _snapshot_db(self) -> bytes:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "aura.db"
            if self.db.key:  # encrypted database: export a plain copy into the (encrypted) archive
                driver.export(self.db.path, self.db.key, str(out), None)
                return out.read_bytes()
            src = sqlite3.connect(self.db.path)
            dst = sqlite3.connect(out)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            return out.read_bytes()

    def build_archive(self) -> tuple[bytes, dict[str, Any]]:
        files: dict[str, str] = {}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            dbb = self._snapshot_db()
            z.writestr("database/aura.db", dbb)
            files["database/aura.db"] = _sha(dbb)
            for folder in FOLDERS:
                root = self.settings.profile_dir / folder
                if not root.is_dir():
                    continue
                for p in sorted(root.rglob("*")):
                    if p.is_file() and not p.is_symlink() and p.stat().st_size <= MAX_FILE:
                        rel = f"{folder}/{p.relative_to(root).as_posix()}"
                        data = p.read_bytes()
                        z.writestr(rel, data)
                        files[rel] = _sha(data)
            with self.db.connect() as conn:
                schema = current_version(conn)
            manifest = {"format": 1, "app_version": __version__, "schema_version": schema, "created_at": now_iso(),
                        "profile_id": self.settings.profile_id, "files": files,
                        "excluded": "secrets (Windows Credential Manager), voice and language models, logs"}
            z.writestr("manifest.json", json.dumps(manifest, indent=1))
        return buf.getvalue(), manifest

    def create(self, password: str | None = None, folder: str | None = None, label: str = "manual") -> dict[str, Any]:
        if password is not None and len(password) < 8:
            raise BackupError("use a password of at least 8 characters")
        if self.db.key and not password:
            if label != "manual":
                password = self.db.key  # automatic/safety backups of an encrypted database use its key
            else:
                raise BackupError("database encryption is on, so backups need a password")
        dest = Path(folder) if folder else Path(self.config()["folder"])
        dest.mkdir(parents=True, exist_ok=True)
        data, manifest = self.build_archive()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        if password:
            data, ext = encrypt(data, password), "aurabak"
        else:
            ext = "zip"
        path = dest / f"AURA-backup-{label}-{stamp}.{ext}"
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(path)
        self.db.log_activity("backup.created", f"Backup saved: {path.name}", agent_id="security",
                             detail={"path": str(path), "encrypted": bool(password), "files": len(manifest["files"])})
        return {"path": str(path), "encrypted": bool(password), "bytes": len(data), "files": len(manifest["files"]),
                "created_at": manifest["created_at"]}

    def list(self) -> list[dict[str, Any]]:
        folder = Path(self.config()["folder"])
        if not folder.is_dir():
            return []
        out = []
        for p in sorted(folder.glob("AURA-backup-*"), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.suffix in (".zip", ".aurabak"):
                out.append({"path": str(p), "name": p.name, "bytes": p.stat().st_size, "encrypted": p.suffix == ".aurabak",
                            "modified": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")})
        return out

    # ---- verify / restore -------------------------------------------------------------------
    def _open(self, path: str, password: str | None) -> tuple[zipfile.ZipFile, dict[str, Any]]:
        p = Path(path)
        if not p.is_file():
            raise BackupError("backup file not found")
        blob = p.read_bytes()
        if blob.startswith(MAGIC):
            password = password or self.db.key  # automatic backups of an encrypted database use its key
            if not password:
                raise BackupError("this backup is encrypted: enter its password")
            blob = decrypt(blob, password)
        try:
            z = zipfile.ZipFile(io.BytesIO(blob))
            manifest = json.loads(z.read("manifest.json"))
        except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as exc:
            raise BackupError("not a valid AURA backup") from exc
        files = manifest.get("files", {})
        for name in files:  # every path is checked before anything is read
            if name.startswith("/") or ".." in Path(name).parts or "\\" in name or ":" in name:
                raise BackupError(f"unsafe path in backup: {name}")
            if not (name == "database/aura.db" or name.split("/")[0] in FOLDERS):
                raise BackupError(f"unexpected file in backup: {name}")
        for name, digest in files.items():
            try:
                if _sha(z.read(name)) != digest:
                    raise BackupError(f"{name} is damaged (checksum mismatch)")
            except KeyError as exc:
                raise BackupError(f"{name} is missing from the backup") from exc
        if "database/aura.db" not in manifest.get("files", {}):
            raise BackupError("the backup has no database")
        return z, manifest

    def verify(self, path: str, password: str | None = None) -> dict[str, Any]:
        _, m = self._open(path, password)
        return {"ok": True, "created_at": m["created_at"], "app_version": m["app_version"],
                "schema_version": m["schema_version"], "files": len(m["files"])}

    def restore(self, path: str, password: str | None = None) -> dict[str, Any]:
        z, manifest = self._open(path, password)
        if self.missions.list("active"):
            raise BackupError("a mission is running or waiting: cancel or finish it before restoring")
        safety = self.create(label="before-restore")
        with tempfile.TemporaryDirectory() as tmp:
            dbfile = Path(tmp) / "restore.db"
            dbfile.write_bytes(z.read("database/aura.db"))
            if self.db.key:
                swap = self.db.path + ".swap"
                driver.export(str(dbfile), None, swap, self.db.key)
                driver.remove_db_files(self.db.path)
                Path(swap).replace(self.db.path)
                src = None
            else:
                src = sqlite3.connect(dbfile)
            if src is not None:
                dst = sqlite3.connect(self.db.path)
                try:
                    src.backup(dst)  # replaces the live database safely, WAL included
                finally:
                    dst.close()
                    src.close()
        for folder in FOLDERS:
            root = self.settings.profile_dir / folder
            if root.is_dir():
                shutil.rmtree(root)
            root.mkdir(parents=True, exist_ok=True)
        for name in manifest["files"]:
            if name == "database/aura.db":
                continue
            target = (self.settings.profile_dir / name).resolve()
            if self.settings.profile_dir.resolve() not in target.parents:
                raise BackupError(f"unsafe path in backup: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))
        applied = migrate(self.db.path, key=self.db.key)  # an older backup is brought up to the current schema
        self.db.log_activity("backup.restored", f"Restored backup from {manifest['created_at']}", agent_id="security",
                             detail={"path": path, "safety_backup": safety["path"], "migrations": applied})
        return {"restored_from": manifest["created_at"], "files": len(manifest["files"]),
                "safety_backup": safety["path"], "migrations_applied": applied,
                "note": "Restart AURA so every screen reloads. Connect accounts again if this is a new PC."}

    # ---- automatic daily backups ------------------------------------------------------------
    def auto_due(self) -> bool:
        c = self.config()
        if not c["auto"]:
            return False
        return not c["last_auto"] or datetime.now(timezone.utc) - datetime.fromisoformat(c["last_auto"]) > timedelta(hours=23)

    def run_auto(self) -> dict[str, Any] | None:
        if not self.auto_due():
            return None
        res = self.create(label="auto")
        c = self.config()
        autos = [b for b in self.list() if "-auto-" in b["name"]]
        for old in autos[c["keep"]:]:
            Path(old["path"]).unlink(missing_ok=True)
        self._save({**c, "last_auto": now_iso()})
        return res

    def start_scheduler(self, interval_s: int = 3600) -> None:
        def loop():
            first = True
            while not self._stop.wait(30 if first else interval_s):
                first = False
                try:
                    self.run_auto()
                except Exception:  # noqa: BLE001
                    import logging
                    logging.getLogger("aura.backup").exception("automatic backup failed")
        threading.Thread(target=loop, name="aura-backup", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
