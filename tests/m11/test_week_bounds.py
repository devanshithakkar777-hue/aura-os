from __future__ import annotations

from datetime import date, timedelta, timezone

from backend.dream.engine import evolution

IST = timezone(timedelta(hours=5, minutes=30))


def _run(db, at):
    db._insert("tool_runs", {"id": f"run_{at[:19]}", "tool": "files.read", "agent_id": "developer",
                             "approval_id": None, "mission_id": None, "arguments": {}, "ok": 1, "output": "",
                             "error": "", "duration_ms": 1, "created_at": at})


def test_monday_early_morning_ist_counts_in_this_week(container):
    db = container.db
    _run(db, "2026-12-13T19:00:00+00:00")  # Monday 14 Dec, 00:30 IST
    _run(db, "2026-12-13T18:00:00+00:00")  # Sunday 13 Dec, 23:30 IST: last week
    ev = evolution(db, weeks=2, today=date(2026, 12, 14), tz=IST)
    last, this = ev["weeks"]
    assert this["week"] == "2026-12-14" and this["tool_runs"] == 1
    assert last["week"] == "2026-12-07" and last["tool_runs"] == 1
