"""Connections you set up yourself. Secrets go to Windows Credential Manager and are never returned."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError

router = APIRouter(prefix="/connectors")


class GithubIn(BaseModel):
    repos: list[str] = Field(default_factory=list, max_length=50)
    token: str | None = Field(None, max_length=400)


class EmailIn(BaseModel):
    address: str
    app_password: str | None = Field(None, max_length=200)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    display_name: str = Field("", max_length=80)


def svc(request: Request):
    return request.app.state.container.connectors


@router.get("")
def status(request: Request):
    return svc(request).status()


@router.put("/github")
def put_github(body: GithubIn, request: Request):
    try:
        return svc(request).set_github(body.repos, (body.token or "").strip() or None)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.put("/email")
def put_email(body: EmailIn, request: Request):
    conf = body.model_dump(exclude={"app_password"})
    try:
        return svc(request).set_email(conf, (body.app_password or "").replace(" ", "") or None)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/{name}")
def disconnect(name: str, request: Request):
    try:
        svc(request).disconnect(name)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"disconnected": name}
