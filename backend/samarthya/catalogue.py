"""Samarthya's draft content catalogue, read from the CSVs copied from the Samarthya repository.

The files in seed/ are byte-for-byte copies of Samarthya content/imports/ at commit 0fb06f0
(checksums in seed/MANIFEST.json, pinned by tests). Every row becomes a DRAFT Item: nothing here is
published or reviewed, and this module never changes a status. A row whose source is a placeholder
(pathways.csv points at a stand-in brief URL) is kept, but flagged, and the workflow refuses to
submit it until a real source replaces it.

The education catalogue was planned for about 500 qualifications. These files give what Samarthya
actually built, no more: the counts are reported as they are, never padded.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from dataclasses import replace
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.samarthya.workflow import Item, Source

SEED = Path(__file__).parent / "seed"
IMPORTER = "samarthya-import"

# file -> content kind, in Samarthya's import order
FILES = [
    ("sectors.csv", "sector"),
    ("qualifications.csv", "qualification"),
    ("pathways.csv", "qualification"),
    ("pathways_tables.csv", "qualification"),
    ("roles.csv", "role"),
    ("lessons.csv", "lesson"),
    ("library_items.csv", "library_item"),
    ("opportunities.csv", "opportunity"),
    ("wellness_resources.csv", "wellness_resource"),
    ("practical_tools.csv", "practical_tool"),
]
ENRICH = ["enrich_professional.csv", "enrich_councils.csv"]
SOURCE_COLS = {"source_url", "source_title", "source_publisher", "source_kind", "last_verified"}
# The fields Samarthya's qualification template asks for; empty ones are shown as "Not yet verified".
QUALIFICATION_FIELDS = ["awarding_body", "duration_years", "eligibility", "entry_route", "training", "recognition",
                        "cost_note", "official_url"]
INT_FIELDS = {"duration_years", "minutes", "position", "edition_year", "min_year", "max_year"}


def manifest() -> dict[str, Any]:
    return json.loads((SEED / "MANIFEST.json").read_text(encoding="utf-8"))


def verify_seed() -> list[str]:
    """Files whose bytes differ from the Samarthya originals (empty list = untouched)."""
    bad = []
    for name, digest in manifest()["files"].items():
        p = SEED / name
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            bad.append(name)
    return bad


def _read(name: str) -> list[dict[str, str]]:
    with (SEED / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _source(row: dict[str, str]) -> Source | None:
    url = (row.get("source_url") or "").strip()
    if not url:
        return None
    return Source(url=url, title=(row.get("source_title") or "").strip(),
                  publisher=(row.get("source_publisher") or "").strip(), kind=(row.get("source_kind") or "").strip())


def _date(s: str | None) -> date | None:
    try:
        return date.fromisoformat((s or "").strip()) if (s or "").strip() else None
    except ValueError:
        return None


def _value(k: str, v: str) -> Any:
    v = (v or "").strip()
    if v == "":
        return None
    if k in INT_FIELDS:
        try:
            return int(v)
        except ValueError:
            return None  # e.g. "4.5": left blank, as Samarthya does, rather than rounded
    if k == "rolling":
        return v.lower() in ("1", "true", "yes")
    return v


def _origin(name: str) -> str:
    return f"samarthya:content/imports/{name}@{manifest()['origin_commit'][:7]}"


@lru_cache(maxsize=1)
def load() -> tuple[Item, ...]:
    """All seed rows as draft Items, deduplicated by (kind, slug) with the first file winning."""
    items: dict[tuple[str, str], Item] = {}
    for name, kind in FILES:
        for row in _read(name):
            slug = (row.get("slug") or "").strip()
            if not slug or (kind, slug) in items:
                continue
            data = {k: _value(k, v) for k, v in row.items() if k not in SOURCE_COLS and k != "slug"}
            items[(kind, slug)] = Item(kind=kind, slug=slug, data=data, source=_source(row),
                                       last_verified=_date(row.get("last_verified")), status="draft",
                                       created_by=IMPORTER, origin=_origin(name))
    for row in _read("ugc_streams.csv"):
        key = ("qualification", row["slug"].strip())
        if key in items and row.get("stream"):
            it = items[key]
            items[key] = replace(it, data={**it.data, "stream": row["stream"].strip()})
    for name in ENRICH:
        for row in _read(name):
            key = ("qualification", row["slug"].strip())
            if key not in items:
                continue
            it = items[key]
            extra = {k: _value(k, v) for k, v in row.items() if k not in SOURCE_COLS and k != "slug" and (v or "").strip()}
            # Samarthya's enrich replaces the row's source with the awarding body's own page.
            items[key] = replace(it, data={**it.data, **extra}, source=_source(row) or it.source,
                                 last_verified=_date(row.get("last_verified")) or it.last_verified,
                                 origin=it.origin + f"+{name}")
    return tuple(items.values())


def by_kind(kind: str) -> list[Item]:
    return [i for i in load() if i.kind == kind]


def unverified_fields(item: Item) -> list[str]:
    if item.kind != "qualification":
        return []
    return [f for f in QUALIFICATION_FIELDS if item.data.get(f) in (None, "")]


def summary() -> dict[str, Any]:
    items = load()
    kinds = Counter(i.kind for i in items)
    statuses = Counter(i.status for i in items)
    placeholder = Counter(i.kind for i in items if i.source is None or i.source.problems())
    quals = by_kind("qualification")
    complete = sum(1 for q in quals if not unverified_fields(q))
    m = manifest()
    return {
        "origin": {"repo": m["origin_repo"], "commit": m["origin_commit"], "path": m["origin_path"]},
        "seed_untouched": not verify_seed(),
        "notice": "Every item is an unreviewed draft from Samarthya. None is published, so none is shown as a fact or used by Ask.",
        "counts": dict(sorted(kinds.items())),
        "by_status": dict(statuses),
        "needs_real_source": dict(sorted(placeholder.items())),
        "qualification_catalogue": {
            "planned": 500, "drafted": len(quals), "published": 0,
            "all_template_fields_filled": complete,
            "note": (f"Samarthya planned about 500 qualifications. {len(quals)} draft rows exist (UGC specified-degree "
                     f"lists plus the project brief); {placeholder.get('qualification', 0)} still cite the brief's placeholder "
                     f"link, {len(quals) - complete} have template fields not yet verified, and none is reviewed."),
        },
    }


def item_view(item: Item) -> dict[str, Any]:
    from backend.samarthya.workflow import provenance, title_of

    src_problems = item.source.problems() if item.source else ["No source"]
    return {"kind": item.kind, "slug": item.slug, "title": title_of(item), "data": item.data,
            "status": item.status, "label": "Draft, not reviewed" if item.status == "draft" else item.status,
            "provenance": provenance(item), "source_problems": src_problems,
            "not_yet_verified": unverified_fields(item), "origin": item.origin}
