"""Structured error envelope for every API failure:
{"error": {"code": "...", "message": "...", "request_id": "..."}, "detail": "..."}
`detail` duplicates the message for clients that expect FastAPI's default shape."""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.observability import current_request_id

log = logging.getLogger("aura.errors")

CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 409: "conflict",
         422: "validation_error", 429: "rate_limited", 503: "unavailable"}


def error_response(status: int, code: str, message: str, extra: dict | None = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "request_id": current_request_id(), **(extra or {})},
            "detail": message}
    return JSONResponse(body, status_code=status)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException):
        msg = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return error_response(exc.status_code, CODES.get(exc.status_code, "error"), msg)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        fields = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return error_response(422, "validation_error", "Request validation failed", {"fields": fields})

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("unhandled error: %s", exc)
        return error_response(500, "internal_error", "AURA hit an internal error. Details are in the log.")


__all__ = ["HTTPException", "error_response", "install_error_handlers"]
