"""Reference formatting (APA 7, IEEE, Harvard) from verified metadata only. The bibliography is always
generated here from the source records, never written by a model."""
from __future__ import annotations

from backend.research.models import Record

STYLES = ("apa", "ieee", "harvard")


def _split(name: str) -> tuple[str, list[str]]:
    name = name.strip()
    if "," in name:
        fam, given = name.split(",", 1)
        return fam.strip(), given.split()
    parts = name.split()
    return (parts[-1], parts[:-1]) if parts else ("", [])


def _initials(given: list[str], spaced: bool = True) -> str:
    out = []
    for g in given:
        for piece in g.split("-"):
            if piece:
                out.append(piece[0].upper() + ".")
    return (" " if spaced else "").join(out)


def _apa_author(n: str) -> str:
    fam, given = _split(n)
    return f"{fam}, {_initials(given)}".strip().rstrip(",")


def _ieee_author(n: str) -> str:
    fam, given = _split(n)
    return f"{_initials(given)} {fam}".strip()


def _harvard_author(n: str) -> str:
    fam, given = _split(n)
    return f"{fam}, {_initials(given, spaced=False)}".strip().rstrip(",")


def _join(names: list[str], amp: str) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + f", {amp} " + names[-1]


def _link(r: Record) -> str:
    return f"https://doi.org/{r.doi}" if r.doi else r.url


def apa(r: Record) -> str:
    names = [_apa_author(a) for a in r.authors]
    if len(names) > 20:
        names = names[:19] + ["..."] + names[-1:]
        auth = ", ".join(names[:-1]) + " " + names[-1]
    else:
        auth = _join(names, "&")
    year = f"({r.year})" if r.year else "(n.d.)"
    title = r.title.rstrip(".")
    venue = f" *{r.venue}*." if r.venue else ""
    return f"{auth} {year}. {title}.{venue} {_link(r)}".replace("  ", " ").strip()


def ieee(r: Record, n: int) -> str:
    names = [_ieee_author(a) for a in r.authors]
    auth = (names[0] + " et al.") if len(names) > 6 else _join(names, "and")
    venue = f" *{r.venue}*," if r.venue else ""
    doi = f" doi: {r.doi}." if r.doi else (f" [Online]. Available: {r.url}" if r.url else "")
    return f"[{n}] {auth}, \"{r.title.rstrip('.')},\"{venue} {r.year or 'n.d.'}.{doi}".replace("  ", " ")


def harvard(r: Record) -> str:
    names = [_harvard_author(a) for a in r.authors]
    auth = (names[0] + " et al.") if len(names) > 3 else _join(names, "and").replace(", and", " and")
    venue = f" *{r.venue}*." if r.venue else ""
    link = f" Available at: {_link(r)}." if _link(r) else ""
    return f"{auth} ({r.year or 'n.d.'}) '{r.title.rstrip('.')}'.{venue}{link}".replace("  ", " ")


def bibliography(records: list[Record], style: str = "apa") -> str:
    style = style.lower() if style.lower() in STYLES else "apa"
    if style == "ieee":
        return "\n".join(ieee(r, i + 1) for i, r in enumerate(records))
    fmt = apa if style == "apa" else harvard
    return "\n\n".join(fmt(r) for r in sorted(records, key=lambda r: (r.authors[0].split()[-1].lower()
                                                                      if r.authors else r.title.lower())))


def in_text(r: Record, style: str, n: int) -> str:
    if style == "ieee":
        return f"[{n}]"
    fam = [_split(a)[0] for a in r.authors]
    who = fam[0] if len(fam) == 1 else (f"{fam[0]} & {fam[1]}" if len(fam) == 2 and style == "apa" else
                                        f"{fam[0]} and {fam[1]}" if len(fam) == 2 else f"{fam[0] if fam else r.title[:30]} et al.")
    return f"({who}, {r.year or 'n.d.'})"
