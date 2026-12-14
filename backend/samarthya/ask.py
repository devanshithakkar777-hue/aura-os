"""Samarthya Ask: strict retrieval-only answers from PUBLISHED, sourced content.

Ported from Samarthya apps/api/app/services/ask.py (commit 0fb06f0). Behaviour kept exactly:

* every sentence returned is copied from a published, sourced field, with its citation
  (page, source, last-verified date, stale flag);
* if nothing covers the question well enough the answer is the plain refusal
  "I do not have a sourced answer to that yet.";
* predictions, guarantees and salary questions are refused;
* no language model is used. If one is added later it may only rephrase these passages and must
  pass tests/samarthya/eval_ask_set.py (the same 50-question eval set Samarthya runs).

The engine reads Items instead of SQLAlchemy rows so it works on whichever store holds the content.
Anything not published (or published without a reviewer or a source) is dropped before retrieval.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from backend.samarthya.workflow import TIERS, Item, provenance, published_only

REFUSAL = "I do not have a sourced answer to that yet."
PREDICTION = ("I can't predict outcomes, promise a job, or estimate salaries. "
              "I can show what a role asks for, which degrees lead to it, and where it is hiring, with sources.")

STOP = set("""a an the and or of to in on for with is are was were be been it its this that these those i me my we our you your
do does did can could should would will how what which who whom when where why about as at by from into than then so if
not no yes any some more most much many very just also after before during get got want need needs require requires
required requirement requirements tell show give please know like become being have has had there their them they""".split())

INTENTS = {
    "degrees": {"degree", "degrees", "study", "qualification", "qualifications", "course", "courses", "background", "stream"},
    "hiring": {"apply", "hiring", "hire", "careers", "openings", "opening", "recruit", "recruits", "work", "employer", "employers"},
    "learn": {"learn", "resource", "resources", "tutorial", "free", "course", "courses", "training"},
    "requirements": {"need", "needs", "require", "requires", "required", "requirement", "requirements", "skill", "skills",
                     "eligibility", "eligible", "qualify", "prepare", "preparation", "ready", "take"},
}
PREDICTIVE = re.compile(r"\b(will i (get|land|be hired|succeed)|guarantee|how much (will|does|do) .*(earn|pay|salary)|salary|ctc|package|"
                        r"chances? of|probability|am i good enough|predict)\b", re.I)
PATHS = {"role": "/roles/{}", "sector": "/explore/{}", "skill": "/skills/{}", "company": "/companies/{}", "news": "/briefing"}


def stem(w: str) -> str:
    for suf in ("ing", "ers", "er", "ies", "es", "s", "ed"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def tokens(text: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1]


@dataclass
class Passage:
    kind: str
    title: str
    path: str
    text: str
    prov: dict
    slug: str = ""
    extra: dict = field(default_factory=dict)
    tset: set = field(default_factory=set)
    title_set: set = field(default_factory=set)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def build_passages(items: list[Item], today: date | None = None) -> list[Passage]:
    pub = published_only(items)
    by = {(i.kind, i.slug): i for i in pub}
    out: list[Passage] = []
    for r in (i for i in pub if i.kind == "role"):
        d = r.data
        if ("sector", d.get("sector_slug")) not in by:
            continue
        prov = provenance(r, today)
        path = PATHS["role"].format(r.slug)
        body = " ".join(x for x in (d.get("description"), d.get("progression")) if x)
        sector = by[("sector", d["sector_slug"])].data.get("name", "")
        out.append(Passage("role", d["title"], path, body, prov, r.slug, {"job_family": d.get("job_family") or "", "sector": sector}))
        reqs = sorted(d.get("requirements") or [], key=lambda x: x.get("position", 0))
        if reqs:
            lines = {t: [q["label"] for q in reqs if q.get("tier") == t] for t in TIERS}
            out.append(Passage("requirements", d["title"], path, "", prov, r.slug, {"lines": lines}))
        degs = [by[("qualification", s)] for s in d.get("degrees") or [] if ("qualification", s) in by]
        if degs:
            out.append(Passage("degrees", d["title"], path, "", prov, r.slug, {"degrees": [
                q.data["degree"] + (f", {q.data['specialization']}" if q.data.get("specialization") else "") for q in degs]}))
        pages = [(by[("company", h["company_slug"])].data["name"], h["careers_url"], h["last_verified"])
                 for h in d.get("hiring") or [] if ("company", h.get("company_slug")) in by]
        if pages:
            out.append(Passage("hiring", d["title"], path, "", prov, r.slug, {"pages": pages}))
    for i in pub:
        d, prov = i.data, provenance(i, today)
        if i.kind == "sector":
            out.append(Passage("sector", d["name"], PATHS["sector"].format(i.slug), d.get("summary") or "", prov, i.slug))
        elif i.kind == "skill":
            out.append(Passage("skill", d["name"], PATHS["skill"].format(i.slug), d.get("overview") or "", prov, i.slug,
                               {"resources": [(x["title"], x["provider"], x["url"], x.get("price_inr", 0))
                                              for x in d.get("resources") or []]}))
        elif i.kind == "company":
            out.append(Passage("company", d["name"], PATHS["company"].format(i.slug), d.get("summary") or "", prov, i.slug))
        elif i.kind == "news":
            out.append(Passage("news", d["headline"], PATHS["news"], f"{d.get('summary', '')} {d.get('why_it_matters', '')}",
                               prov, i.slug, {"link": d.get("link")}))
    for p in out:
        p.title_set = set(tokens(p.title + " " + p.extra.get("job_family", "")))
        p.tset = set(tokens(p.text)) | p.title_set
        if p.kind == "role":
            p.tset |= set(tokens(p.extra.get("sector", "")))
    return out


def _intent(qtokens: set[str]) -> str | None:
    best, n = None, 0
    for name, words in INTENTS.items():
        hit = len({stem(w) for w in words} & qtokens)
        if hit > n:
            best, n = name, hit
    return best


def _score(p: Passage, q: set[str]) -> float:
    if not q:
        return 0.0
    t = len(q & p.title_set)
    b = len(q & p.tset)
    return 3.0 * t + 1.0 * (b - t)


def _cite(p: Passage) -> dict:
    return {"title": p.title, "path": p.path, "kind": p.kind, "source": p.prov["source"],
            "last_verified": p.prov["last_verified"], "stale": p.prov["stale"]}


def _best_sentences(text: str, q: set[str], n: int = 2) -> str:
    sents = _sentences(text)
    ranked = sorted(sents, key=lambda s: -len(q & set(tokens(s))))
    chosen = [s for s in ranked[:n] if q & set(tokens(s))] or sents[:1]
    return " ".join(s for s in sents if s in chosen)


def answer(items: list[Item], question: str, today: date | None = None) -> dict:
    question = " ".join(question.split())
    if PREDICTIVE.search(question):
        return {"answered": False, "answer": PREDICTION, "citations": [], "reason": "prediction", "mode": "sourced"}
    qt = set(tokens(question))
    if not qt:
        return {"answered": False, "answer": REFUSAL, "citations": [], "reason": "empty", "mode": "sourced"}
    out = _answer(build_passages(items, today), question, qt)
    out["mode"] = "sourced"
    return out


def _answer(passages: list[Passage], question: str, qt: set[str]) -> dict:
    intent = _intent({stem(w) for w in re.findall(r"[a-z0-9]+", question.lower())})
    entities = [p for p in passages if p.kind in ("role", "sector", "skill", "company")]
    scored = sorted(((_score(p, qt), p) for p in entities), key=lambda x: -x[0])
    news = sorted(((_score(p, qt), p) for p in passages if p.kind == "news"), key=lambda x: -x[0])
    top_score, top = scored[0] if scored else (0, None)
    if top is None or top_score < 3 or (len(qt & top.title_set) == 0):
        if news and news[0][0] >= 3 and len(qt & news[0][1].tset) >= 2:
            p = news[0][1]
            return {"answered": True, "answer": _best_sentences(p.text, qt), "citations": [_cite(p)], "reason": "news",
                    "link": p.extra.get("link")}
        return {"answered": False, "answer": REFUSAL, "citations": [], "reason": "no_match"}
    distinct = qt - {stem(w) for ws in INTENTS.values() for w in ws}
    if distinct and len(distinct & top.tset) / len(distinct) < 0.5:
        return {"answered": False, "answer": REFUSAL, "citations": [], "reason": "weak_match"}
    if top.kind == "role" and intent in ("requirements", "degrees", "hiring"):
        sub = next((p for p in passages if p.kind == intent and p.slug == top.slug), None)
        if sub is not None:
            return _compose_role(top, sub, intent)
        return {"answered": False, "answer": f"I do not have sourced {intent.replace('requirements', 'requirement')} "
                                             f"information for {top.title} yet.", "citations": [_cite(top)], "reason": "gap"}
    if top.kind == "skill" and intent == "learn":
        res = top.extra.get("resources", [])
        if res:
            lines = "; ".join(f"{t} ({prov}, {'free' if price == 0 else '₹' + str(price)})" for t, prov, _u, price in res[:4])
            return {"answered": True, "answer": f"Ways to learn {top.title}: {lines}.", "citations": [_cite(top)],
                    "reason": "skill_resources"}
    return {"answered": True, "answer": _best_sentences(top.text, qt), "citations": [_cite(top)], "reason": top.kind}


def _compose_role(role: Passage, sub: Passage, intent: str) -> dict:
    if intent == "requirements":
        parts = [f"{TIERS[t]}: {', '.join(v)}." for t, v in sub.extra["lines"].items() if v]
        text = f"For {role.title}. " + " ".join(parts)
    elif intent == "degrees":
        text = f"Degrees listed as routes into {role.title}: {'; '.join(sub.extra['degrees'])}."
    else:
        text = f"Official hiring pages we have checked for {role.title}: " + "; ".join(
            f"{c} ({u}, checked {d})" for c, u, d in sub.extra["pages"]) + "."
    return {"answered": True, "answer": text, "citations": [_cite(sub)], "reason": f"role_{intent}"}


def normalize_unanswered(question: str) -> str:
    """The identity-free key Samarthya stores for the editors' to-do list (text only, no user)."""
    return " ".join(tokens(question))[:300]
