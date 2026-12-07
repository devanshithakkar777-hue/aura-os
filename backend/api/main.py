"""AURA backend entry point. Run: python -m backend  (or scripts\\start_backend.bat)."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import __version__

API_VERSION = "1"
API_PREFIX = f"/api/v{API_VERSION}"  # versioned contract; breaking changes go to /api/v2
from backend.api.deps import Container, build_container
from backend.api.middleware.logging import RequestLogMiddleware, configure_logging
from backend.api.routes import approvals, core, system, tasks, voice


def create_app(container: Container | None = None) -> FastAPI:
    container = container or build_container()
    configure_logging(container.settings.logs_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        container.db.log_activity("system.start", f"AURA Core v{__version__} started",
                                  detail={"model": container.router.status()["active"]})
        yield

    app = FastAPI(title="AURA Core", version=__version__, lifespan=lifespan)
    app.state.container = container
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=list(container.settings.allowed_origins),
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["X-AURA-Fallback", "X-AURA-API-Version"])
    for r in (core.router, tasks.router, approvals.router, voice.router, system.router):
        app.include_router(r, prefix=API_PREFIX)

    @app.middleware("http")
    async def api_version_header(request, call_next):
        response = await call_next(request)
        response.headers["X-AURA-API-Version"] = API_VERSION
        return response
    return app


def run() -> None:
    import uvicorn

    container = build_container()
    s = container.settings
    print(f"AURA Core v{__version__} on http://{s.host}:{s.port}  (data: {s.data_dir})")
    uvicorn.run(create_app(container), host=s.host, port=s.port, log_level="warning")


if __name__ == "__main__":
    run()
