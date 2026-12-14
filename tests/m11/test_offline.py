from __future__ import annotations


def test_offline_report(container, client):
    container.offline._probe = lambda: False
    r = client.get("/api/v1/system/offline").json()
    assert r["online"] is False
    rows = {f["id"]: f for f in r["features"]}
    assert rows["research"]["works"] is False and rows["research"]["reason"] == "needs internet"
    assert rows["files"]["works"] and rows["tasks"]["works"]
    assert rows["chat"]["works"]  # the fake local model
    assert r["summary"] == f"Offline: {r['working']} of {r['total']} features work"


def test_online_report_and_cache(container):
    calls = []
    container.offline._probe = lambda: calls.append(1) or True
    r = container.offline.report()
    container.offline.report()
    assert r["online"] and r["summary"] == "Online" and len(calls) == 1
    rows = {f["id"]: f for f in r["features"]}
    assert rows["research"]["works"] and rows["email"]["reason"] == "not connected"
