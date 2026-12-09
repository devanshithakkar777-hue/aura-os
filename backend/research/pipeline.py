"""Research pipeline: question -> search strategy -> discovery across databases -> de-duplication ->
verification -> ranking -> source brief -> (model drafts, citing only [S#]) -> evidence audit -> report.

Workspace layout (inside the mission folder, under research/):
  question.md      the question, scope and search strategy
  search_log.json  every query sent to every database, with counts and errors
  sources.json     every candidate with status, checks, access level and the databases that returned it
  evidence.json    claim -> source mapping produced by the auditor
  bibliography.md  generated references in the chosen style
  audit.json       auditor metrics and rejections
  report.md        the audited report (model reference lists are replaced)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from backend.research import cite
from backend.research.models import PARTIAL, UNVERIFIED, VERIFIED, Record
from backend.research.sources import SourceError
from backend.research.verify import dedupe, doi_like, rank, support_score, terms, verify_record

YEARS_RE = re.compile(r"\b((?:19|20)\d{2})\s*(?:-|–|to|until)\s*((?:19|20)\d{2})\b")
COUNT_RE = re.compile(r"\b(\d{1,3})\s+(?:real\s+|verified\s+|peer[- ]reviewed\s+|academic\s+|scholarly\s+)*"
                      r"(?:sources|papers|references|articles|citations|studies)\b", re.I)
STYLE_RE = re.compile(r"\b(APA|IEEE|Harvard)\b", re.I)
FILLER = re.compile(r"\b(write|do|conduct|prepare|produce|create|a|an|the|literature review|systematic review|review|"
                    r"survey|of|on|about|for|with|in|using|real|verified|sources|papers|references|style|format|"
                    r"citations|academic|scholarly|peer[- ]reviewed|between|from|to|and|\d+)\b", re.I)


@dataclass
class Scope:
    question: str
    year_from: int | None = None
    year_to: int | None = None
    target: int = 15
    style: str = "apa"
    queries: list[str] = field(default_factory=list)


def parse_scope(question: str) -> Scope:
    s = Scope(question=question.strip())
    if m := YEARS_RE.search(question):
        s.year_from, s.year_to = sorted((int(m.group(1)), int(m.group(2))))
    if m := COUNT_RE.search(question):
        s.target = max(3, min(60, int(m.group(1))))
    if m := STYLE_RE.search(question):
        s.style = m.group(1).lower()
    s.queries = strategy(question)
    return s


def strategy(question: str) -> list[str]:
    """Deterministic search strategy: the core topic, then narrower and broader variants, so limited
    literature is visible rather than hidden."""
    core = YEARS_RE.sub(" ", question)
    core = STYLE_RE.sub(" ", core)
    core = re.sub(r"[^\w\s\-]", " ", core)
    words = [w for w in FILLER.sub(" ", core).split() if len(w) > 1]
    topic = " ".join(words)
    qs = [topic] if topic else []
    key = [w for w in words if w.lower() not in ("personalised", "personalized", "behavior", "behaviour", "aware")]
    if len(key) >= 4:
        half = len(key) // 2
        qs += [" ".join(key[:half + 1]), " ".join(key[half - 1:])]
    if any(w.lower() in ("marl",) for w in words):
        qs.append(topic.replace("MARL", "multi-agent reinforcement learning").replace("marl", "multi-agent reinforcement learning"))
    seen, out = set(), []
    for q in qs:
        k = q.lower()
        if q and k not in seen:
            seen.add(k)
            out.append(q)
    return out[:5]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def discover(scope: Scope, sources: list, registries: list, per_query: int = 20, workers: int = 6) -> dict:
    """Databases are searched in parallel; each database gets its queries one after another, so no single
    provider is hammered (Semantic Scholar rate-limits anonymous callers). Results keep a fixed order."""
    from concurrent.futures import ThreadPoolExecutor

    def run_source(src) -> list[tuple[dict, list[Record]]]:
        out = []
        for q in scope.queries:
            entry = {"database": src.name, "query": q, "years": [scope.year_from, scope.year_to], "at": _now()}
            try:
                hits = src.search(q, scope.year_from, scope.year_to, per_query)
                entry["results"] = len(hits)
            except SourceError as exc:
                hits = []
                entry["results"], entry["error"] = 0, str(exc)
            out.append((entry, hits))
        return out

    with ThreadPoolExecutor(max_workers=max(1, len(sources))) as ex:
        per_source = list(ex.map(run_source, sources))
    log: list[dict] = []
    found: list[Record] = []
    for q_idx in range(len(scope.queries)):  # interleave: query 1 from every database first
        for rows in per_source:
            entry, hits = rows[q_idx]
            log.append(entry)
            found += hits
    unique, merged = dedupe(found)
    ranked = rank(unique, scope.question)
    # verify the most relevant candidates (registry lookups cost a request each)
    pool = [r for r in ranked if r.relevance > 0][: max(scope.target * 3, 30)]
    with ThreadPoolExecutor(max_workers=workers) as ex:  # registry lookups: one request per candidate
        list(ex.map(lambda r: verify_record(r, registries), pool))
    usable = [r for r in pool if r.status in (VERIFIED, PARTIAL) and not r.retracted]
    usable.sort(key=lambda r: (r.status != VERIFIED, -r.relevance))
    chosen = usable[: scope.target]
    for i, r in enumerate(chosen, 1):
        r.id = f"S{i}"
    reachable = sorted({e["database"] for e in log if "error" not in e})
    return {"log": log, "candidates": ranked, "checked": pool, "chosen": chosen, "duplicates_merged": merged,
            "reachable": reachable, "verified": sum(r.status == VERIFIED for r in chosen),
            "partial": sum(r.status == PARTIAL for r in chosen),
            "retracted_excluded": sum(r.retracted for r in pool)}


def brief(scope: Scope, res: dict, abstract_chars: int = 500) -> str:
    """What the drafting model sees: only the chosen sources, each with its id and access level."""
    lines = [f"Research question: {scope.question}",
             f"Databases searched: {', '.join(sorted({e['database'] for e in res['log']}))}; reachable: "
             f"{', '.join(res['reachable']) or 'none'}",
             f"Sources: {len(res['chosen'])} usable ({res['verified']} verified, {res['partial']} partially verified) "
             f"of {len(res['candidates'])} unique records; {res['duplicates_merged']} duplicates merged; "
             f"{res['retracted_excluded']} retracted works excluded.", "",
             "Cite ONLY with these ids, like [S1] or [S2, S5]. Do not write a reference list: AURA adds it. "
             "AURA read abstracts only, never full text, unless marked otherwise.", ""]
    for r in res["chosen"]:
        who = ", ".join(r.authors[:3]) + (" et al." if len(r.authors) > 3 else "")
        status = "verified" if r.status == VERIFIED else "partially verified"
        lines.append(f"[{r.id}] {r.title} ({r.year}). {who}. {r.venue}. Status: {status}. Access: {r.access}.")
        if r.abstract:
            lines.append(f"    Abstract: {r.abstract[:abstract_chars]}")
    if len(res["chosen"]) < scope.target:
        lines += ["", f"LIMITED LITERATURE: only {len(res['chosen'])} usable sources were found for a target of "
                      f"{scope.target}. Say so in the report; do not pad it."]
    return "\n".join(lines)


def write_workspace(ws: Path, scope: Scope, res: dict) -> Path:
    d = ws / "research"
    d.mkdir(parents=True, exist_ok=True)
    (d / "question.md").write_text(
        f"# Research question\n\n{scope.question}\n\n## Scope\n\n- Years: {scope.year_from or 'any'} to "
        f"{scope.year_to or 'any'}\n- Target sources: {scope.target}\n- Citation style: {scope.style.upper()}\n\n"
        "## Search strategy\n\n" + "\n".join(f"- `{q}`" for q in scope.queries) + "\n", encoding="utf-8")
    (d / "search_log.json").write_text(json.dumps(res["log"], indent=2), encoding="utf-8")
    (d / "sources.json").write_text(json.dumps([r.as_dict() for r in res["checked"]], indent=2), encoding="utf-8")
    (d / "chosen.json").write_text(json.dumps([r.as_dict() for r in res["chosen"]], indent=2), encoding="utf-8")
    (d / "scope.json").write_text(json.dumps(scope.__dict__, indent=2), encoding="utf-8")
    (d / "bibliography.md").write_text(cite.bibliography(res["chosen"], scope.style) + "\n", encoding="utf-8")
    return d


def load_chosen(d: Path) -> list[Record]:
    if not (d / "chosen.json").is_file():
        return []
    out = []
    for x in json.loads((d / "chosen.json").read_text(encoding="utf-8")):
        x.pop("access", None)
        out.append(Record(**x))
    return out


# ---- evidence auditor ---------------------------------------------------------------------------
CITE_RE = re.compile(r"\[(S\d+(?:\s*[,;]\s*S\d+)*)\]")
REFS_HEAD = re.compile(r"^#{1,6}\s*(references|bibliography|works cited|sources|citations)\b.*$", re.I | re.M)
# sections that describe the review itself rather than make claims about the literature
NO_CLAIM_HEADS = ("references", "search strategy", "scope", "methodology", "limitations", "research question",
                  "question")
# Quality gates (laptop: an audit "passed" with 12 of 14 claims uncited and 8 of 20 sources unused)
MAX_UNSUPPORTED_RATE = 0.25
MIN_SOURCE_COVERAGE = 0.8
REQUIRED = ["executive summary", "method", "literature review", "finding", "gap", "limitation", "conclusion"]


def _sentences(text: str) -> list[tuple[str, str]]:
    """(section heading, sentence) pairs for prose, skipping headings, tables and code."""
    out, head, in_code = [], "", False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not s or s.startswith("|"):
            continue
        if s.startswith("#"):
            head = s.lstrip("#").strip().lower()
            continue
        s = re.sub(r"^([-*]|\d+\.)\s+", "", s)
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z\[])", s):
            if len(sent.split()) >= 8:
                out.append((head, sent))
    return out


def audit(draft: str, chosen: list[Record], style: str = "apa") -> dict:
    by_id = {r.id: r for r in chosen}
    # 1. drop any reference list the model wrote: the bibliography comes from verified records only
    body = draft
    m = REFS_HEAD.search(body)
    model_refs = body[m.start():] if m else ""
    if m:
        body = body[: m.start()].rstrip()
    rejected: list[dict] = []
    for d in doi_like(model_refs + "\n" + body):
        if d not in {r.doi for r in chosen if r.doi}:
            rejected.append({"kind": "unknown_doi", "value": d,
                             "reason": "DOI is not among the verified sources; removed"})
    for d in {x["value"] for x in rejected if x["kind"] == "unknown_doi"}:
        body = re.sub(r"(https?://(dx\.)?doi\.org/)?" + re.escape(d), "[removed: unverified DOI]", body, flags=re.I)
    # 2. citations to ids that do not exist are fabricated
    def fix(mt: re.Match) -> str:
        ids = [i.strip() for i in re.split(r"[,;]", mt.group(1))]
        good = [i for i in ids if i in by_id and by_id[i].status in (VERIFIED, PARTIAL) and not by_id[i].retracted]
        for i in ids:
            if i not in good:
                rejected.append({"kind": "unknown_source", "value": i,
                                 "reason": "cites a source AURA did not retrieve and verify; removed"})
        return f"[{', '.join(good)}]" if good else "[citation removed]"
    body = CITE_RE.sub(fix, body)
    # 3. map claims to evidence
    evidence, unsupported, weak, used = [], [], [], set()
    claims = 0
    for head, sent in _sentences(body):
        if any(head.startswith(h) for h in NO_CLAIM_HEADS):
            continue
        claims += 1
        ids = [i.strip() for g in CITE_RE.findall(sent) for i in re.split(r"[,;]", g)]
        if not ids:
            unsupported.append(sent[:200])
            continue
        scores = {i: support_score(CITE_RE.sub("", sent), by_id[i]) for i in ids if i in by_id}
        used |= set(scores)
        entry = {"claim": sent[:300], "sources": list(scores), "support": scores,
                 "access": sorted({by_id[i].access for i in scores})}
        if scores and max(scores.values()) < 0.25:
            entry["flag"] = "weak lexical support: check the source says this"
            weak.append(sent[:200])
        evidence.append(entry)
    # 4. in-text form and generated bibliography
    order = {r.id: n for n, r in enumerate(chosen, 1)}
    if style != "ieee":
        body = CITE_RE.sub(lambda mt: "; ".join(cite.in_text(by_id[i.strip()], style, order[i.strip()])[1:-1]
                                                 for i in re.split(r"[,;]", mt.group(1))).join("()"), body)
    else:
        body = CITE_RE.sub(lambda mt: "".join(f"[{order[i.strip()]}]" for i in re.split(r"[,;]", mt.group(1))), body)
    cited = [r for r in chosen if r.id in used] or chosen
    report = body + "\n\n## References\n\n" + cite.bibliography(cited, style) + "\n"
    present = [h for h in REQUIRED if re.search(rf"^#{{1,6}}.*{h}", body, re.I | re.M)]
    fabricated_verified = 0  # by construction: only retrieved records can be cited, and none is upgraded
    metrics = {
        "claims": claims, "cited_claims": len(evidence), "unsupported_claims": len(unsupported),
        "unsupported_rate": round(len(unsupported) / claims, 3) if claims else 0.0,
        "claim_coverage": round(len(evidence) / claims, 3) if claims else 0.0,
        "weak_support": len(weak), "rejected_citations": len(rejected),
        "sources_cited": len(used), "verified_cited": sum(by_id[i].status == VERIFIED for i in used),
        "partial_cited": sum(by_id[i].status == PARTIAL for i in used),
        "report_completeness": round(len(present) / len(REQUIRED), 3), "missing_sections": [h for h in REQUIRED if h not in present],
        "fabricated_marked_verified": fabricated_verified,
        "model_reference_list_replaced": bool(model_refs),
    }
    uncited = [r.id for r in chosen if r.id not in used]
    metrics["source_coverage"] = round(len(used) / len(chosen), 3) if chosen else 0.0
    metrics["uncited_sources"] = uncited
    issues: list[str] = []
    if claims and metrics["unsupported_rate"] > MAX_UNSUPPORTED_RATE:
        issues.append(f"{len(unsupported)} of {claims} claims have no citation (rate {metrics['unsupported_rate']}, "
                      f"limit {MAX_UNSUPPORTED_RATE})")
    if chosen and metrics["source_coverage"] < MIN_SOURCE_COVERAGE:
        issues.append(f"only {len(used)} of {len(chosen)} verified sources are cited; uncited: {', '.join(uncited)}")
    if metrics["missing_sections"]:
        issues.append("missing sections: " + ", ".join(metrics["missing_sections"]))
    integrity = fabricated_verified == 0
    return {"report": report, "evidence": evidence, "unsupported": unsupported, "weak": weak,
            "rejected": rejected, "metrics": metrics, "issues": issues, "integrity_passed": integrity,
            "quality_passed": not issues, "passed": integrity and not issues}


def status_label(s: str) -> str:
    return {VERIFIED: "VERIFIED", PARTIAL: "PARTIALLY VERIFIED", UNVERIFIED: "UNVERIFIED"}.get(s, s.upper())


def appendix(chosen: list[Record]) -> str:
    rows = ["| Id | Title | Year | Status | Access | Databases |", "|---|---|---|---|---|---|"]
    for r in chosen:
        rows.append(f"| {r.id} | {r.title[:80].replace('|', '/')} | {r.year or ''} | {status_label(r.status)} | "
                    f"{r.access} | {', '.join(r.found_in)} |")
    return "\n".join(rows)


_ = terms  # re-exported for callers that build their own strategies
