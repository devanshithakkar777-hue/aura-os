"""Structured request log written to data/logs/aura.log (JSON lines)."""
from __future__ import annotations

import json
import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from backend.observability import current_request_id


def configure_logging(logs_dir: Path) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("aura")
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    fh = RotatingFileHandler(logs_dir / "aura.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(logging.Formatter('{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":%(message)s}'))
    root.addHandler(fh)
    root.addHandler(logging.StreamHandler())


class RequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        ms = round((time.perf_counter() - start) * 1000, 1)
        logging.getLogger("aura.http").info(json.dumps(
            {"method": request.method, "path": request.url.path, "status": response.status_code, "ms": ms,
             "request_id": current_request_id()}))
        return response
