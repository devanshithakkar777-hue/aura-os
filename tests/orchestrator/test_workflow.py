from backend.orchestrator import workflow


def test_add_it_to_my_tasks_uses_previous_sentence():
    acts = workflow.detect_tasks("I have an assignment due Friday. Add it to my tasks.")
    assert len(acts) == 1
    assert acts[0].summary.lower().startswith("assignment due friday")
    assert acts[0].arguments["due_date"] == "friday"


def test_explicit_task_patterns():
    assert workflow.detect_tasks("remind me to email Prof. Rao tomorrow")[0].summary.startswith("Email Prof")
    assert workflow.detect_tasks("add task: finish BizIQ deck")[0].summary == "Finish BizIQ deck"
    assert workflow.detect_tasks("add revise OS notes to my tasks")[0].summary == "Revise OS notes"
    assert workflow.detect_tasks("what is the capital of France?") == []


def test_draft_without_send_is_not_sensitive():
    assert workflow.detect_sensitive("Draft an email to this professor, but don't send it yet.") == []


def test_sensitive_actions_detected():
    tools = lambda m: [a.tool for a in workflow.detect_sensitive(m)]  # noqa: E731
    assert tools("Send the email to careers@example.org") == ["email.send"]
    assert workflow.detect_sensitive("send an email to a@b.co")[0].arguments["recipients"] == ["a@b.co"]
    assert "forms.submit" in tools("Submit my application to DAAD")
    assert "github.modify" in tools("push these changes to the main branch on github")
    assert "files.delete" in tools("delete the old files in my downloads folder")
    assert "payments.purchase" in tools("buy the Udemy course")
    assert "terminal.execute" in tools("run this powershell command")


def test_approval_replies():
    assert workflow.detect_approval_reply("Approve") == "approve"
    assert workflow.detect_approval_reply("yes, go ahead") == "approve"
    assert workflow.detect_approval_reply("reject") == "reject"
    assert workflow.detect_approval_reply("no, cancel that") == "reject"
    assert workflow.detect_approval_reply("can you approve my leave letter draft for the dean tomorrow please") is None
