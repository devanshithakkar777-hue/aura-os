from __future__ import annotations

from pathlib import Path

from backend.creation.engine import check_formula
from backend.tools.runtime import run_tool

DOC = """# Budget memo

## Summary
We plan a small launch budget for FinAura with three clear lines of spending this quarter.

## Costs
| Item | Amount |
|---|---|
| Hosting | 1200 |

## Next steps
- Approve the budget
- Book the venue
"""

SHEET = """## Budget
| Item | Amount |
|---|---|
| Hosting | 1200 |
| Ads | 3000 |
| Total | =SUM(B2:B3) |

## Broken
| Item | Amount |
|---|---|
| A | 5 |
| Bad | =SUMM(B2) |
| Out | =B9 |
| Text | =SUM(A2:A3) |
"""

SLIDES = """# FinAura pitch

## Problem
- Students cannot track money
> Say this slowly

## Solution
- One app that explains every rupee

## Empty slide
"""


def _mission_with(container, text):
    from backend.missions.models import MissionIn
    plan = {"title": "Make a file", "steps": [{"title": "Draft it", "agent_id": "executive", "kind": "draft"}]}
    m = container.missions.create(MissionIn(objective="Make a file please", require_checkpoint_approval=False),
                                  plan_override=plan)
    container.missions.wait(m["id"])  # the fake draft runs first; then put the test draft in its place
    container.db._update("mission_steps", m["steps"][0]["id"], {"output": text, "status": "done"})
    return m, container.tools.context("executive", mission_id=m["id"])


def test_doc_create_and_qa(container):
    from docx import Document
    m, ctx = _mission_with(container, DOC)
    r = run_tool("doc.create", {"from_step": 1, "name": "Budget memo"}, ctx)
    assert r.ok, r.output
    p = Path(m["workspace_dir"]) / r.data["path"]
    d = Document(p)
    assert d.paragraphs[0].text == "Budget memo" and len(d.tables) == 1
    r2 = run_tool("doc.create", {"from_step": 1, "name": "Budget memo"}, ctx)
    assert r2.data["path"].endswith("Budget memo (2).docx")  # never overwrites
    m2, ctx2 = _mission_with(container, "# T\n\n## Empty\n\n## Body\nTODO write this")
    bad = run_tool("doc.create", {"from_step": 1}, ctx2)
    assert not bad.ok and any("Empty" in i for i in bad.data["issues"]) and any("TODO" in i for i in bad.data["issues"])


def test_sheet_formulas_checked(container):
    from openpyxl import load_workbook
    m, ctx = _mission_with(container, SHEET)
    r = run_tool("sheet.create", {"from_step": 1, "name": "budget"}, ctx)
    wb = load_workbook(Path(m["workspace_dir"]) / r.data["path"])
    assert wb.sheetnames == ["Budget", "Broken"] and wb["Budget"]["B4"].value == "=SUM(B2:B3)"
    assert wb["Budget"]["B2"].value == 1200
    issues = " | ".join(r.data["issues"])
    assert not r.ok and "unknown function SUMM" in issues and "outside the table" in issues
    assert "includes text cells" in issues and "Budget!" not in issues


def test_check_formula_unit():
    cells = {"A1": "x", "B1": 1, "B2": 2}
    assert check_formula("=SUM(B1:B2)", cells, 2, 2) == []
    assert check_formula("=ROUND(B1,(2)", cells, 2, 2) == ["brackets do not balance"]


def test_slides_create_and_qa(container):
    from pptx import Presentation
    m, ctx = _mission_with(container, SLIDES)
    r = run_tool("slides.create", {"from_step": 1, "name": "pitch"}, ctx)
    prs = Presentation(Path(m["workspace_dir"]) / r.data["path"])
    assert len(prs.slides) == 4  # title + 3
    assert prs.slides[1].notes_slide.notes_text_frame.text == "Say this slowly"
    assert not r.ok and any("Empty slide" in i for i in r.data["issues"])


def test_mission_asking_for_slides_makes_a_checked_deck(settings):
    from backend.api.deps import build_container
    from backend.config.secrets import SecretStore
    from backend.missions.models import MissionIn
    from backend.models.base import ModelResponse

    class DeckRouter:
        def chat(self, system, messages):
            if "You plan missions" in system:
                return ModelResponse(text="no plan", provider="fake", model="m")
            return ModelResponse(text="# FinAura\n\n## Problem\n- Students lose track of money\n\n## Fix\n"
                                      "- One app explains every rupee\n- Free for students", provider="fake", model="m")

        def status(self):
            return {"active": "fake"}

    ct = build_container(settings, router=DeckRouter(), secrets=SecretStore(settings.profile_id, use_keyring=False),
                         threaded_missions=False)
    m = ct.missions.create(MissionIn(objective="Create a 2 slide PowerPoint presentation pitching FinAura",
                                     require_checkpoint_approval=False))
    tool_steps = [s for s in m["steps"] if s["kind"] == "tool"]
    assert len(tool_steps) == 1 and "PowerPoint" in tool_steps[0]["title"]
    assert tool_steps[0]["status"] == "done", tool_steps[0]["error"]
    f1 = next(c for c in m["receipt"]["criteria"] if c["id"] == "f1")
    assert f1["passed"]
    assert list((Path(m["workspace_dir"]) / "deliverables").glob("*.pptx"))
