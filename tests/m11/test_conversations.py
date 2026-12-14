from __future__ import annotations

API = "/api/v1"


def _chat(client, text, cid=None):
    return client.post(f"{API}/chat", json={"message": text, "conversation_id": cid}).json()


def test_pin_archive_rename(client):
    a = _chat(client, "first chat")["conversation_id"]
    b = _chat(client, "second chat")["conversation_id"]
    assert client.patch(f"{API}/conversations/{a}", json={"pinned": True, "title": "Pinned one"}).json()["pinned"]
    ids = [x["id"] for x in client.get(f"{API}/conversations").json()]
    assert ids[0] == a
    client.patch(f"{API}/conversations/{b}", json={"archived": True})
    assert b not in [x["id"] for x in client.get(f"{API}/conversations").json()]
    assert [x["id"] for x in client.get(f"{API}/conversations?archived=true").json()] == [b]


def test_regenerate_edit_and_branch(client, fake_router):
    r = _chat(client, "hello there")
    cid = r["conversation_id"]
    _chat(client, "tell me a joke", cid)
    msgs = client.get(f"{API}/conversations/{cid}/messages").json()
    assert len(msgs) == 4
    r = client.post(f"{API}/conversations/{cid}/regenerate").json()
    msgs2 = client.get(f"{API}/conversations/{cid}/messages").json()
    assert len(msgs2) == 4 and msgs2[2]["content"] == "tell me a joke" and msgs2[3]["id"] != msgs[3]["id"]
    # branch from the first answer: original untouched
    br = client.post(f"{API}/conversations/{cid}/branch", json={"message_id": msgs2[1]["id"]}).json()
    assert br["branched_from"] == cid and br["message_count"] == 2
    # edit the second question
    r = client.post(f"{API}/conversations/{cid}/messages/{msgs2[2]['id']}/edit",
                    json={"message": "tell me a fact"}).json()
    msgs3 = client.get(f"{API}/conversations/{cid}/messages").json()
    assert [m["content"] for m in msgs3][:3] == ["hello there", msgs2[1]["content"], "tell me a fact"]
    assert len(msgs3) == 4
    assert len(client.get(f"{API}/conversations/{br['id']}/messages").json()) == 2
    assert client.post(f"{API}/conversations/{cid}/messages/{msgs3[1]['id']}/edit",
                       json={"message": "x"}).status_code == 404  # not your message
