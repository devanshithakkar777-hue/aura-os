"""Render docs/SAMARTHYA_FEATURE_PARITY_MATRIX.md from backend/samarthya/parity.py.

Run:  python scripts/samarthya_parity.py
The test tests/samarthya/test_parity.py fails if the document and the data disagree.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.samarthya import parity  # noqa: E402

OUT = ROOT / "docs" / "SAMARTHYA_FEATURE_PARITY_MATRIX.md"
STATUS = {"built": "Built", "built_client": "Built (browser only)", "partial": "Partly built", "not_built": "Not built",
          "human_only": "Needs people"}
INTEG = {"none": "Not yet", "partial": "**Partial**", "integrated": "Integrated"}
ORIGIN = {"R-latest": "Latest round", "R-second": "Second round", "R-blueprint": "Blueprint round", "R-final": "Final round",
          "R-closing": "Closing round", "not-built": "Still not built", "README": "README / code"}


def yn(b: bool) -> str:
    return "yes" if b else "-"


def cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ")


def render() -> str:
    s = parity.summary()
    lines = [
        "# Samarthya feature-parity matrix",
        "",
        "Generated from `backend/samarthya/parity.py` by `python scripts/samarthya_parity.py`. Do not edit by hand;",
        "`tests/samarthya/test_parity.py` fails if this file and the data disagree. The same data is served at",
        "`GET /api/v1/samarthya/capabilities`.",
        "",
        "Source of truth: Samarthya `BUILD_STATUS.md` and code at commit `0fb06f0` (27 November 2026), read file by file.",
        "Every feature BUILD_STATUS names has a row: the 22 original pillars, blueprint pillars 23 to 27, every later",
        "round, both \"still not built\" lists, plus built pieces found only in the code or README.",
        "",
        "## Summary",
        "",
        f"- Features tracked: **{s['features']}** (27 blueprint pillars plus {s['features'] - 27} further rows).",
        f"- In Samarthya: {', '.join(f'{STATUS[k]} {v}' for k, v in sorted(s['by_samarthya_status'].items()))}.",
        f"- In AURA: {', '.join(f'{INTEG[k].strip('*')} {v}' for k, v in sorted(s['by_integration'].items()))}. "
        "**Nothing is marked integrated**: \"Partial\" means the domain logic is ported into `backend/samarthya` and pinned by",
        "  tests (the editorial workflow, Ask, export and delete also run on AURA's shared Evidence and consent layers through",
        "  `/api/v1/samarthya`), but there is no AURA screen and no agent use yet.",
        "- Verified on Windows: 0. Release ready: 0.",
        "- Content: every one of the 906 imported content rows is an unreviewed draft. Samarthya has never published anything.",
        "",
        "## Legend",
        "",
        "| Column | Meaning |",
        "|---|---|",
        "| In Samarthya | Built = works end to end (its content may be empty or draft). Browser only = no API, nothing stored. Partly built / Not built as BUILD_STATUS and the code show. |",
        "| In AURA today | What AURA already has that overlaps. `-` = nothing. |",
        "| Integration | Not yet / Partial (logic ported + tested) / Integrated (UI + storage + tests; none yet). |",
        "| Content, Review, Provider | Needs sourced content authored / second-person or professional review / an external data source or service. |",
        "| Other needs | people (real mentors, employers, institutions), legal, specialist (3D artist etc.), shared layer (AURA Evidence or consent layer). |",
        "| CI test | AURA test file covering the ported logic. |",
        "| Win / Release | Verified on Windows / release ready. All `-` until the laptop checks run. |",
        "",
    ]
    for key, name in parity.DESTINATIONS.items():
        rows = [f for f in parity.FEATURES if f.destination == key]
        if not rows:
            continue
        lines += [f"## {name}", "",
                  "| ID | Feature | Listed in | Samarthya implementation | In Samarthya | In AURA today | AURA destination | Integration | Content | Review | Provider | Other needs | CI test | Win | Release | Notes |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for f in rows:
            other = ", ".join(n.replace("_", " ") for n in f.needs if n not in ("content", "review", "provider")) or "-"
            lines.append("| " + " | ".join([
                f"`{f.id}`", cell(f.name), ORIGIN.get(f.origin, f"Pillar {f.origin[1:]}" if f.origin.startswith("P") else f.origin),
                cell(f"`{f.source}`" if f.source != "-" else "-"), STATUS[f.samarthya_status], cell(f.aura_existing), cell(f.aura_target),
                INTEG[f.integration], yn("content" in f.needs), yn("review" in f.needs), yn("provider" in f.needs), other,
                f"`{f.test.split('/')[-1]}`" if f.test else "-", yn(f.verified_windows), yn(f.release_ready), cell(f.note) or "-",
            ]) + " |")
        lines.append("")
    lines += ["## Mandate agents and where they come from", "",
              "AURA extends its existing agent profiles (career, learning, opportunity, research, founder, personal) with these",
              "capabilities rather than adding disconnected systems. None is wired yet.", ""]
    lines += [f"- {a}" for a in parity.MANDATE_AGENTS]
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(parity.FEATURES)} features)")
