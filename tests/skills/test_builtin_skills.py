from backend.skills.builtin import detect


def test_detect_slash_and_spoken_forms():
    for msg in ["/prompt-master write a prompt for a SaaS landing page", "/promptmaster hi",
                "prompt master, make a prompt for my research agent", "Use prompt master: image of a temple",
                "/prompt-master"]:
        assert detect(msg) is not None, msg
    skill, rest = detect("/prompt-master  build a BizIQ landing page")
    assert skill.id == "prompt-master" and rest == "build a BizIQ landing page"


def test_ordinary_messages_do_not_trigger():
    for msg in ["prompt master is a cool name", "what is a prompt?", "write me a prompt for claude",
                "please /prompt-master later"]:
        assert detect(msg) is None, msg


def test_chat_uses_skill_and_takes_no_actions(client, fake_router):
    body = client.post("/api/v1/chat", json={
        "message": "/prompt-master prompt for Claude Code to build a website and add it to my tasks by Friday"}).json()
    assert body["route"]["reason"] == "skill /prompt-master"
    assert body["tasks_created"] == [] and body["approvals_requested"] == []
    system, _ = fake_router.calls[-1]
    assert "SKILL ACTIVE: Prompt Master" in system
    assert body["assistant_message"]["meta"]["why"]["skill"] == "prompt-master"
    kinds = {a["kind"] for a in client.get("/api/v1/activity").json()}
    assert "skill.used" in kinds


def test_normal_chat_has_no_skill(client, fake_router):
    client.post("/api/v1/chat", json={"message": "plan my week"})
    system, _ = fake_router.calls[-1]
    assert "SKILL ACTIVE" not in system


def test_builtin_skills_listed(client):
    skills = client.get("/api/v1/skills/builtin").json()
    assert [s["id"] for s in skills] == ["prompt-master"]
    assert "instructions" not in skills[0] and skills[0]["usage"].startswith("/prompt-master")
