"""What Samarthya needs from AURA's shared foundations.

Devanshi approved ONE shared Evidence & Source layer and ONE shared profile/consent model for all
domains (Research, Market, Samarthya), owned by the platform track. Samarthya keeps no store of its
own for content or consent, so there are never two sources of truth. The adapters in shared.py implement these protocols
on container.evidence and container.consent (docs/SHARED_FOUNDATIONS.md). The defaults below
(nothing published, every personal scope denied) apply only when those layers are absent, e.g. in
isolated unit tests.
"""
from __future__ import annotations

from typing import Protocol

from backend.samarthya.workflow import AuditEvent, Item

# Personal-data scopes (named to fit the shared consent model; the journal is under "wellness." so it is sensitive).
from backend.samarthya.shared import PERSONAL_SCOPES as SCOPES  # noqa: E402  (re-exported for api.py)

SENSITIVE = {"wellness.samarthya_journal"}
AGGREGATE_MIN_K = 10  # institution / pay aggregates are shown only for groups of at least 10, with explicit opt-in


class EvidenceStore(Protocol):
    def items(self, domain: str, kind: str | None = None) -> list[Item]: ...
    def save(self, domain: str, item: Item, event: AuditEvent) -> None: ...
    def record_unanswered(self, domain: str, normalized: str, example: str) -> None: ...


class ConsentGate(Protocol):
    def allowed(self, scope: str, grantee: str) -> bool: ...


class NoEvidenceYet:
    """Default until the shared Evidence layer exists: nothing is published, nothing is saved."""

    def items(self, domain: str, kind: str | None = None) -> list[Item]:
        return []

    def save(self, domain: str, item: Item, event: AuditEvent) -> None:
        raise NotImplementedError("Samarthya content storage waits for AURA's shared Evidence & Source layer")

    def record_unanswered(self, domain: str, normalized: str, example: str) -> None:
        return None  # dropped, never kept with any identity


class DenyAll:
    """Default until the shared consent layer exists: no agent or service sees Samarthya personal data."""

    def allowed(self, scope: str, grantee: str) -> bool:
        return False


__all__ = ["SCOPES", "SENSITIVE", "AGGREGATE_MIN_K", "EvidenceStore", "ConsentGate", "NoEvidenceYet", "DenyAll"]
