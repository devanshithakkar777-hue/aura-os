"""Shared Evidence & Source layer (one for all domains: research, market, samarthya, ...).

    from backend.evidence import EvidenceStore, SourceIn, ReviewError
    ev = container.evidence                       # EvidenceStore
    src = ev.add_source(SourceIn(scope="market", url=..., publisher=..., owner_group=..., kind="official"))
    claim = ev.add_claim("market", "RBI kept the repo rate at 6.5%", [src["id"]], "corroborated", "market.verify")
    ev.independent_sources(claim["id"])            # distinct owner groups
    item = ev.create_item("samarthya", "Scholarship X", body, created_by="editor:asha", source_id=src["id"])
    ev.submit(item["id"], actor="editor:asha", last_verified="2026-12-01")
    ev.publish(item["id"], reviewer="Ravi Kulkarni")   # must differ from the editor; never an AI
    ev.published("samarthya")                       # only published, non-stale items are retrievable

Rules enforced here, not by each domain: a source is required to submit or publish; the reviewer is a named
person different from the editor and never an agent; only reviewers unpublish or re-verify; items go stale after
a per-scope number of days; every change is in the audit log."""
from backend.evidence.store import (CLAIM_STATUSES, SOURCE_KINDS, EvidenceStore, ReviewError, SourceIn,
                                    canonical_url)

__all__ = ["EvidenceStore", "SourceIn", "ReviewError", "CLAIM_STATUSES", "SOURCE_KINDS", "canonical_url"]
