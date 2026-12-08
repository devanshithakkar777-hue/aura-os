"""Component health monitor: database, model runtime, voice, disk, data directory."""
from __future__ import annotations

import shutil
import time

from backend import __version__
from backend.contracts import ComponentHealth, ComponentsHealthOut

STARTED = time.monotonic()
LOW_DISK_GB = 5.0


def _database(ct) -> ComponentHealth:
    try:
        stats = ct.db.stats()
        size = ct.settings.db_path.stat().st_size if ct.settings.db_path.exists() else 0
        return ComponentHealth(name="database", status="ok", detail=f"schema v{ct.db.schema_version()}",
                               data={**stats, "size_bytes": size})
    except Exception as exc:  # noqa: BLE001
        return ComponentHealth(name="database", status="down", detail=str(exc)[:200])


def _model(ct) -> ComponentHealth:
    st = ct.router.status()
    active = st.get("active", "offline")
    if active == "offline":
        hint = "No model connected. Install Ollama and run: ollama pull " + ct.settings.ollama_model
        return ComponentHealth(name="model", status="degraded", detail=hint, data=st)
    return ComponentHealth(name="model", status="ok", detail=f"active: {active}", data=st)


def _memory(ct) -> ComponentHealth:
    emb = ct.supervisor.embedder
    st = emb.status() if emb else {"mode": "keyword"}
    detail = (f"semantic search with {st['model']}" if st["mode"] == "semantic" else
              "keyword search (optional: ollama pull " + ct.settings.embed_model + " for semantic memory)")
    return ComponentHealth(name="memory", status="ok", detail=detail, data=st)


def _voice(ct) -> ComponentHealth:
    st = ct.voice.status()
    if not st["enabled"]:
        return ComponentHealth(name="voice", status="ok", detail="disabled in settings")
    if not st["push_to_talk"]:
        return ComponentHealth(name="voice", status="degraded", detail="speech recognition not installed",
                               data={"wake_word": st["wake_word"]})
    return ComponentHealth(name="voice", status="ok",
                           detail="push-to-talk ready" + ("; wake word ready" if st["wake_word"] else ""),
                           data={"wake_word": st["wake_word"]})


def _disk(ct) -> ComponentHealth:
    usage = shutil.disk_usage(ct.settings.data_dir)
    free_gb = round(usage.free / 1e9, 1)
    status = "degraded" if free_gb < LOW_DISK_GB else "ok"
    return ComponentHealth(name="disk", status=status, detail=f"{free_gb} GB free",
                           data={"free_gb": free_gb, "total_gb": round(usage.total / 1e9, 1)})


def _data_dir(ct) -> ComponentHealth:
    probe = ct.settings.profile_dir / ".write-test"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return ComponentHealth(name="data_dir", status="ok", detail=str(ct.settings.profile_dir))
    except OSError as exc:
        return ComponentHealth(name="data_dir", status="down", detail=f"not writable: {exc}")


def _browser(ct) -> ComponentHealth:
    from backend.tools.browser_js import status
    st = status()
    if not st["installed"]:
        return ComponentHealth(name="browser", status="degraded", detail=st["reason"], data=st)
    return ComponentHealth(name="browser", status="ok", detail="JavaScript browser available", data=st)


def _tls_env(ct) -> ComponentHealth:
    import os
    from pathlib import Path
    bad = [f"{n}={os.environ[n]}" for n in ("CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "SSL_CERT_FILE")
           if os.environ.get(n) and not Path(os.environ[n]).exists()]
    if bad:
        return ComponentHealth(name="certificates", status="degraded",
                               detail="Certificate variable points to a missing file: " + "; ".join(bad) +
                                      ". Cloud models and web pages may fail. Remove it in Environment Variables.")
    return ComponentHealth(name="certificates", status="ok", detail="system certificates")


def check(ct) -> ComponentsHealthOut:
    comps = [f(ct) for f in (_database, _data_dir, _disk, _model, _memory, _voice, _browser, _tls_env)]
    overall = "down" if any(c.status == "down" for c in comps if c.name in ("database", "data_dir")) else \
        "degraded" if any(c.status != "ok" for c in comps) else "ok"
    try:
        schema = ct.db.schema_version()
    except Exception:  # noqa: BLE001
        schema = 0
    return ComponentsHealthOut(status=overall, version=__version__, schema_version=schema,
                               uptime_seconds=round(time.monotonic() - STARTED, 1), components=comps)
