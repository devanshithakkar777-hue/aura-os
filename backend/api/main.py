"""AURA backend entry point. Run: python -m backend  (or scripts\\start_backend.bat)."""
from __future__ import annotations

from contextlib import asynccontextmanager

import secrets

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import __version__

API_VERSION = "1"
API_PREFIX = f"/api/v{API_VERSION}"  # versioned contract; breaking changes go to /api/v2
from backend.api.deps import Container, build_container
from backend.api.errors import error_response, install_error_handlers
from backend.api.middleware.logging import RequestLogMiddleware, configure_logging
from backend.observability import new_request_id, reset_request_id, set_request_id
from backend.api.routes import approvals, attachments, catalogue, focus, timemachine, foundations, backups, connectors, core, m5, missions, profile, system, desktop, tasks, tools, voice


def create_app(container: Container | None = None) -> FastAPI:
    container = container or build_container()
    configure_logging(container.settings.logs_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        container.db.log_activity("system.start", f"AURA Core v{__version__} started",
                                  detail={"model": container.router.status()["active"]})
        container.missions.resume_interrupted()
        container.world.sync_profile()
        if container.settings.background_jobs:
            container.dream.start_scheduler()
            container.backups.start_scheduler()
            container.watch.start_scheduler()
        yield
        container.dream.stop()
        container.backups.stop()
        container.watch.stop()

    app = FastAPI(title="AURA Core", version=__version__, lifespan=lifespan)
    app.state.container = container
    app.add_middleware(RequestLogMiddleware)
    for r in (core.router, tasks.router, approvals.router, voice.router, system.router, profile.router, missions.router, tools.router, m5.router, connectors.router, backups.router, backups.encryption_router, backups.updates_router, desktop.router, attachments.router, foundations.router, catalogue.router, focus.router, timemachine.router):
        app.include_router(r, prefix=API_PREFIX)

    # Samarthya domain (education, careers, growth). Own module, own prefix: /api/v1/samarthya.
    from backend.samarthya.api import router as samarthya_router
    from backend.samarthya.shared import attach as samarthya_attach
    app.include_router(samarthya_router, prefix=API_PREFIX)
    samarthya_attach(app, container)  # content on the shared Evidence layer, export/delete via consent

    install_error_handlers(app)

    @app.middleware("http")
    async def request_context(request, call_next):
        # Local API token (set by the desktop shell). Dev runs without a token stay open on 127.0.0.1.
        token = container.settings.api_token
        if token and request.method != "OPTIONS" and request.url.path.startswith(API_PREFIX) \
                and not request.url.path.endswith("/health"):
            supplied = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
            if not secrets.compare_digest(supplied, token):
                return error_response(401, "unauthorized", "Missing or invalid AURA API token")
        rid = request.headers.get("x-request-id") or new_request_id()
        tok = set_request_id(rid)
        try:
            response = await call_next(request)
        finally:
            reset_request_id(tok)
        response.headers["X-AURA-API-Version"] = API_VERSION
        response.headers["X-Request-ID"] = rid
        return response

    # Added last = outermost, so CORS headers are present even on 401/500 responses.
    app.add_middleware(CORSMiddleware, allow_origins=list(container.settings.allowed_origins),
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["X-AURA-Fallback", "X-AURA-API-Version", "X-Request-ID"])
    return app


def run() -> None:
    import uvicorn

    from backend.hardening import watchdog

    watchdog.start_from_env()  # exit if the desktop app that started us is gone (crash or force-close)
    container = build_container()
    s = container.settings
    print(f"AURA Core v{__version__} on http://{s.host}:{s.port}  (data: {s.data_dir})")
    uvicorn.run(create_app(container), host=s.host, port=s.port, log_level="warning")


if __name__ == "__main__":
    run()
