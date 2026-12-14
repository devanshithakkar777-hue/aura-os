"""Creation Studio, documents (P2-7): Word, Excel and PowerPoint files from a drafted Markdown step,
each with its own quality check. The model writes Markdown (what it is good at); these tools turn
it into a real file and check the file itself, so a broken formula or an empty slide fails the
mission's check and the repair loop sends it back to the draft step.

  doc.create    Markdown -> .docx. Checks: a title, every section has content, no placeholders.
  sheet.create  Markdown tables (one per sheet, '## Sheet name' above each) -> .xlsx. Cells that
                start with '=' become formulas. Checks every formula: known functions, balanced
                brackets, references inside the sheet, no references to empty or text cells in sums.
  slides.create Markdown ('## ' starts a slide, '- ' bullets, '> ' speaker notes) -> .pptx.
                Checks: every slide has a title and content, at most 6 bullets, no overlong bullet.
Files go into the mission folder (never overwrite: a new name is chosen)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from backend.tools.runtime import ToolContext, ToolError, ToolResult

PLACEHOLDER = re.compile(r"\bTODO\b|\[insert[^\]]*\]|\blorem ipsum\b|\[your [a-z ]+\]|<placeholder>", re.I)


class MakeArgs(BaseModel):
    from_step: int = Field(ge=1, le=30)
    name: str = Field("document", max_length=80)


# ---- helpers -------------------------------------------------------------------------------------
def _source(ctx: ToolContext, step: int) -> tuple[Path, str]:
    if not ctx.mission_id:
        raise ToolError("document tools run inside a mission")
    m = ctx.db._one("SELECT workspace_dir FROM missions WHERE id = ?", (ctx.mission_id,))
    row = ctx.db._one("SELECT output, status FROM mission_steps WHERE mission_id = ? AND idx = ?",
                      (ctx.mission_id, step))
    if not m or not row or row["status"] != "done" or not (row["output"] or "").strip():
        raise ToolError(f"step {step} has no finished output to build from")
    text = re.sub(r"^```(?:markdown|md)?\s*\n|\n```\s*$", "", row["output"].strip())
    return Path(m["workspace_dir"]), text


def _free(ws: Path, name: str, ext: str) -> Path:
    base = re.sub(r"[^\w .-]+", "", name).strip() or "document"
    out = ws / "deliverables"
    out.mkdir(exist_ok=True)
    p, i = out / f"{base}{ext}", 2
    while p.exists():
        p, i = out / f"{base} ({i}){ext}", i + 1
    return p


def _inline(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`", lambda m: next(g for g in m.groups() if g), text).strip()


def _table_rows(block: list[str]) -> list[list[str]]:
    rows = []
    for line in block:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(cells)
    return rows


def _result(path: Path, ws: Path, issues: list[str], summary: str, data: dict) -> ToolResult:
    rel = str(path.relative_to(ws))
    ok = not issues
    text = f"{'PASS' if ok else 'FAIL'} {rel}: {summary}" + ("".join(f"\n- {i}" for i in issues) if issues else "")
    return ToolResult(ok, text, {"path": rel, "issues": issues, **data}, "" if ok else f"{len(issues)} problem(s)")


# ---- Word ----------------------------------------------------------------------------------------
def doc_create(a: MakeArgs, ctx: ToolContext) -> ToolResult:
    from docx import Document
    ws, md = _source(ctx, a.from_step)
    doc = Document()
    lines = md.splitlines()
    i, sections, current, title = 0, [], None, None
    while i < len(lines):
        line = lines[i].rstrip()
        if line.lstrip().startswith("|"):
            block = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                block.append(lines[i])
                i += 1
            rows = _table_rows(block)
            if rows:
                t = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows))
                t.style = "Table Grid"
                for r, row in enumerate(rows):
                    for c, val in enumerate(row):
                        t.cell(r, c).text = _inline(val)
                if current:
                    current["content"] += 1
            continue
        if m := re.match(r"^(#{1,4})\s+(.+)", line):
            level = len(m.group(1))
            if level == 1 and title is None:
                title = _inline(m.group(2))
                doc.add_heading(title, 0)
            else:
                doc.add_heading(_inline(m.group(2)), min(level, 3))
                current = {"heading": _inline(m.group(2)), "content": 0}
                sections.append(current)
        elif m := re.match(r"^\s*[-*]\s+(.+)", line):
            doc.add_paragraph(_inline(m.group(1)), style="List Bullet")
            if current:
                current["content"] += 1
        elif m := re.match(r"^\s*\d+[.)]\s+(.+)", line):
            doc.add_paragraph(_inline(m.group(1)), style="List Number")
            if current:
                current["content"] += 1
        elif line.strip():
            doc.add_paragraph(_inline(line))
            if current:
                current["content"] += 1
        i += 1
    path = _free(ws, a.name, ".docx")
    doc.save(path)
    issues = []
    if not title:
        issues.append("no title (start with '# Title')")
    issues += [f"section '{s['heading']}' is empty" for s in sections if not s["content"]]
    issues += [f"placeholder left in: {p}" for p in sorted({m.group(0) for m in PLACEHOLDER.finditer(md)})]
    back = Document(path)  # QA on the saved file, not the source
    words = sum(len(p.text.split()) for p in back.paragraphs)
    if words < 20:
        issues.append(f"only {words} words")
    return _result(path, ws, issues, f"{len(sections)} sections, {words} words, {len(back.tables)} tables",
                   {"sections": len(sections), "words": words})


# ---- Excel ---------------------------------------------------------------------------------------
FUNCS = {"SUM", "AVERAGE", "MIN", "MAX", "COUNT", "COUNTA", "ROUND", "IF", "AND", "OR", "ABS", "SUMIF",
         "COUNTIF", "AVERAGEIF", "IFERROR", "PRODUCT", "MEDIAN", "TODAY", "NOW", "CONCAT", "TEXT", "LEN",
         "VLOOKUP", "XLOOKUP", "INDEX", "MATCH", "PMT", "FV", "PV", "NPV", "IRR", "SUMPRODUCT", "ROUNDUP",
         "ROUNDDOWN", "UPPER", "LOWER", "LEFT", "RIGHT", "MID", "YEAR", "MONTH", "DAY", "DATE", "NOT", "STDEV"}
REF = re.compile(r"(?<![A-Z_])(\$?[A-Z]{1,3}\$?\d{1,7})(?::(\$?[A-Z]{1,3}\$?\d{1,7}))?(?![A-Z(])")
NUMERIC_AGG = {"SUM", "AVERAGE", "MIN", "MAX", "PRODUCT", "MEDIAN"}


def _num(v: str) -> float | str:
    t = v.replace(",", "").replace("₹", "").replace("$", "").replace("%", "").strip()
    try:
        return float(t) if "." in t else int(t)
    except ValueError:
        return v


def check_formula(f: str, cells: dict[str, Any], max_row: int, max_col: int) -> list[str]:
    from openpyxl.utils import column_index_from_string, get_column_letter
    from openpyxl.utils.cell import coordinate_from_string
    out = []
    body = f[1:]
    if body.count("(") != body.count(")"):
        out.append("brackets do not balance")
    for fn in re.findall(r"([A-Z][A-Z0-9.]*)\s*\(", body.upper()):
        if fn not in FUNCS:
            out.append(f"unknown function {fn}")
    if "#REF" in body.upper():
        out.append("contains #REF")
    for m in REF.finditer(body.upper()):
        a, b = m.group(1).replace("$", ""), (m.group(2) or m.group(1)).replace("$", "")
        ca, ra = coordinate_from_string(a)
        cb, rb = coordinate_from_string(b)
        c1, c2 = sorted((column_index_from_string(ca), column_index_from_string(cb)))
        r1, r2 = sorted((ra, rb))
        if c2 > max_col or r2 > max_row:
            out.append(f"{m.group(0)} points outside the table")
            continue
        refs = [f"{get_column_letter(c)}{r}" for c in range(c1, c2 + 1) for r in range(r1, r2 + 1)]
        empty = [r for r in refs if cells.get(r) in (None, "")]
        if empty and len(refs) == 1:
            out.append(f"{refs[0]} is empty")
        agg = re.search(r"(SUM|AVERAGE|MIN|MAX|PRODUCT|MEDIAN)\s*\(\s*" + re.escape(m.group(0)), body.upper())
        if agg:
            text = [r for r in refs if isinstance(cells.get(r), str) and not str(cells[r]).startswith("=")
                    and cells.get(r) != ""]
            if text:
                out.append(f"{agg.group(1)} over {m.group(0)} includes text cells ({', '.join(text[:3])})")
    return out


def sheet_create(a: MakeArgs, ctx: ToolContext) -> ToolResult:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    ws_dir, md = _source(ctx, a.from_step)
    sheets: list[tuple[str, list[list[str]]]] = []
    name, block = "Sheet1", []
    for line in md.splitlines() + [""]:
        if line.lstrip().startswith("|"):
            block.append(line)
            continue
        if block:
            sheets.append((name, _table_rows(block)))
            block = []
            name = f"Sheet{len(sheets) + 1}"
        if m := re.match(r"^#{1,4}\s+(.+)", line):
            name = re.sub(r"[\[\]:*?/\\]", "", _inline(m.group(1)))[:31] or name
    if not sheets:
        raise ToolError("the draft has no Markdown table to turn into a spreadsheet")
    wb = Workbook()
    wb.remove(wb.active)
    issues, formulas = [], 0
    for sname, rows in sheets:
        sh = wb.create_sheet(sname)
        width = max(len(r) for r in rows)
        cells: dict[str, Any] = {}
        for r, row in enumerate(rows, 1):
            for c, raw in enumerate(row, 1):
                val = _inline(raw)
                v: Any = val if val.startswith("=") or r == 1 else _num(val)
                coord = f"{get_column_letter(c)}{r}"
                cells[coord] = v
                sh[coord] = v
                if r == 1:
                    sh[coord].font = Font(bold=True)
        for coord, v in cells.items():
            if isinstance(v, str) and v.startswith("="):
                formulas += 1
                issues += [f"{sname}!{coord} {v}: {p}" for p in check_formula(v, cells, len(rows), width)]
        for c in range(1, width + 1):
            sh.column_dimensions[get_column_letter(c)].width = min(40, max(10, max(
                len(str(cells.get(f"{get_column_letter(c)}{r}", ""))) for r in range(1, len(rows) + 1)) + 2))
        sh.freeze_panes = "A2"
    path = _free(ws_dir, a.name, ".xlsx")
    wb.save(path)
    from openpyxl import load_workbook
    back = load_workbook(path)  # reopen: the file itself must be valid
    issues += [f"placeholder left in: {p}" for p in sorted({m.group(0) for m in PLACEHOLDER.finditer(md)})]
    return _result(path, ws_dir, issues, f"{len(back.sheetnames)} sheet(s), {formulas} formulas checked",
                   {"sheets": back.sheetnames, "formulas": formulas})


# ---- PowerPoint ----------------------------------------------------------------------------------
MAX_BULLETS, MAX_BULLET_CHARS = 6, 160


def slides_create(a: MakeArgs, ctx: ToolContext) -> ToolResult:
    from pptx import Presentation
    from pptx.util import Pt
    ws, md = _source(ctx, a.from_step)
    deck_title, slides, cur = None, [], None
    for line in md.splitlines():
        if m := re.match(r"^#\s+(.+)", line):
            deck_title = _inline(m.group(1))
        elif m := re.match(r"^#{2,3}\s+(.+)", line):
            cur = {"title": _inline(m.group(1)), "bullets": [], "notes": []}
            slides.append(cur)
        elif cur and (m := re.match(r"^\s*(?:[-*]|\d+[.)])\s+(.+)", line)):
            cur["bullets"].append(_inline(m.group(1)))
        elif cur and (m := re.match(r"^\s*>\s?(.*)", line)):
            cur["notes"].append(m.group(1))
        elif cur and line.strip():
            cur["bullets"].append(_inline(line))
    if not slides:
        raise ToolError("the draft has no slides ('## Slide title' lines)")
    prs = Presentation()
    if deck_title:
        s = prs.slides.add_slide(prs.slide_layouts[0])
        s.shapes.title.text = deck_title
    issues = []
    for n, sd in enumerate(slides, 1):
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = sd["title"]
        tf = s.placeholders[1].text_frame
        for j, b in enumerate(sd["bullets"]):
            p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
            p.text = b
            p.font.size = Pt(20 if len(sd["bullets"]) <= 4 else 16)
        if sd["notes"]:
            s.notes_slide.notes_text_frame.text = "\n".join(sd["notes"])
        if not sd["bullets"]:
            issues.append(f"slide {n} '{sd['title']}' has no content")
        if len(sd["bullets"]) > MAX_BULLETS:
            issues.append(f"slide {n} '{sd['title']}' has {len(sd['bullets'])} bullets (max {MAX_BULLETS})")
        issues += [f"slide {n}: a bullet is {len(b)} characters (max {MAX_BULLET_CHARS})"
                   for b in sd["bullets"] if len(b) > MAX_BULLET_CHARS]
    path = _free(ws, a.name, ".pptx")
    prs.save(path)
    back = Presentation(path)
    issues += [f"placeholder left in: {p}" for p in sorted({m.group(0) for m in PLACEHOLDER.finditer(md)})]
    return _result(path, ws, issues, f"{len(back.slides)} slides", {"slides": len(back.slides)})


def register() -> None:
    from backend.tools.runtime import EXECUTORS
    EXECUTORS.update({"doc.create": (MakeArgs, doc_create), "sheet.create": (MakeArgs, sheet_create),
                      "slides.create": (MakeArgs, slides_create)})
