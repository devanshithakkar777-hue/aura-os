"""Samarthya personal records: own migration ledger, validation, consent-gated agent reads, encrypted journal,
.ics reminders, export and delete."""
from __future__ import annotations

import pytest

C = "/api/v1/samarthya"


@pytest.fixture
def records(client):
    r = client.app.state.samarthya_records
    r.journal.require_keychain = False  # tests have no OS keychain; the key lives in memory for the test only
    return r


def test_own_migration_ledger_not_core_numbers(container, records):
    rows = container.db._all("SELECT version FROM samarthya_schema_migrations")
    assert [r["version"] for r in rows] == [1]
    core = container.db._all("SELECT name FROM sqlite_master WHERE name LIKE 'sam_%'")
    assert {r["name"] for r in core} >= {"sam_records", "sam_journal", "sam_access_log"}


def test_profile_is_anonymous_and_single(client, records):
    a = client.post(f"{C}/me/profile", json={"data": {"interests": ["design"]}}).json()
    b = client.post(f"{C}/me/profile", json={"data": {"skills": ["python"]}}).json()
    assert a["id"] == b["id"] and b["data"]["interests"] == ["design"] and b["data"]["display_name"] is None
    assert len(client.get(f"{C}/me/profile").json()["records"]) == 1


def test_entries_validate_and_resume_checks_entry_ids(client, records):
    assert client.post(f"{C}/me/entry", json={"data": {"section": "nonsense", "title": "x"}}).status_code == 422
    bad_dates = {"section": "experience", "title": "Intern", "start_date": "2026-05-01", "end_date": "2026-01-01"}
    assert client.post(f"{C}/me/entry", json={"data": bad_dates}).status_code == 422
    e = client.post(f"{C}/me/entry", json={"data": {"section": "experience", "title": "Data intern",
                                                     "bullets": ["Built a Kubernetes dashboard with Python"]}}).json()
    assert client.post(f"{C}/me/resume", json={"data": {"name": "v1", "entry_ids": ["nope"]}}).status_code == 422
    r = client.post(f"{C}/me/resume", json={"data": {"name": "v1", "entry_ids": [e["id"]]}})
    assert r.status_code == 200
    gaps = client.post(f"{C}/me/resume/gaps", json={"job_description": "We need Python and Kubernetes and Terraform skills"})
    assert gaps.status_code == 200, gaps.text


def test_applications_official_links_only_and_ics(client, records):
    base = {"title": "Graduate analyst", "organisation": "Acme", "deadline": "2027-02-01"}
    for url in ("http://acme.in/jobs", "https://bit.ly/x", "https://samarthya.example/jobs", "https://localhost/x"):
        assert client.post(f"{C}/me/application", json={"data": {**base, "official_url": url}}).status_code == 422, url
    assert client.post(f"{C}/me/application", json={"data": {**base, "status": "hired!"}}).status_code == 422
    a = client.post(f"{C}/me/application", json={"data": {**base, "official_url": "https://careers.acme.in/123"}}).json()
    ics = client.get(f"{C}/me/applications/{a['id']}/reminder.ics")
    assert ics.status_code == 200 and ics.headers["content-type"].startswith("text/calendar")
    body = ics.text
    assert "DTSTART;VALUE=DATE:20270201" in body and "TRIGGER:-P3D" in body and "\r\n" in body
    up = client.patch(f"{C}/me/application/{a['id']}", json={"data": {"status": "applied"}}).json()
    assert up["data"]["status"] == "applied" and up["data"]["official_url"] == "https://careers.acme.in/123"


def test_practice_keeps_no_score_or_streak(client, records):
    p = client.post(f"{C}/me/practice", json={"data": {"activity": "Resume defence", "minutes": 20,
                                                        "score": 99, "streak": 7}}).json()
    assert "score" not in p["data"] and "streak" not in p["data"]


def test_agent_reads_need_a_grant_and_are_logged(client, container, records):
    client.post(f"{C}/me/profile", json={"data": {"skills": ["python"]}})
    url = f"{C}/me/agent-read/career/samarthya.profile"
    assert client.get(url).status_code == 403
    container.consent.grant("career", "samarthya.*")
    got = client.get(url).json()
    assert got["records"][0]["data"]["skills"] == ["python"]
    # a wildcard never reaches the sensitive journal
    j = client.get(f"{C}/me/agent-read/career/wellness.samarthya_journal")
    assert j.status_code == 403
    log = client.get(f"{C}/me/access-log").json()["log"]
    assert [x["allowed"] for x in log].count(0) == 2 and [x["allowed"] for x in log].count(1) == 1


def test_journal_is_encrypted_at_rest(client, container, records):
    out = client.post(f"{C}/me/journal", json={"text": "Felt nervous about the interview", "mood": "low"})
    assert out.status_code == 200 and "helpline" in out.json()["support"]
    raw = container.db._all("SELECT * FROM sam_journal")[0]
    assert "nervous" not in raw["ciphertext"] and "nervous" not in str(raw)
    assert client.get(f"{C}/me/journal").json()["entries"][0]["text"] == "Felt nervous about the interview"
    assert client.post(f"{C}/me/journal", json={"text": "x", "mood": "depressed"}).status_code == 422
    container.consent.grant("personal", "wellness.samarthya_journal")
    j = client.get(f"{C}/me/agent-read/personal/wellness.samarthya_journal")
    assert j.status_code == 200 and j.json()["records"][0]["mood"] == "low"


def test_journal_refuses_without_keychain(client):
    r = client.app.state.samarthya_records
    assert r.journal.require_keychain and not r.journal.keychain
    resp = client.post(f"{C}/me/journal", json={"text": "hello"})
    assert resp.status_code == 409 and "Credential Manager" in resp.json()["error"]["message"]
    assert client.get(f"{C}/me").json()["journal"]["writable"] is False


def test_export_and_delete_cover_records_and_journal_key(client, container, records):
    client.post(f"{C}/me/venture", json={"data": {"name": "FinAura"}})
    client.post(f"{C}/me/journal", json={"text": "ok day", "mood": "good"})
    exp = client.get(f"{C}/export").json()["data"]
    assert exp["records"]["venture"][0]["data"]["name"] == "FinAura"
    assert exp["records"]["journal"][0]["text"] == "ok day"
    out = client.post(f"{C}/delete", json={"confirm": "DELETE SAMARTHYA"}).json()
    assert out["deleted"] >= 2
    s = client.get(f"{C}/me").json()
    assert sum(s["counts"].values()) == 0 and s["journal_entries"] == 0
    assert container.secrets.get("SAMARTHYA_JOURNAL_KEY", env_fallback=False) == ""


def test_my_fit_needs_profile_qualification(client, records):
    assert client.post(f"{C}/me/fit").status_code == 422
    client.post(f"{C}/me/profile", json={"data": {"qualification_slug": "b-tech-computer-science"}})
    r = client.post(f"{C}/me/fit")
    assert r.status_code == 200 and r.json()["results"] == []  # nothing published yet: no invented roles
