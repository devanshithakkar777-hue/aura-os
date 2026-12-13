from __future__ import annotations


def test_disabling_integration_stops_its_tools(container, client):
    rows = {r["id"]: r for r in client.get("/api/v1/integrations").json()}
    assert rows["web"]["enabled"] and rows["github"]["connected"] is False
    assert rows["github"]["health"] == "not connected"
    dev = container.registry.get("research")
    assert container.broker.evaluate(dev, "research.discover").decision == "auto"
    r = client.patch("/api/v1/integrations/scholarly", json={"enabled": False}).json()
    assert r["enabled"] is False and r["health"] == "off"
    ev = container.broker.evaluate(dev, "research.discover")
    assert ev.decision == "denied" and "scholarly" in ev.reason
    out = container.tools.request("research", "research.discover", {"query": "x"})
    assert out["status"] == "denied"
    client.patch("/api/v1/integrations/scholarly", json={"enabled": True})
    assert container.broker.evaluate(dev, "research.discover").decision == "auto"
    assert client.patch("/api/v1/integrations/nope", json={"enabled": False}).status_code == 404


def test_revoke_removes_key(container, client):
    container.secrets.set("GITHUB_TOKEN", "t")
    r = client.post("/api/v1/integrations/github/revoke").json()
    assert r["enabled"] is False and not container.secrets.get("GITHUB_TOKEN", env_fallback=False)

