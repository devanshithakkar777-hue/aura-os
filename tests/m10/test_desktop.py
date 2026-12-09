"""Computer Use, first deliverable: app discovery, project aliases, project-aware opening with
verification, ambiguity questions, broker policy, chat and API paths. Spawning is faked here;
real opening is verified on Windows (WINDOWS_VERIFICATION_PLAN.md M9)."""
from __future__ import annotations

import itertools
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.approvals.policies import Permission, get_policy
from backend.desktop.launcher import Launcher
from backend.desktop.registry import Ambiguous, DesktopRegistry, NotFound, discover
from backend.orchestrator.workflow import detect_desktop

_pids = itertools.count(50_000)


class FakeOS:
    """Records spawns; each spawn makes a new 'process' (and optionally a window title) appear."""
    def __init__(self, title_for=None, new_proc: str | None = None):
        self.spawned: list[tuple[list[str], str | None]] = []
        self.procs = {1: "explorer.exe"}
        self.titles: list[str] = []
        self.title_for, self.new_proc = title_for, new_proc

    def spawn(self, argv, cwd):
        self.spawned.append((argv, cwd))
        if self.new_proc:
            self.procs[next(_pids)] = self.new_proc
        if self.title_for:
            self.titles.append(self.title_for(argv, cwd))


@pytest.fixture()
def reg(container) -> DesktopRegistry:
    return DesktopRegistry(container.db)


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    d = tmp_path / "aura-os"
    d.mkdir()
    return d


def launcher(reg, fake: FakeOS, monkeypatch, which=("code", "claude", "wt")) -> Launcher:
    monkeypatch.setattr("backend.desktop.launcher.shutil.which", lambda c: f"/bin/{c}" if c in which else None)
    monkeypatch.setattr("backend.desktop.registry.shutil.which", lambda c: f"/bin/{c}" if c in which else None)
    reg.refresh(shortcut_dirs=[])
    return Launcher(reg, spawn=fake.spawn, titles=lambda: fake.titles, procs=lambda: dict(fake.procs), wait_s=0.5)


def test_discovery_reads_shortcuts_and_skips_uninstallers(tmp_path, monkeypatch):
    sm = tmp_path / "Start Menu" / "Programs"
    (sm / "Docker").mkdir(parents=True)
    (sm / "Docker" / "Docker Desktop.lnk").write_bytes(b"x")
    (sm / "Visual Studio Code.lnk").write_bytes(b"x")
    (sm / "Uninstall Foo.lnk").write_bytes(b"x")
    monkeypatch.setattr("backend.desktop.registry.shutil.which", lambda c: None)
    names = {a.name: a for a in discover([sm])}
    assert "Docker Desktop" in names and "Visual Studio Code" in names
    assert "Uninstall Foo" not in names
    assert names["Visual Studio Code"].mechanism == "vscode"


def test_project_alias_add_inspect_remove(reg, project):
    p = reg.add_project("AURA", str(project))
    assert reg.find_project("aura").path == str(project.resolve())
    assert reg.find_project("aura-os").alias == "AURA"  # folder name works too
    assert [x.alias for x in reg.projects()] == ["AURA"]
    assert reg.remove_project("AURA") and reg.projects() == []
    with pytest.raises(ValueError):
        reg.add_project("Ghost", str(project / "missing"))
    _ = p


def test_ambiguous_project_asks_instead_of_guessing(reg, tmp_path):
    for name in ("biziq-web", "biziq-api"):
        (tmp_path / name).mkdir()
    reg.add_project("BizIQ web", str(tmp_path / "biziq-web"))
    reg.add_project("BizIQ api", str(tmp_path / "biziq-api"))
    with pytest.raises(Ambiguous) as e:
        reg.find_project("biziq")
    assert len(e.value.options) == 2


def test_open_project_in_vscode_is_verified_by_window_title(reg, project, monkeypatch):
    fake = FakeOS(title_for=lambda argv, cwd: f"README.md - {Path(cwd).name} - Visual Studio Code", new_proc="code.exe")
    lz = launcher(reg, fake, monkeypatch)
    reg.add_project("AURA", str(project))
    lz.windows = True
    res = lz.open_project("AURA", "VS Code")
    assert fake.spawned[0][0] == ["code", str(project.resolve())]
    assert res.status == "verified", res.message


def test_open_project_in_claude_code_runs_cli_in_terminal_at_folder(reg, project, monkeypatch):
    fake = FakeOS(new_proc="claude.exe")
    lz = launcher(reg, fake, monkeypatch)
    reg.add_project("AURA", str(project))
    lz.windows = True
    res = lz.open_project("AURA", "Claude Code")
    argv, cwd = fake.spawned[0]
    assert argv == ["wt", "-d", str(project.resolve()), "claude"] and cwd == str(project.resolve())
    assert res.status == "verified" and res.evidence["new_processes"] == ["claude.exe"]


def test_an_already_open_window_is_not_evidence(reg, project, monkeypatch):
    """Laptop bug: Claude Code was reported verified because VS Code already showed 'aura-os'."""
    fake = FakeOS()  # nothing new starts
    fake.titles.append(f"README.md - {project.name} - Visual Studio Code")
    lz = launcher(reg, fake, monkeypatch)
    lz.wait_s = 0.3
    reg.add_project("AURA", str(project))
    lz.windows = True
    res = lz.open_project("AURA", "Claude Code")
    assert res.status == "attempted_not_verified" and res.evidence["matching_old_windows"]
    # node is not evidence either (too generic)
    fake2 = FakeOS(new_proc="node.exe")
    lz2 = launcher(reg, fake2, monkeypatch)
    lz2.wait_s, lz2.windows = 0.3, True
    assert lz2.open_project("AURA", "Claude Code").status == "attempted_not_verified"


def test_claude_code_new_terminal_title_without_claude_process_is_not_verified(reg, project, monkeypatch):
    """Laptop: Windows Terminal reused a window, so a title naming the folder is ambiguous."""
    fake = FakeOS(new_proc="WindowsTerminal.exe", title_for=lambda argv, cwd: f"{Path(cwd).name} - Terminal")
    lz = launcher(reg, fake, monkeypatch)
    lz.wait_s, lz.windows = 0.3, True
    reg.add_project("AURA", str(project))
    assert lz.open_project("AURA", "Claude Code").status == "attempted_not_verified"


def test_chat_open_app_in_project_swapped_order(client, container, project, monkeypatch):
    fake = FakeOS(new_proc="claude.exe")
    lz = launcher(container.desktop, fake, monkeypatch)
    lz.windows = True
    container.supervisor.desktop = lz
    container.desktop.add_project("AURA", str(project))
    r = client.post("/api/v1/chat", json={"message": "open Claude Code in AURA"})
    notes = r.json()["assistant_message"]["meta"]["notes"]
    assert any("Opened AURA in Claude Code" in n for n in notes), notes


def test_vscode_title_that_arrives_late_is_still_verified(reg, project, monkeypatch):
    """Laptop: at 8 s the title still read 'Visual Studio Code'; the project name came ~10 s later."""
    fake = FakeOS(new_proc="code.exe")
    lz = launcher(reg, fake, monkeypatch)
    reg.add_project("AURA", str(project))
    lz.windows = True
    calls = {"n": 0}

    def titles():
        calls["n"] += 1
        return ["Visual Studio Code"] if calls["n"] < 4 else [f"Welcome - {project.name} - Visual Studio Code"]
    lz.titles = titles
    lz.wait_s = 5
    res = lz.open_project("AURA", "VS Code")
    assert res.status == "verified" and res.evidence["evidence"] == "new window"


def test_default_wait_is_long_enough_for_vscode():
    from backend.desktop.launcher import Launcher as L
    import inspect
    assert inspect.signature(L.__init__).parameters["wait_s"].default >= 20


def test_no_evidence_means_attempted_not_verified(reg, project, monkeypatch):
    fake = FakeOS()  # nothing appears
    lz = launcher(reg, fake, monkeypatch)
    reg.add_project("AURA", str(project))
    res = lz.open_project("AURA", "terminal")
    assert res.status == "attempted_not_verified"


def test_missing_folder_fails_precondition(reg, project, monkeypatch):
    fake = FakeOS()
    lz = launcher(reg, fake, monkeypatch)
    reg.add_project("AURA", str(project))
    project.rmdir()
    res = lz.open_project("AURA", "VS Code")
    assert res.status == "failed" and not fake.spawned


def test_app_without_folder_support_fails_honestly(reg, project, monkeypatch):
    fake = FakeOS()
    lz = launcher(reg, fake, monkeypatch)
    reg.add_app("Spotify", "/opt/spotify")
    reg.add_project("AURA", str(project))
    res = lz.open_project("AURA", "Spotify")
    assert res.status == "failed" and "don't know how to open a folder" in res.message and not fake.spawned


def test_unknown_app_raises_not_found(reg, monkeypatch):
    lz = launcher(reg, FakeOS(), monkeypatch, which=())
    with pytest.raises(NotFound):
        lz.open_app("Nonexistent Thing")


def test_policy_is_low_risk_automatic_and_scoped():
    p = get_policy("desktop.launch")
    assert p.permission is Permission.AUTOMATIC and p.risk == "low"
    # typing/clicking are not part of this tool; desktop.open (files/links) still needs approval
    assert get_policy("desktop.open").permission is Permission.APPROVAL


@pytest.mark.parametrize("msg,expect", [
    ("Open AURA in VS Code", ("open", "AURA", "VS Code")),
    ("hey aura, open BizIQ in Claude Code.", ("open", "BizIQ", "Claude Code")),
    ("Open Docker Desktop", ("open", "Docker Desktop", None)),
    ("Open Claude Code in the AURA project", ("open", "AURA", "Claude Code")),
    ("open VS Code for my BizIQ repo", ("open", "BizIQ", "VS Code")),
    ("start a mission to build a website", None),
    ("open https://github.com", None),
])
def test_chat_detection(msg, expect):
    got = detect_desktop(msg)
    assert (None if got is None else (got["action"], got["target"], got["app"])) == expect


VSCODE_TITLE = (lambda argv, cwd: f"README.md - {Path(cwd).name} - Visual Studio Code")


def test_chat_alias_then_open_goes_through_supervisor(client: TestClient, container, project, monkeypatch):
    fake = FakeOS(new_proc="code.exe", title_for=VSCODE_TITLE)
    lz = launcher(container.desktop, fake, monkeypatch)
    container.supervisor.desktop = lz
    r = client.post("/api/v1/chat", json={"message": f"When I say AURA, I mean {project}"})
    assert r.status_code == 200
    assert container.desktop.find_project("AURA").path == str(project.resolve())
    r = client.post("/api/v1/chat", json={"message": "Open AURA in VS Code"})
    msg = r.json()["assistant_message"]
    notes = msg["meta"]["notes"]
    assert any("Opened AURA in" in n and "Verified" in n for n in notes), notes
    # the reply is the action result itself, not a model's paraphrase that could contradict it
    assert msg["provider"] == "aura" and msg["content"] == notes[0]
    assert fake.spawned[-1][0][0] == "code"


def test_api_projects_and_open(client: TestClient, container, project, monkeypatch):
    fake = FakeOS(new_proc="code.exe", title_for=VSCODE_TITLE)
    container.supervisor.desktop = launcher(container.desktop, fake, monkeypatch)
    assert client.post("/api/v1/desktop/projects", json={"alias": "AURA", "path": str(project)}).status_code == 200
    assert [p["alias"] for p in client.get("/api/v1/desktop/projects").json()] == ["AURA"]
    r = client.post("/api/v1/desktop/open", json={"target": "AURA", "app": "VS Code"})
    assert r.status_code == 200 and r.json()["status"] == "verified"
    assert client.post("/api/v1/desktop/open", json={"target": "Nope", "app": "VS Code"}).status_code == 404
    assert client.delete("/api/v1/desktop/projects/AURA").status_code == 200


def test_emergency_stop_blocks_opening(client: TestClient, container, project, monkeypatch):
    fake = FakeOS(new_proc="code.exe")
    container.supervisor.desktop = launcher(container.desktop, fake, monkeypatch)
    container.desktop.add_project("AURA", str(project))
    container.supervisor.halted = True
    try:
        assert client.post("/api/v1/desktop/open", json={"target": "AURA", "app": "VS Code"}).status_code == 409
    finally:
        container.supervisor.halted = False
    assert not fake.spawned
