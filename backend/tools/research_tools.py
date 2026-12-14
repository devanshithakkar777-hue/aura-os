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
    final: bool = True  # False: a check before the revision step (its findings feed the revision)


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
    _record_sources(ctx, res["chosen"])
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
    if not a.final:  # pre-revision check: keep the findings, the final audit writes the deliverable
        (d / "audit_draft.json").write_text(json.dumps({k: out[k] for k in ("metrics", "rejected", "unsupported",
                                                                            "issues", "passed")}, indent=2), encoding="utf-8")
        return ToolResult(True, revision_brief(out), {"metrics": out["metrics"], "issues": out["issues"]})
    (d / "report.md").write_text(report, encoding="utf-8")
    (d / "evidence.json").write_text(json.dumps(out["evidence"], indent=2), encoding="utf-8")
    (d / "audit.json").write_text(json.dumps({k: out[k] for k in ("metrics", "rejected", "unsupported", "weak",
                                                                    "issues", "integrity_passed", "quality_passed",
                                                                    "passed")}, indent=2), encoding="utf-8")
    _record_claims(ctx, out["evidence"], out["unsupported"], chosen)
    m = out["metrics"]
    lines = [f"Audit {'passed' if out['passed'] else 'FAILED'}: {m['sources_cited']} sources cited "
             f"({m['verified_cited']} verified, {m['partial_cited']} partially verified).",
             f"Claims: {m['claims']}, cited {m['cited_claims']}, unsupported {m['unsupported_claims']} "
             f"(rate {m['unsupported_rate']}), weak support {m['weak_support']}.",
             f"Rejected citations: {m['rejected_citations']}. Model reference list replaced: "
             f"{m['model_reference_list_replaced']}. Report completeness: {m['report_completeness']}."]
    lines += [f"- quality problem: {i}" for i in out["issues"]]
    lines += [f"- rejected {r['value']}: {r['reason']}" for r in out["rejected"][:20]]
    return ToolResult(True, "\n".join(lines), {"metrics": m, "report": "research/report.md"})


def revision_brief(out: dict) -> str:
    """What the revision step must fix, in plain lines (it sees this as untrusted tool output)."""
    if out["passed"]:
        return "Audit of the draft: no problems found. No revision needed: return the draft unchanged."
    lines = ["Audit of the draft: REVISION NEEDED."]
    lines += [f"- {i}" for i in out["issues"]]
    if out["rejected"]:
        lines.append(f"- {len(out['rejected'])} citations were not among the verified sources and must be removed")
    if out["unsupported"]:
        lines.append("Uncited claims (cite a verified source for each, or delete it):")
        lines += [f"  * {u}" for u in out["unsupported"][:15]]
    uncited = out["metrics"].get("uncited_sources") or []
    if uncited:
        lines.append("Verified sources not yet cited (discuss each where relevant): " + ", ".join(uncited))
    return "\n".join(lines)


# ---- shared Evidence & Source layer ----------------------------------------------------------------
def _evidence(ctx: ToolContext):
    from backend.evidence import EvidenceStore
    return EvidenceStore(ctx.db)


def _record_sources(ctx: ToolContext, chosen) -> None:
    from backend.evidence import SourceIn
    ev = _evidence(ctx)
    for r in chosen:
        url = f"https://doi.org/{r.doi}" if r.doi else (r.url or "")
        if not url:
            continue
        ev.add_source(SourceIn(scope="research", url=url, title=r.title[:500], publisher=r.venue[:200],
                               owner_group=r.venue[:200] or r.source, kind="academic", doi=r.doi,
                               published_on=str(r.year) if r.year else None,
                               access="abstract" if r.abstract else "metadata",
                               meta={"status": r.status, "databases": r.found_in, "mission_id": ctx.mission_id,
                                     "report_id": r.id, "retracted": r.retracted}), actor="research.discover")


def _record_claims(ctx: ToolContext, evidence: list[dict], unsupported: list[str], chosen) -> None:
    ev = _evidence(ctx)
    by_id = {r.id: r for r in chosen}
    for e in evidence:
        srcs = []
        for sid in e["sources"]:
            r = by_id.get(sid)
            url = (f"https://doi.org/{r.doi}" if r.doi else r.url) if r else ""
            row = ctx.db._one("SELECT id FROM ev_sources WHERE scope = 'research' AND url = ?",
                              (__import__("backend.evidence", fromlist=["canonical_url"]).canonical_url(url),)) \
                if url else None
            if row:
                srcs.append(row["id"])
        statuses = {by_id[s].status for s in e["sources"] if s in by_id}
        status = "verified" if statuses == {"verified"} and not e.get("flag") else "partially_verified"
        if not srcs:
            status = "unverified"
        ev.add_claim("research", e["claim"], srcs, status, "research.audit",
                     {"support": e["support"], "access": e["access"], "flag": e.get("flag", ""),
                      "mission_id": ctx.mission_id})
    for sent in unsupported:
        ev.add_claim("research", sent, [], "unverified", "research.audit",
                     {"reason": "no citation", "mission_id": ctx.mission_id})
