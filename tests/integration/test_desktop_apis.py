from backend import system_metrics


def test_profile_roundtrip_feeds_prompt_and_can_be_disabled(client, fake_router):
    p = client.get("/api/v1/profile").json()
    assert p["onboarding_complete"] is False and p["adaptation_enabled"] is True
    p.update(display_name="Devanshi", goals=["Ship AURA"], communication_style="professional", onboarding_complete=True)
    assert client.put("/api/v1/profile", json=p).json()["display_name"] == "Devanshi"
    client.post("/api/v1/chat", json={"message": "I'm overwhelmed, plan my day"})
    system = fake_router.calls[-1][0]
    assert "Devanshi" in system and "Ship AURA" in system
    assert "professional and crisp" in system  # explicit style overrides adaptive warmth
    p["adaptation_enabled"] = False
    client.put("/api/v1/profile", json=p)
    client.post("/api/v1/chat", json={"message": "plan my day"})
    assert "Devanshi" not in fake_router.calls[-1][0]
    assert client.post("/api/v1/profile/reset").json()["display_name"] == ""


def test_memory_inspect_correct_expire_delete(client, fake_router):
    m = client.post("/api/v1/memories", json={"content": "Prefers mornings for deep work"}).json()
    assert m["source"] == "user"
    fixed = client.patch(f"/api/v1/memories/{m['id']}", json={"content": "Prefers evenings for deep work"}).json()
    assert fixed["content"].startswith("Prefers evenings")
    client.post("/api/v1/chat", json={"message": "when should I study?"})
    assert "evenings" in fake_router.calls[-1][0]
    client.patch(f"/api/v1/memories/{m['id']}", json={"expires_at": "2000-01-01T00:00:00+00:00"})
    assert client.get("/api/v1/memories").json() == []
    assert len(client.get("/api/v1/memories?include_expired=true").json()) == 1
    assert client.delete(f"/api/v1/memories/{m['id']}").json() == {"ok": True}
    assert client.delete(f"/api/v1/memories/{m['id']}").status_code == 404


def test_memory_search_and_conversation_search(client):
    client.post("/api/v1/memories", json={"content": "BizIQ launch is in March"})
    assert len(client.get("/api/v1/memories?q=biziq").json()) == 1
    client.post("/api/v1/chat", json={"message": "Draft the FinAura pitch outline"})
    assert any("FinAura" in r["content"] for r in client.get("/api/v1/search?q=finaura pitch").json())


def test_audit_filter(client, container):
    container.broker.propose(container.registry.get("finance"), "payments.purchase", "Buy course")
    rows = client.get("/api/v1/activity?kind=approval.").json()
    assert rows and all(r["kind"].startswith("approval.") for r in rows)


def test_metrics_and_recommendation(client):
    m = client.get("/api/v1/system/metrics").json()
    assert m["hardware"]["ram_total_gb"] > 0 and "gpus" in m and m["backend_rss_mb"] > 0
    rec = client.get("/api/v1/profile/recommendation").json()
    assert rec["command"].startswith("ollama pull ")


def test_model_recommendation_rules():
    rtx4060 = [{"vram_total_mb": 8188}]
    assert system_metrics.recommend_model(16, rtx4060, 100)["model"] == "qwen3:8b"
    assert system_metrics.recommend_model(16, [], 100)["model"] == "qwen3:4b"
    assert system_metrics.recommend_model(8, [], 100)["model"] == "qwen3:1.7b"
    assert system_metrics.recommend_model(32, rtx4060, 3)["model"] == "qwen3:1.7b"


def test_overview_insights_and_world(client):
    client.put("/api/v1/profile", json={"display_name": "Devanshi", "projects": ["BizIQ", "FinAura"],
                                        "goals": ["Grow BizIQ to 100 users"], "onboarding_complete": True})
    client.post("/api/v1/tasks", json={"title": "Fix BizIQ login", "due_date": "2026-01-01"})
    client.post("/api/v1/tasks", json={"title": "Revise DBMS", "due_date": "2026-12-07"})
    o = client.get("/api/v1/overview?today=2026-12-07").json()
    assert o["display_name"] == "Devanshi"
    ids = {i["id"] for i in o["insights"]}
    assert {"tasks.overdue", "tasks.today"} <= ids
    nodes = {n["id"]: n for n in o["nodes"]}
    assert nodes["you"]["label"] == "Devanshi"
    assert nodes["project:0"]["label"] == "BizIQ" and nodes["project:0"]["count"] == 1
    assert nodes["integration:calendar"]["connected"] is False
    edges = {(e["source"], e["target"]) for e in o["edges"]}
    assert ("goal:0", "project:0") in edges and ("project:0", "tasks") in edges
    assert o["counts"]["open_tasks"] == 2


def test_overview_empty_is_honest(client):
    o = client.get("/api/v1/overview").json()
    ids = {i["id"] for i in o["insights"]}
    assert "profile.setup" in ids
    assert all(n["count"] in (0, None, 15) for n in o["nodes"])
