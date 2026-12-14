"""My Journey records used by the ported resume logic. Plain data, no storage: personal records will be kept
under the consent scopes in shared.PERSONAL_SCOPES (samarthya.resume, samarthya.profile) in a later increment."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from backend.samarthya.vocab import MASTER_SECTIONS


@dataclass
class Entry:
    """One master-profile entry (Samarthya master_entries row)."""
    id: int
    section: str
    title: str
    organisation: str | None = None
    location: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    current: bool = False
    detail: str | None = None
    bullets: list[str] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    position: int = 0

    def __post_init__(self) -> None:
        if self.section not in MASTER_SECTIONS:
            raise ValueError(f"section must be one of: {', '.join(MASTER_SECTIONS)}")
        if not self.title.strip():
            raise ValueError("title is required")
