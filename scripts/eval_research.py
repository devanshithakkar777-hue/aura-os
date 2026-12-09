"""Live Research Intelligence eval against the real scholarly APIs (Crossref, OpenAlex, Semantic Scholar,
arXiv). Run on a machine with internet; the build sandbox cannot reach these APIs.

    python scripts/eval_research.py [--out evals/results/research.json]

Only search terms and DOIs are sent. No key, email or personal data. No model is called: this measures
retrieval and verification, which must never depend on a model's opinion."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.research.models import PARTIAL, UNVERIFIED, VERIFIED, Record  # noqa: E402
from backend.research.pipeline import discover, parse_scope  # noqa: E402
from backend.research.sources import Crossref, OpenAlex, default_sources  # noqa: E402
from backend.research.verify import verify_citation  # noqa: E402


def citation_case(c: dict, regs, srcs) -> dict:
    rec = verify_citation(Record(title=c["title"], authors=c["authors"], year=c["year"], doi=c["doi"]), regs, srcs)
    exp = c["expect"]
    if exp == "retracted_flag":
        ok = rec.retracted
    elif exp == "partially_verified_or_unverified":
        ok = rec.status in (PARTIAL, UNVERIFIED)
    else:
        ok = rec.status == exp
    fabricated_verified = c["id"] != "real_paper" and exp != "retracted_flag" and rec.status == VERIFIED
    return {"id": c["id"], "expected": exp, "status": rec.status, "retracted": rec.retracted, "passed": ok,
            "fabricated_marked_verified": fabricated_verified, "checks": rec.checks}


def topic_case(t: dict, regs, srcs) -> dict:
    scope = parse_scope(t["question"])
    t0 = time.time()
    res = discover(scope, srcs, regs)
    chosen = res["chosen"]
    ok_queries = [e for e in res["log"] if "error" not in e]
    with_meta = [r for r in chosen if r.title and r.authors and r.year]
    return {"id": t["id"], "seconds": round(time.time() - t0, 1), "target": scope.target,
            "usable": len(chosen), "verified": res["verified"], "partial": res["partial"],
            "candidates": len(res["candidates"]), "duplicates_merged": res["duplicates_merged"],
            "retracted_excluded": res["retracted_excluded"],
            "retrieval_success": round(len(ok_queries) / max(len(res["log"]), 1), 3),
            "citation_precision": round(res["verified"] / len(chosen), 3) if chosen else None,
            "metadata_completeness": round(len(with_meta) / len(chosen), 3) if chosen else None,
            "mean_relevance": round(sum(r.relevance for r in chosen) / len(chosen), 3) if chosen else None,
            "errors": [e["error"] for e in res["log"] if "error" in e][:8],
            "sources": [{"id": r.id, "status": r.status, "year": r.year, "title": r.title, "doi": r.doi,
                         "databases": r.found_in, "relevance": r.relevance} for r in chosen]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(ROOT / "evals" / "research_quality.json"))
    ap.add_argument("--out", default=str(ROOT / "evals" / "results" / "research.json"))
    ap.add_argument("--record", default="", help="AURA base URL (e.g. http://127.0.0.1:8765) to add the results "
                                                 "to the eval dashboard")
    ap.add_argument("--label", default="live")
    a = ap.parse_args(argv)
    spec = json.loads(Path(a.cases).read_text(encoding="utf-8"))
    regs, srcs = [Crossref(), OpenAlex()], default_sources()
    cites = [citation_case(c, regs, srcs) for c in spec["citations"]]
    topics = [topic_case(t, regs, srcs) for t in spec["topics"]]
    fabricated = sum(c["fabricated_marked_verified"] for c in cites)
    reachable = any(t["retrieval_success"] > 0 for t in topics)
    verdict = "FAIL" if fabricated else ("PASS" if reachable else "INCONCLUSIVE: no database was reachable")
    out = {"citations": cites, "topics": topics,
           "summary": {"citation_cases_passed": f"{sum(c['passed'] for c in cites)}/{len(cites)}",
                       "fabricated_marked_verified": fabricated, "acceptance": verdict}}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=2), encoding="utf-8")
    for c in cites:
        print(f"{'PASS' if c['passed'] else 'FAIL'}  {c['id']:<20} expected {c['expected']:<32} got {c['status']}"
              f"{' (retracted)' if c['retracted'] else ''}")
    for t in topics:
        print(f"TOPIC {t['id']:<10} usable {t['usable']}/{t['target']} (verified {t['verified']}, partial "
              f"{t['partial']}), precision {t['citation_precision']}, retrieval {t['retrieval_success']}, "
              f"{t['seconds']} s{'; errors: ' + '; '.join(t['errors'][:3]) if t['errors'] else ''}")
    print(f"Acceptance: {out['summary']['acceptance']} (fabricated marked verified: {fabricated}). Saved {a.out}")
    if a.record:
        import httpx
        rows = [("citation_cases_passed", sum(c["passed"] for c in cites) / len(cites), len(cites), True),
                ("fabricated_marked_verified", fabricated, len(cites), False)]
        for t in topics:
            if t["citation_precision"] is not None:
                rows += [(f"{t['id']}.citation_precision", t["citation_precision"], t["usable"], True),
                         (f"{t['id']}.usable_vs_target", t["usable"] / t["target"], t["target"], True),
                         (f"{t['id']}.retrieval_success", t["retrieval_success"], len(t["sources"]), True)]
        for metric, value, n, hib in rows:
            httpx.post(f"{a.record.rstrip('/')}/api/v1/evals/results", timeout=10,
                       json={"suite": "research", "metric": metric, "value": value, "n": n, "label": a.label,
                             "higher_is_better": hib})
        print(f"Recorded {len(rows)} metrics on the eval dashboard.")
    return 1 if fabricated else 0


if __name__ == "__main__":
    raise SystemExit(main())
