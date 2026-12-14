"""Rule-based fit engine, ported from Samarthya apps/api/app/services/fit.py (commit 0fb06f0).

Four separate answers per role, never combined into one score:
  eligibility   does the student meet the listed entry route?
  compatibility how closely do the role and the student's interests and skills match?
  readiness     how much preparation is left, counted by requirement tier?
  opportunity   which employers have a careers page for this role? (links only, no live openings)
Each answer carries plain reasons so the student can see why.

Reads published Items only (workflow.published_only). Item data used:
  role:          title, level, sector_slug, requirements [{id, label, tier, type, skill_slug?}],
                 degrees [qualification slug], hiring [{company_slug, careers_url, last_verified}]
  qualification: degree, specialization?, sectors [{sector_slug, strength, reason}]
  sector, company: name
"""
from __future__ import annotations

from datetime import date

from backend.samarthya.workflow import TIERS, Item, provenance, published_only

ORDER = {"eligible": 0, "open": 1, "unknown": 2, "not_listed": 3,
         "strong": 0, "partial": 1, "low": 3,
         "close": 0, "some_preparation": 1, "substantial_preparation": 2, "no_requirements_listed": 2}
SORTS = ("eligibility", "compatibility", "readiness", "opportunity")


def _deg_name(q: Item) -> str:
    return q.data["degree"] + (f" ({q.data['specialization']})" if q.data.get("specialization") else "")


def _eligibility(role: Item, qual: Item | None, by: dict) -> dict:
    listed = [by[("qualification", s)] for s in role.data.get("degrees") or [] if ("qualification", s) in by]
    names = [_deg_name(q) for q in listed]
    if not listed:
        return {"label": "open", "reasons": ["No specific degree is listed for this role."], "listed_degrees": []}
    if qual is None:
        return {"label": "unknown", "reasons": ["Add your degree to see whether it is a listed route."], "listed_degrees": names}
    if any(q.slug == qual.slug for q in listed):
        return {"label": "eligible", "reasons": [f"{qual.data['degree']} is a listed entry route."], "listed_degrees": names}
    return {"label": "not_listed",
            "reasons": ["Your degree is not among the routes listed for this role. "
                        "Other routes may exist; check the employer's own requirements."],
            "listed_degrees": names}


def _compatibility(role: Item, sector_name: str, interests: set[str], skills: set[str], qs: dict | None,
                   qual: Item | None) -> dict:
    reasons: list[str] = []
    signals = 0
    if not interests and not skills and qual is None:
        return {"label": "unknown", "reasons": ["Add your degree, interests or skills to see how well this matches."]}
    if role.data.get("sector_slug") in interests:
        signals += 2
        reasons.append(f"You are interested in {sector_name}.")
    matched = [r.get("skill_name") or r["label"] for r in role.data.get("requirements") or []
               if r.get("type") == "skill" and r.get("skill_slug") in skills]
    if matched:
        signals += 1
        reasons.append("You report skills this role asks for: " + ", ".join(sorted(set(matched))) + ".")
    if qs is not None and int(qs.get("strength", 0)) >= 2:
        signals += 1
        reasons.append(qs.get("reason", ""))
    if signals >= 3:
        label = "strong"
    elif signals >= 1:
        label = "partial"
    else:
        label = "low"
        reasons.append("Nothing in your profile points to this role yet.")
    return {"label": label, "reasons": reasons}


def _readiness(role: Item, completed: set, skills: set[str]) -> dict:
    tiers: dict[str, dict] = {t: {"done": 0, "total": 0} for t in TIERS}
    outstanding: list[dict] = []
    for r in role.data.get("requirements") or []:
        t = tiers[r["tier"]]
        t["total"] += 1
        covered = r.get("id") in completed or (r.get("skill_slug") is not None and r.get("skill_slug") in skills)
        if covered:
            t["done"] += 1
        elif r["tier"] in ("mandatory", "common_preference"):
            outstanding.append({"id": r.get("id"), "label": r["label"], "tier": r["tier"], "type": r.get("type")})
    core_total = tiers["mandatory"]["total"] + tiers["common_preference"]["total"]
    core_done = tiers["mandatory"]["done"] + tiers["common_preference"]["done"]
    if core_total == 0:
        label, reason = "no_requirements_listed", "No mandatory or commonly expected items are listed yet."
    else:
        ratio = core_done / core_total
        label = "close" if ratio >= 0.8 else "some_preparation" if ratio >= 0.4 else "substantial_preparation"
        reason = f"{core_done} of {core_total} mandatory and commonly expected items are covered."
    return {"label": label, "reasons": [reason], "by_tier": tiers, "outstanding": outstanding[:8]}


def _opportunity(role: Item, by: dict) -> dict:
    pages = [{"company": by[("company", h["company_slug"])].data["name"], "company_slug": h["company_slug"],
              "careers_url": h["careers_url"], "last_verified": h["last_verified"]}
             for h in role.data.get("hiring") or [] if ("company", h.get("company_slug")) in by]
    if not pages:
        return {"label": "none_listed", "reasons": ["No employer careers pages are listed for this role yet."], "hiring_pages": []}
    return {"label": "pages_listed",
            "reasons": [f"{len(pages)} employer careers page(s) listed. We link to them; we do not show live openings."],
            "hiring_pages": pages}


def compute_fit(items: list[Item], qualification_slug: str | None = None, interests: list[str] = (),  # type: ignore[assignment]
                skills: list[str] = (), completed: list = (), sort: str = "eligibility",  # type: ignore[assignment]
                today: date | None = None) -> list[dict]:
    if sort not in SORTS:
        raise ValueError(f"sort must be one of: {', '.join(SORTS)}")
    pub = published_only(items)
    by = {(i.kind, i.slug): i for i in pub}
    qual = by.get(("qualification", qualification_slug)) if qualification_slug else None
    i_set, s_set, done = set(interests), set(skills), set(completed)
    out = []
    for role in (i for i in pub if i.kind == "role"):
        sector = by.get(("sector", role.data.get("sector_slug")))
        if sector is None:  # role in an unpublished sector never appears
            continue
        qs = None
        if qual is not None:
            qs = next((x for x in qual.data.get("sectors") or [] if x.get("sector_slug") == sector.slug), None)
        out.append({
            "role": {"slug": role.slug, "title": role.data["title"], "level": role.data.get("level"),
                     "sector": {"slug": sector.slug, "name": sector.data["name"]}, **provenance(role, today)},
            "eligibility": _eligibility(role, qual, by),
            "compatibility": _compatibility(role, sector.data["name"], i_set, s_set, qs, qual),
            "readiness": _readiness(role, done, s_set),
            "opportunity": _opportunity(role, by),
        })

    def key(item):
        return (ORDER.get(item[sort]["label"], 5), ORDER.get(item["compatibility"]["label"], 5),
                ORDER.get(item["readiness"]["label"], 5), item["role"]["title"])

    out.sort(key=key)
    return out
