"""Backups: create, list, verify, restore, automatic daily backups."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.hardening.backup import BackupError

router = APIRouter(prefix="/backups")
encryption_router = APIRouter(prefix="/system/encryption")


class CreateIn(BaseModel):
    password: str | None = Field(None, max_length=200)


class FileIn(BaseModel):
    path: str = Field(max_length=1000)
    password: str | None = Field(None, max_length=200)


class RestoreIn(FileIn):
    confirm: Literal["RESTORE"]  # typed by you in the confirmation dialog


class ConfigIn(BaseModel):
    auto: bool = True
    keep: int = 7
    folder: str | None = None


def svc(request: Request):
    return request.app.state.container.backups


def _guard(fn):
    try:
        return fn()
    except BackupError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("")
def list_backups(request: Request):
    return {"config": svc(request).config(), "backups": svc(request).list()}


@router.post("", status_code=201)
def create_backup(body: CreateIn, request: Request):
    return _guard(lambda: svc(request).create(body.password or None))


@router.post("/verify")
def verify_backup(body: FileIn, request: Request):
    return _guard(lambda: svc(request).verify(body.path, body.password or None))


@router.post("/restore")
def restore_backup(body: RestoreIn, request: Request):
    return _guard(lambda: svc(request).restore(body.path, body.password or None))


@router.put("/config")
def set_config(body: ConfigIn, request: Request):
    ct = request.app.state.container
    return _guard(lambda: svc(request).set_config(body.auto, body.keep, body.folder, ct.tools.folders()))


class EncryptIn(BaseModel):
    confirm: Literal["ENCRYPT", "DECRYPT"]


@encryption_router.get("")
def encryption_status(request: Request):
    return request.app.state.container.encryption.status()


@encryption_router.post("")
def encryption_toggle(body: EncryptIn, request: Request):
    from backend.hardening.encryption import EncryptionError
    enc = request.app.state.container.encryption
    try:
        return enc.enable() if body.confirm == "ENCRYPT" else enc.disable()
    except EncryptionError as exc:
        raise HTTPException(400, str(exc)) from exc


updates_router = APIRouter(prefix="/system/updates")


@updates_router.get("")
def update_status(request: Request):
    return {"last": request.app.state.container.updates.last()}


@updates_router.post("/check")
def update_check(request: Request):
    return request.app.state.container.updates.check()
