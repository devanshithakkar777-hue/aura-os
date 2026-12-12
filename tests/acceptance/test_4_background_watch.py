"""Acceptance test 4: monitor authorised sources in the background, respect permissions,
identify meaningful changes, avoid notification spam, provide evidence."""
from __future__ import annotations

import json
from datetime import datetime

import httpx
import pytest

from backend.connectors import email as em
from backend.connectors import github as gh


class Repo:
    """A fake GitHub whose issues change between checks."""

    def __init__(self) -> None:
        self.issues = [{"number": 1, "title": "Docs typo", "labels": []}]
        self.calls = 0

    def handler(self, req: httpx.Request) -> httpx.Response:
        if req.headers.get("authorization") != "Bearer tok":
            return httpx.Response(401, json={"message": "Bad credentials"})
        p = req.url.path
        if p == "/user":
            return httpx.Response(200, json={"login": "devanshi"})
        if p == "/repos/me/app/issues":
            self.calls += 1
            return httpx.Response(200, json=[{"number": i["number"], "title": i["title"], "state": "open",
                                              "user": {"login": "x"}, "created_at": "2026-12-08T00:00:00Z",
                                              "html_url": f"https://github.com/me/app/issues/{i['number']}",
                                              "labels": [{"name": n} for n in i["labels"]]} for i in self.issues])
        if p == "/repos/me/app/pulls":
            return httpx.Response(200, json=[])
        return httpx.Response(404, json={"message": "Not Found"})


@pytest.fixture
def repo(monkeypatch):
    r = Repo()
    monkeypatch.setattr(gh, "_transport", httpx.MockTransport(r.handler))
    return r


def at(hour):
    return lambda: datetime(2026, 12, 8, hour, 0)


def test_watch_github_meaningful_changes_without_spam(client, container, repo):
    w = container.watch
    # not connected: nothing is read, nothing is reported
    assert w.check()["new"] == 0 and repo.calls == 0
    assert client.put("/api/v1/connectors/github", json={"repos": ["me/app"], "token": "tok"}).status_code == 200
    w.now = at(14)

    first = client.post("/api/v1/watch/check").json()
    assert first["new"] == 0 and repo.calls == 1  # baseline: old items are not alerts

    repo.issues += [{"number": 2, "title": "App crashes on start", "labels": ["bug"]},
                    {"number": 3, "title": "Add dark mode", "labels": ["enhancement"]}]
    r = w.check()
    assert r == {"new": 2, "notified": 1, "held": 0, "digest": 1, "quiet": False, "errors": [], "reminders": 0}
    sug = [s for s in container.dream.list() if s["kind"] == "watch"]
    alert = next(s for s in sug if "#2" in s["title"])
    assert alert["action"]["notify"] and alert["action"]["url"] == "https://github.com/me/app/issues/2"  # evidence
    assert "label bug" in alert["reason"]
    digest = next(s for s in sug if "other new item" in s["title"])
    assert not digest["action"]["notify"] and "Add dark mode" in digest["detail"]

    # same data again: nothing new, nothing repeated
    assert w.check()["new"] == 0
    assert len([s for s in container.dream.list() if s["kind"] == "watch"]) == 2

    # quiet hours: saved, not notified
    w.now = at(23)
    repo.issues.append({"number": 4, "title": "Security: token in logs", "labels": []})
    r = w.check()
    assert r["new"] == 1 and r["notified"] == 0 and r["held"] == 1 and r["quiet"]

    # daily limit
    w.now = at(15)
    client.put("/api/v1/watch", json={"github": True, "daily_limit": 2})
    repo.issues += [{"number": n, "title": f"Regression {n}", "labels": ["P1"]} for n in (5, 6, 7)]
    r = w.check()
    assert r["new"] == 3 and r["notified"] == 1 and r["held"] == 2  # 1 already notified today, limit 2

    # every read was a logged, permission-checked tool run
    runs = container.db._all("SELECT * FROM tool_runs WHERE tool = 'github.read'")
    assert runs and all(r["agent_id"] == "developer" for r in runs)

    # switched off or disconnected: no reads
    client.put("/api/v1/watch", json={"github": False})
    n = repo.calls
    w.check()
    assert repo.calls == n
    client.put("/api/v1/watch", json={"github": True})
    client.delete("/api/v1/connectors/github")
    w.check()
    assert repo.calls == n

    # accepting an alert gives you the evidence link
    out = client.post(f"/api/v1/dream/suggestions/{alert['id']}/decide", json={"accept": True}).json()
    assert out["result"]["url"] == "https://github.com/me/app/issues/2"


class Inbox:
    msgs = [("Friend <f@x.com>", "lunch?", "<1@x>")]

    def __init__(self, host, port, ssl_context=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, p):
        return "OK", [b""]

    def select(self, folder, readonly=False):
        assert readonly
        return "OK", [str(len(Inbox.msgs)).encode()]

    def search(self, charset, crit):
        return "OK", [" ".join(str(i + 1) for i in range(len(Inbox.msgs))).encode()]

    def fetch(self, mid, what):
        f, s, i = Inbox.msgs[int(mid) - 1]
        raw = f"From: {f}\r\nSubject: {s}\r\nDate: Tue, 8 Dec 2026 10:00:00 +0530\r\nMessage-ID: {i}\r\n\r\n".encode()
        return "OK", [(b"1", raw)]


class LoginOnlySMTP:
    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, p):
        return None

    def send_message(self, *a, **k):
        raise AssertionError("the watch must never send mail")


def test_watch_inbox_is_opt_in_and_headers_only(client, container, monkeypatch):
    monkeypatch.setattr(em, "_imap", Inbox)
    monkeypatch.setattr(em, "_smtp", LoginOnlySMTP)
    w = container.watch
    w.now = at(11)
    assert client.put("/api/v1/connectors/email", json={"address": "me@gmail.com",
                                                        "app_password": "abcdabcdabcdabcd"}).status_code == 200
    w.check()
    assert not container.db._all("SELECT * FROM tool_runs WHERE tool = 'email.read'")  # off by default
    client.put("/api/v1/watch", json={"github": False, "email": True, "important_senders": ["Prof@MITWPU.edu.in"]})
    w.check()  # baseline
    Inbox.msgs = Inbox.msgs + [("Prof <prof@mitwpu.edu.in>", "Project review", "<2@x>"),
                               ("HR <hr@co.in>", "Interview slot for Friday", "<3@x>"),
                               ("Shop <deals@shop.in>", "Sale!", "<4@x>")]
    r = w.check()
    assert r["new"] == 3 and r["notified"] == 2 and r["digest"] == 1
    titles = [s["title"] for s in container.dream.list() if s["kind"] == "watch"]
    assert any("Project review" in t for t in titles) and any("Interview" in t for t in titles)
    ev = next(s for s in container.dream.list() if "Interview" in s["title"])
    assert "hr@co.in" in ev["title"].lower() and "Dec 2026" in ev["detail"]  # evidence: sender and date
    st = client.get("/api/v1/watch").json()
    assert st["sources"][1]["enabled"] and st["notified_today"] == 2
