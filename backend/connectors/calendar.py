"""Calendar: create an event as a standard .ics file and open it, so your own calendar app
(Outlook, Google Calendar via import, Windows Calendar) adds it after you confirm there.
No account access is needed and nothing is sent to anyone."""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field, field_validator

from backend.tools.runtime import ToolContext, ToolError, ToolResult


class EventArgs(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    start: str  # ISO 8601, e.g. 2026-12-10T15:00 (local time) or with offset
    end: str | None = None
    duration_minutes: int = Field(60, ge=5, le=24 * 60)
    location: str = Field("", max_length=300)
    description: str = Field("", max_length=4000)
    open_file: bool = True

    @field_validator("start", "end")
    @classmethod
    def iso(cls, v: str | None) -> str | None:
        if v is None:
            return v
        try:
            datetime.fromisoformat(v)
        except ValueError as exc:
            raise ValueError("use a date and time like 2026-12-10T15:00") from exc
        return v


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fmt(dt: datetime) -> str:
    if dt.tzinfo:
        return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return dt.strftime("%Y%m%dT%H%M%S")  # floating: your calendar uses local time


def build_ics(a: EventArgs) -> str:
    start = datetime.fromisoformat(a.start)
    end = datetime.fromisoformat(a.end) if a.end else start + timedelta(minutes=a.duration_minutes)
    if end <= start:
        raise ToolError("the event must end after it starts")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AURA//Personal AI OS//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "BEGIN:VEVENT", f"UID:{uuid.uuid4()}@aura.local",
             f"DTSTAMP:{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
             f"DTSTART:{_fmt(start)}", f"DTEND:{_fmt(end)}", f"SUMMARY:{_esc(a.title)}"]
    if a.location:
        lines.append(f"LOCATION:{_esc(a.location)}")
    if a.description:
        lines.append(f"DESCRIPTION:{_esc(a.description)}")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"


def calendar_create_event(a: EventArgs, ctx: ToolContext) -> ToolResult:
    ics = build_ics(a)
    # roots: [mission folder (missions only), AURA's documents folder, folders you allowed]
    folder = ctx.roots[1] if ctx.mission_id and len(ctx.roots) > 1 else ctx.roots[0]
    out_dir = folder / "calendar"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in a.title)[:60].strip() or "event"
    path = out_dir / f"{a.start[:10]} {safe}.ics"
    path.write_text(ics, encoding="utf-8", newline="")
    opened = False
    if a.open_file and not os.environ.get("AURA_NO_DESKTOP_OPEN"):
        try:
            if os.name == "nt":
                os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
            else:
                subprocess.Popen(["xdg-open" if sys.platform != "darwin" else "open", str(path)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            opened = True
        except OSError:
            opened = False
    return ToolResult(True, f"Created {path.name}" + (" and opened it in your calendar app" if opened else ""),
                      {"path": str(path), "opened": opened})
