# Milestone 1 — Core foundation (report)

Date: 2026-12-07. Personal-first scope (commercial cloud deferred by Devanshi).

## Files created or modified
New: `backend/memory/migrations/` (runner + `0001_initial.sql`, `0002_request_tracing.sql`),
`backend/contracts.py`, `backend/health.py`, `backend/observability.py`, `backend/api/errors.py`,
`scripts/export_contracts.py`, `packages/contracts/openapi.json`, `apps/desktop/src/lib/contracts.gen.ts`,
`tests/memory/test_migrations.py`, `tests/integration/test_foundation.py`.
Modified: `backend/api/main.py`, routes (response models), `backend/memory/store.py`,
`backend/config/settings.py`, `backend/orchestrator/state.py`, `apps/desktop/src-tauri/src/lib.rs`,
`apps/desktop/src/lib/{api,types,store}.ts(x)`, `SettingsPanel.tsx`, `useVoice.ts`, `package.json` (TypeScript pinned to 5.9 for tooling compatibility, `openapi-typescript` added).

## Architecture changes
- **Migrations**: numbered SQL files applied in order in a transaction, recorded with SHA-256 checksums in
  `schema_migrations`. Edited migrations are refused; version gaps are refused; the DB is copied to
  `aura.db.bak-<version>` before upgrading; failures roll back. v0.1 databases upgrade in place.
- **Contracts**: Pydantic response models in `backend/contracts.py` are the single source of truth.
  `export_contracts.py` writes OpenAPI and generates TypeScript; desktop types are aliases of the generated
  schema; a test fails if either artifact is stale.
- **Errors**: every failure returns `{"error": {"code", "message", "request_id"}, "detail"}`; unhandled
  exceptions are logged and return `internal_error` without leaking internals.
- **Tracing**: `X-Request-ID` (accepted or generated) is returned, written to the JSON request log and stored
  on activity rows.
- **Health**: `/api/v1/health` (liveness, unauthenticated) and `/api/v1/health/components` (database, data folder
  writable, disk space, model runtime, voice) with overall ok/degraded/down. Shown in Settings → System health.
- **Supervisor + local auth**: the Tauri shell creates a random token per launch, passes it to the backend
  (`AURA_API_TOKEN`) and the UI (`backend_token` command). All `/api/v1` routes except liveness require it
  (WebSocket via `?token=`). The shell restarts a crashed backend, at most 5 times in 5 minutes, and tells the
  UI. A backend you start yourself (dev) runs without a token, as before. CORS is now outermost so 401s carry CORS headers.

## Tests executed and results
- `pytest`: **61 passed** (48 existing + 7 migrations + 6 foundation: error envelope, validation envelope,
  request id on activity, component health, token enforcement incl. WebSocket and CORS preflight, contract drift).
- `tsc --noEmit` (strict): clean. `vite build`: success. `cargo check` (shell with supervisor/token): success.

## Not tested here
Supervisor restart and token flow inside the real Windows app (compiled only); installer build on Windows.

## Known limitations
- Token protects against other local programs casually calling the API; it is not protection against malware running as you.
- Migrations are forward-only (restore the `.bak` file to go back).
- Voice/models endpoints still return untyped dicts (`ModelStatus`, `VoiceStatus` are hand-written TS types).

## Security implications
Positive: local API now authenticated in the packaged app; errors no longer echo exception text; migration
tampering detected. No new network exposure.

## Performance implications
Negligible: one contextvar per request, one extra column; migration check is a single query at start-up.

## How to run / verify
`python -m pytest` → 61 passed. Packaged app: Settings → System health lists five components. Kill
`aura-backend.exe` in Task Manager → AURA shows "restarting" and recovers within a few seconds.
After changing an API model: `python scripts/export_contracts.py`.

## Remaining work
Milestone 2 (desktop experience) next.
