"""Mission tools for academic research. Only search terms leave the computer (see policies)."""
from __future__ import annotations

import json
from typing import Any, Callable

from pydantic import BaseModel, Field

from backend.research import pipeline
from backend.research.sources import Crossref, OpenAlex, default_sources, http_fetch
from backend.tools.runtime import ToolContext, ToolError, ToolResult
from backend.tools.site import _mission_dir

# tests replace this with a fixture-backed fetch
FETCH: Callable[[str], tuple[int, str]] = http_fetch


class DiscoverArgs(BaseModel):
    question: str = Field(min_length=5, max_length=600)
    year_from: int | None = Field(None, ge=1900, le=2100)
    year_to: int | None = Field(None, ge=1900, le=2100)
    target: int | None = Field(None, ge=3, le=60)
    style: str | None = Field(None, pattern="^(apa|ieee|harvard)$")


class AuditArgs(BaseModel):
    from_step: int = Field(ge=1, le=12)


def _sources() -> tuple[list[Any], list[Any]]:
    return default_sources(FETCH), [Crossref(FETCH), OpenAlex(FETCH)]


def research_discover(a: DiscoverArgs, ctx: ToolContext) -> ToolResult:
    ws = _mission_dir(ctx)
    scope = pipeline.parse_scope(a.question)
    for k in ("year_from", "year_to", "target", "style"):
        if getattr(a, k) is not None:
            setattr(scope, k, getattr(a, k))
    sources, registries = _sources()
    res = pipeline.discover(scope, sources, registries)
    pipeline.write_workspace(ws, scope, res)
    if not res["reachable"]:
        raise ToolError("no scholarly database could be reached (check the internet connection); "
                        "AURA will not write a literature review from memory")
    return ToolResult(True, pipeline.brief(scope, res),
                      {"chosen": len(res["chosen"]), "verified": res["verified"], "partial": res["partial"],
                       "candidates": len(res["candidates"]), "duplicates_merged": res["duplicates_merged"],
                       "reachable": res["reachable"]})


def research_audit(a: AuditArgs, ctx: ToolContext) -> ToolResult:
    ws = _mission_dir(ctx)
    d = ws / "research"
    row = ctx.db._one("SELECT output, status FROM mission_steps WHERE mission_id = ? AND idx = ?",
                      (ctx.mission_id, a.from_step))
    if not row or row["status"] != "done" or not row["output"]:
        raise ToolError(f"step {a.from_step} has no finished draft to audit")
    chosen = pipeline.load_chosen(d)
    if not chosen:
        raise ToolError("no verified sources: run research.discover first")
    scope = json.loads((d / "scope.json").read_text(encoding="utf-8"))
    out = pipeline.audit(row["output"], chosen, scope.get("style", "apa"))
    report = out["report"] + "\n\n## Appendix: source verification\n\n" + pipeline.appendix(chosen) + "\n"
    (d / "report.md").write_text(report, encoding="utf-8")
    (d / "evidence.json").write_text(json.dumps(out["evidence"], indent=2), encoding="utf-8")
    (d / "audit.json").write_text(json.dumps({k: out[k] for k in ("metrics", "rejected", "unsupported", "weak",
                                                                    "passed")}, indent=2), encoding="utf-8")
    m = out["metrics"]
    lines = [f"Audit {'passed' if out['passed'] else 'FAILED'}: {m['sources_cited']} sources cited "
             f"({m['verified_cited']} verified, {m['partial_cited']} partially verified).",
             f"Claims: {m['claims']}, cited {m['cited_claims']}, unsupported {m['unsupported_claims']} "
             f"(rate {m['unsupported_rate']}), weak support {m['weak_support']}.",
             f"Rejected citations: {m['rejected_citations']}. Model reference list replaced: "
             f"{m['model_reference_list_replaced']}. Report completeness: {m['report_completeness']}."]
    lines += [f"- rejected {r['value']}: {r['reason']}" for r in out["rejected"][:20]]
    return ToolResult(True, "\n".join(lines), {"metrics": m, "report": "research/report.md"})
