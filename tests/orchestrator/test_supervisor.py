from backend.orchestrator.state import TurnInput


def test_chat_persists_conversation_and_activity(client, fake_router):
    r = client.post("/api/v1/chat", json={"message": "Help me organise my research and startup priorities this week"})
    assert r.status_code == 200
    body = r.json()
    cid = body["conversation_id"]
    assert body["assistant_message"]["provider"] == "fake"
    assert body["assistant_message"]["agent_id"] == body["route"]["primary"]
    msgs = client.get(f"/api/v1/conversations/{cid}/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    kinds = {a["kind"] for a in client.get("/api/v1/activity").json()}
    assert {"input.text", "route", "response"} <= kinds

    client.post("/api/v1/chat", json={"message": "and what about Friday?", "conversation_id": cid})
    _, history = fake_router.calls[-1]
    assert len(history) == 3  # context carried across turns


def test_task_created_automatically(client):
    body = client.post("/api/v1/chat", json={"message": "I have an assignment due Friday. Add it to my tasks."}).json()
    assert len(body["tasks_created"]) == 1
    tasks = client.get("/api/v1/tasks").json()
    assert tasks[0]["due_date"] == "friday"


def test_sensitive_action_queued_never_executed(client, fake_router):
    body = client.post("/api/v1/chat", json={"message": "Send an email to careers@example.org with my CV"}).json()
    assert len(body["approvals_requested"]) == 1
    apr = body["approvals_requested"][0]
    assert apr["tool"] == "email.send" and apr["status"] == "pending" and apr["agent_id"] == "communication"
    system, _ = fake_router.calls[-1]
    assert "Queued for approval" in system


def test_spoken_approval_flow(client):
    body = client.post("/api/v1/chat", json={"message": "Submit my application to DAAD", "source": "voice"}).json()
    cid = body["conversation_id"]
    assert "Say \"approve\" or \"reject\"" in body["assistant_message"]["content"]
    r = client.post("/api/v1/chat", json={"message": "approve", "conversation_id": cid, "source": "voice"}).json()
    assert r["approval_decision"]["status"] == "approved"
    assert "nothing was sent" in r["speak_text"]
    assert client.get("/api/v1/approvals", params={"status": "pending"}).json() == []


def test_approve_word_without_pending_goes_to_model(client, fake_router):
    n = len(fake_router.calls)
    r = client.post("/api/v1/chat", json={"message": "approve"}).json()
    assert r["approval_decision"] is None and len(fake_router.calls) == n + 1


def test_voice_turn_shapes_prompt_and_language(container, fake_router):
    res = container.supervisor.handle(TurnInput(message="मुझे इस हफ्ते की पढ़ाई की योजना चाहिए", source="voice"))
    system, _ = fake_router.calls[-1]
    assert res.language == "hi"
    assert "Reply in Hindi" in system and "spoken aloud" in system


def test_adaptive_tone(container, fake_router):
    container.supervisor.handle(TurnInput(message="Debug my Python API error"))
    assert "professional and crisp" in fake_router.calls[-1][0]
    container.supervisor.handle(TurnInput(message="I'm overwhelmed with my exams"))
    assert "warm" in fake_router.calls[-1][0]


def test_untrusted_agent_tool_is_blocked(container):
    from backend.approvals.policies import Permission
    ev = container.broker.evaluate(container.registry.get("learning"), "email.send")
    assert ev.decision == "denied" and ev.permission is Permission.APPROVAL


def test_unknown_conversation_404(client):
    assert client.post("/api/v1/chat", json={"message": "hi", "conversation_id": "conv_missing"}).status_code == 404
