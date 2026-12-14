"""Mission tools for Market & World Intelligence (read-only research; nothing is bought or sold)."""
from __future__ import annotations

import json

from pydantic import BaseModel, Field

from backend.market import mission as MM
from backend.tools.runtime import ToolContext, ToolError, ToolResult
from backend.tools.site import _mission_dir


class GatherArgs(BaseModel):
    question: str = Field(min_length=5, max_length=600)
    refresh: bool = True


class MarketAuditArgs(BaseModel):
    from_step: int = Field(ge=1, le=12)


def market_gather(a: GatherArgs, ctx: ToolContext) -> ToolResult:
    if MM.SERVICE is None:
        raise ToolError("market intelligence is not available")
    ws = _mission_dir(ctx)
    F = MM.gather(MM.SERVICE, a.question, a.refresh)
    MM.write(ws, "findings.json", F.to_dict())
    if not F.items:
        raise ToolError("no market findings could be produced: " + ("; ".join(F.unknowns) or "no data"))
    return ToolResult(True, F.brief(), {"intent": F.intent, "findings": len(F.items), "unknowns": F.unknowns})


def market_audit(a: MarketAuditArgs, ctx: ToolContext) -> ToolResult:
    ws = _mission_dir(ctx)
    p = ws / "market" / "findings.json"
    if not p.is_file():
        raise ToolError("no market findings: run market.gather first")
    row = ctx.db._one("SELECT output, status FROM mission_steps WHERE mission_id = ? AND idx = ?", (ctx.mission_id, a.from_step))
    if not row or row["status"] != "done" or not row["output"]:
        raise ToolError(f"step {a.from_step} has no finished answer to audit")
    findings = json.loads(p.read_text(encoding="utf-8"))
    res = MM.audit(row["output"], findings)
    MM.write(ws, "audit.json", res)
    MM.write(ws, "report.md", MM.report(row["output"], findings, res))
    if not res["passed"]:
        why = []
        if res["uncited"]:
            why.append("the answer cites no findings")
        if res["unknown_citations"]:
            why.append("cites findings that do not exist: " + ", ".join(res["unknown_citations"]))
        if res["unsupported_numbers"]:
            why.append("numbers not found in any finding: " + ", ".join(res["unsupported_numbers"][:10]))
        raise ToolError("market audit failed: " + "; ".join(why) + ". See market/report.md and market/audit.json.")
    return ToolResult(True, f"Market audit passed: {len(res['cited'])} findings cited, no unsupported numbers. "
                            "Report with sources and disclaimer: market/report.md", res)
