"""Learn a skill by watching you (acceptance test 3).

1. Start recording. AURA only observes actions that already went through its own permission
   system: tool runs you asked for or approved (files, terminal, web reads, connector actions),
   outside missions, that succeeded. Nothing else on your PC is watched: no keylogging, no
   screen capture.
2. Stop. AURA turns the runs into an ordered workflow and asks about every value that looks
   specific to this one time (a path, URL, date, number, email address, repository...):
   keep it fixed, or make it a parameter you fill in on each run?
3. Test. Each step is checked without running anything: the tool exists, its arguments are
   valid with sample values, the agent may use it, and what the approval broker would decide.
4. Save. The skill is stored with its parameters; running it starts a normal mission, so every
   approval still applies."""
from __future__ import annotations

import re
from pathlib import Path, PurePath
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from backend.memory.store import Database, new_id, now_iso

SKIP_TOOLS = {"mission.checkpoint"}
SPECIFIC = [
    ("url", re.compile(r"^https?://\S+$")),
    ("email", re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)),
    ("date", re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")),
    ("path", re.compile(r"[\\/]|\.\w{1,5}$")),
    ("repo", re.compile(r"^[\w.-]+/[\w.-]+$")),
    ("number", re.compile(r"^\d+$")),
]
SAMPLE = {"url": "https://example.org", "email": "someone@example.org", "date": "2026-01-01", "path": "notes.md",
          "repo": "owner/repo", "number": "1", "text": "sample"}


class RecordingIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)


class Answer(BaseModel):
    question_id: str
    choice: str = Field(pattern=r"^(fixed|param)$")
    param: str | None = Field(None, pattern=r"^[a-z_][a-z0-9_]{0,30}$")


class TestIn(BaseModel):
    answers: list[Answer] = Field(default_factory=list)


class SaveIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    description: str = Field("", max_length=500)
    answers: list[Answer] = Field(default_factory=list)


def _kind(value: str) -> str | None:
    for kind, rx in SPECIFIC:
        if rx.search(value):
            return kind
    return None


def _suggest(key: str, kind: str) -> str:
    base = re.sub(r"[^a-z0-9_]", "_", key.lower()).strip("_") or kind
    return base if re.fullmatch(r"[a-z_][a-z0-9_]{0,30}", base) else kind


class SkillRecorder:
    def __init__(self, db: Database, forge, tools, registry, broker) -> None:
        self.db, self.forge, self.tools, self.registry, self.broker = db, forge, tools, registry, broker

    def active(self) -> dict | None:
        return self.db._one("SELECT * FROM skill_recordings WHERE status = 'recording' ORDER BY started_at DESC")

    def get(self, rid: str) -> dict:
        r = self.db._one("SELECT * FROM skill_recordings WHERE id = ?", (rid,))
        if not r:
            raise ValueError("recording not found")
        return r

    def start(self, body: RecordingIn) -> dict:
        if self.active():
            raise ValueError("a recording is already running: stop it first")
        row = {"id": new_id("rec"), "name": body.name, "status": "recording", "started_at": now_iso(),
               "stopped_at": None, "skill_id": None, "first_run": self._last_rowid(), "last_run": None}
        self.db._insert("skill_recordings", row)
        self.db.log_activity("skill.recording", f"Recording a skill: {body.name}",
                             detail={"recording_id": row["id"]})
        return row

    def stop(self, rid: str) -> dict:
        r = self.get(rid)
        if r["status"] != "recording":
            raise ValueError("this recording is not running")
        self.db._update("skill_recordings", rid, {"status": "stopped", "stopped_at": now_iso(),
                                                  "last_run": self._last_rowid()})
        return self.draft(rid)

    def _last_rowid(self) -> int:
        return self.db._one("SELECT COALESCE(MAX(rowid), 0) AS n FROM tool_runs")["n"]

    def discard(self, rid: str) -> dict:
        self.get(rid)
        self.db._update("skill_recordings", rid, {"status": "discarded", "stopped_at": now_iso()})
        return {"discarded": rid}

    def _runs(self, r: dict) -> list[dict]:
        end = r["last_run"] if r["last_run"] is not None else self._last_rowid()
        return self.db._all("SELECT * FROM tool_runs WHERE rowid > ? AND rowid <= ? AND ok = 1 AND "
                            "mission_id IS NULL ORDER BY rowid", (r["first_run"], end))

    def draft(self, rid: str) -> dict[str, Any]:
        r = self.get(rid)
        steps, questions = [], []
        for run in self._runs(r):
            if run["tool"] in SKIP_TOOLS:
                continue
            idx = len(steps) + 1
            args = {k: v for k, v in (run["arguments"] or {}).items() if k not in ("mission_id",)}
            if isinstance(args.get("path"), str) and not Path(args["path"]).is_absolute() and self.tools is not None:
                # replays run inside a mission folder, so pin the folder you actually used
                args["path"] = str(self.tools.settings.documents_dir / args["path"])
            steps.append({"idx": idx, "tool": run["tool"], "agent_id": run["agent_id"], "arguments": args,
                          "title": f"{run['tool']}: " + ", ".join(f"{k}={str(v)[:40]}" for k, v in args.items())[:120]})
            for key, val in args.items():
                if not isinstance(val, str) or not val.strip():
                    continue
                if key == "path" or re.search(r"[\\/]", val) and not val.startswith(("http://", "https://")):
                    val = PurePath(val).name or val  # ask about the file name, keep the folder
                    kind = _kind(val) if _kind(val) in ("date", "number") else "path"
                else:
                    kind = _kind(val) or ("text" if key in ("body", "subject", "content", "query", "command",
                                                            "title") else None)
                if kind:
                    questions.append({"id": f"s{idx}.{key}", "step": idx, "argument": key, "value": val[:200],
                                      "kind": kind, "suggested_param": _suggest(key, kind),
                                      "question": f"Step {idx} used {key} = \"{val[:80]}\". Keep it the same every "
                                                  f"time, or ask for a new {kind} on each run?"})
        problems = [] if steps else ["No actions were recorded. While recording, do the task through AURA (chat, "
                                     "Tools or Integrations) so the actions pass its permission checks."]
        return {"recording": r, "steps": steps, "questions": questions, "problems": problems}

    def _build(self, rid: str, answers: list[Answer]) -> tuple[dict, list[str], dict[str, str]]:
        d = self.draft(rid)
        by_id = {a.question_id: a for a in answers}
        unanswered = [q["id"] for q in d["questions"] if q["id"] not in by_id]
        if unanswered:
            raise ValueError("answer every question first: " + ", ".join(unanswered))
        params: dict[str, str] = {}
        steps = []
        for s in d["steps"]:
            args = dict(s["arguments"])
            for q in (q for q in d["questions"] if q["step"] == s["idx"]):
                a = by_id[q["id"]]
                if a.choice == "param":
                    name = a.param or q["suggested_param"]
                    params.setdefault(name, q["kind"])
                    args[q["argument"]] = args[q["argument"]].replace(q["value"], "{" + name + "}") \
                        if len(q["value"]) < 200 else "{" + name + "}"
            steps.append({"title": s["title"], "agent_id": s["agent_id"], "kind": "tool", "tool": s["tool"],
                          "arguments": args, "instructions": "Learned from your demonstration."})
        return {"title": d["recording"]["name"], "steps": steps, "planner": "learned"}, list(params), params

    def test(self, rid: str, answers: list[Answer]) -> dict[str, Any]:
        """Dry run: nothing executes, no approval is created."""
        from backend.tools.runtime import EXECUTORS
        plan, names, kinds = self._build(rid, answers)
        sample = {n: SAMPLE.get(kinds[n], "sample") for n in names}
        report, ok = [], bool(plan["steps"])
        for i, st in enumerate(plan["steps"], 1):
            line: dict[str, Any] = {"step": i, "tool": st["tool"], "agent_id": st["agent_id"]}
            filled = {k: (v.format(**sample) if isinstance(v, str) and "{" in v else v)
                      for k, v in st["arguments"].items()}
            if st["tool"] not in EXECUTORS:
                line.update(ok=False, detail="AURA cannot execute this tool")
            else:
                try:
                    EXECUTORS[st["tool"]][0](**filled)
                    ev = self.broker.evaluate(self.registry.get(st["agent_id"]), st["tool"])
                    line.update(ok=ev.decision != "denied", decision=ev.decision, detail=ev.reason)
                except (ValidationError, KeyError, ValueError) as exc:
                    line.update(ok=False, detail=f"arguments do not validate: {str(exc)[:160]}")
            ok = ok and line["ok"]
            report.append(line)
        return {"ok": ok, "parameters": names, "steps": report, "plan": plan}

    def save(self, rid: str, body: SaveIn) -> dict:
        r = self.get(rid)
        if r["status"] != "stopped":
            raise ValueError("stop the recording before saving (status: " + r["status"] + ")")
        t = self.test(rid, body.answers)
        if not t["ok"]:
            raise ValueError("the workflow did not pass its test: " +
                             "; ".join(f"step {s['step']}: {s['detail']}" for s in t["steps"] if not s["ok"]))
        template = body.name + (" (" + ", ".join("{" + p + "}" for p in t["parameters"]) + ")" if t["parameters"] else "")
        sk = self.forge.create_from_plan(name=body.name, description=body.description or "Learned from a demonstration",
                                         kind="automate", template=template, plan=t["plan"])
        self.db._update("skill_recordings", rid, {"status": "saved", "skill_id": sk["id"]})
        return sk
