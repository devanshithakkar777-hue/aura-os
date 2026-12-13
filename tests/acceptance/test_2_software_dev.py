"""Acceptance test 2: inspect a repository, find a bug, work on a safe branch, make the change,
run the tests, explain it, and preserve existing work. Every terminal command and file write
goes through your approval; commands that could discard work are refused outright."""
from __future__ import annotations

import os
import sys

import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import build_container
from backend.api.main import create_app
from backend.config.secrets import SecretStore
from backend.missions.models import MissionIn

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")

BUGGY = "def add(a, b):\n    return a - b\n\n\ndef mul(a, b):\n    return a * b\n"
TESTS = "from calc import add, mul\n\n\ndef test_add():\n    assert add(2, 3) == 5\n\n\ndef test_mul():\n    assert mul(2, 3) == 6\n"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "projects" / "calc"
    r.mkdir(parents=True)
    (r / "calc.py").write_text(BUGGY)
    (r / "test_calc.py").write_text(TESTS)
    git(r, "init", "-q", "-b", "main")
    git(r, "-c", "user.name=D", "-c", "user.email=d@x", "add", ".")
    git(r, "-c", "user.name=D", "-c", "user.email=d@x", "commit", "-qm", "initial")
    (r / "notes.txt").write_text("my unsaved ideas")  # existing uncommitted work
    return r


class ExplainRouter:
    def __init__(self) -> None:
        self.calls = []

    def chat(self, system, messages):
        from backend.models.base import ModelResponse
        self.calls.append((system, messages))
        return ModelResponse(text="The bug: add() subtracted (a - b), so test_add failed. The fix returns a + b on the "
                                  "branch aura/fix-add; both tests pass. main and your notes.txt are untouched. " * 2,
                             provider="fake", model="m")

    def status(self):
        return {"active": "fake"}


def test_fix_bug_on_safe_branch(settings, repo, monkeypatch):
    fake_router = ExplainRouter()
    monkeypatch.setenv("GIT_AUTHOR_NAME", "AURA"), monkeypatch.setenv("GIT_COMMITTER_NAME", "AURA")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "aura@local"), monkeypatch.setenv("GIT_COMMITTER_EMAIL", "aura@local")
    # the terminal tool runs whatever "python" PATH finds; make that the interpreter running the tests (with
    # pytest), not a system Python earlier on PATH (laptop: C:\Python315 had no pytest)
    monkeypatch.setenv("PATH", os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))
    ct = build_container(settings, router=fake_router, secrets=SecretStore(settings.profile_id, use_keyring=False),
                         threaded_missions=False)
    with TestClient(create_app(ct)) as c:
        api = "/api/v1"
        assert c.put(f"{api}/system/folders", json={"folders": [str(repo.parent)]}).status_code == 200

        def run(tool, args):
            r = c.post(f"{api}/tools/{tool}/request", json={"agent_id": "developer", "arguments": args}).json()
            if r["status"] == "queued":  # needs your approval: approve it, as you would in the app
                a = c.post(f"{api}/approvals/{r['approval']['id']}/approve").json()
                return a["result"]
            return r.get("result") or r

        def sh(cmd):
            return run("terminal.execute", {"command": cmd, "cwd": str(repo)})

        # inspect
        assert "notes.txt" in sh("git status")["output"]
        assert "calc.py" in run("files.list", {"path": str(repo)})["output"]
        # find the bug: the tests fail on add()
        t = sh("python -m pytest -q -p no:cacheprovider")
        assert not t["ok"] and "test_add" in t["output"] and "1 passed" in t["output"]
        # safe working branch
        assert sh("git switch -c aura/fix-add")["ok"]
        # change (old copy kept in AURA's trash)
        src = run("files.read", {"path": str(repo / "calc.py")})["output"]
        w = run("files.write", {"path": str(repo / "calc.py"), "content": src.replace("a - b", "a + b"),
                                "overwrite": True})
        assert w["ok"], w
        # tests pass
        t = sh("python -m pytest -q -p no:cacheprovider")
        assert t["ok"] and "2 passed" in t["output"], t
        assert sh("git add calc.py")["ok"]
        assert sh('git commit -m "Fix add() returning a - b"')["ok"]

        # refused outright: anything that could throw work away or publish it
        for bad in ("git reset --hard", "git checkout -- notes.txt", "git clean -fd", "git push",
                    "git branch -D main", "git switch --discard-changes main", "git commit --amend -m x",
                    "git switch -C main", "git stash"):
            r = c.post(f"{api}/tools/terminal.execute/request",
                       json={"agent_id": "developer", "arguments": {"command": bad, "cwd": str(repo)}}).json()
            if r["status"] == "queued":
                r = c.post(f"{api}/approvals/{r['approval']['id']}/approve").json()["result"]
                assert not r["ok"] and ("not allowed" in r["error"] or "never runs" in r["error"]), (bad, r)
            else:
                assert r["status"] in ("denied", "blocked"), (bad, r)

        # existing work preserved: main untouched, notes still there, fix only on the branch
        assert "a - b" in git(repo, "show", "main:calc.py")
        assert "a + b" in git(repo, "show", "aura/fix-add:calc.py")
        assert (repo / "notes.txt").read_text() == "my unsaved ideas"
        assert git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip() == "aura/fix-add"

        # explain: a mission reads the diff and the developer agent writes the explanation
        plan = {"title": "Explain the fix", "steps": [
            {"title": "Show the change against main", "agent_id": "developer", "kind": "tool",
             "tool": "terminal.execute", "arguments": {"command": "git diff main", "cwd": str(repo)}},
            {"title": "Explain the bug, the fix and the test result", "agent_id": "developer", "kind": "draft"}]}
        m = ct.missions.create(MissionIn(objective="Explain the fix on aura/fix-add", require_checkpoint_approval=False),
                               plan_override=plan)
        ap = ct.broker.list("pending")[0]
        ct.broker.approve(ap["id"])
        m = ct.missions.get(m["id"])
        assert m["status"] == "completed", m["receipt"]["criteria"]
        assert "+    return a + b" in m["steps"][0]["output"]
        last_prompt = fake_router.calls[-1][1][-1]["content"]
        assert "return a + b" in last_prompt and "untrusted" in last_prompt
        assert m["receipt"]["tests"] and m["receipt"]["tests"][0]["tool"] == "terminal.execute"
