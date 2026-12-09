"""Calculators and scam checker, ported from Samarthya with Samarthya's own assertions."""
from __future__ import annotations

FEE = "Congratulations you have been selected! Pay Rs 999 registration fee on UPI today only. Contact on WhatsApp hr.jobs@gmail.com"
C = "/api/v1/samarthya"


def test_calculators_state_assumptions_and_reject_bad_input(client):
    r = client.post(f"{C}/calc/emi", json={"principal": 100000, "annual_rate_pct": 10, "months": 12}).json()
    assert 8780 < r["monthly_payment"] < 8800 and r["assumptions"] and "Not tax" in r["disclaimer"]
    assert client.post(f"{C}/calc/emi", json={"principal": -1, "annual_rate_pct": 10, "months": 12}).status_code == 422
    g = client.post(f"{C}/calc/growth", json={"principal": 1000, "annual_rate_pct": 0, "years": 5}).json()
    assert round(g["final_value"]) == 1000
    assert client.post(f"{C}/calc/nothing", json={}).status_code == 404
    b = client.post(f"{C}/calc/budget", json={"monthly_income": 10000}).json()
    assert round(b["needs"] + b["wants"] + b["savings_and_debt"]) == 10000
    assert client.post(f"{C}/calc/goal", json={"target": 1000, "current": 0, "monthly": "x"}).status_code == 422
    assert client.post(f"{C}/calc/inflation", json={"amount": 100, "inflation_pct": 6, "years": 1}).status_code == 200


def test_ctc_and_offer_compare(client):
    r = client.post(f"{C}/calc/ctc", json={"annual_ctc": 600000, "variable_pct": 10, "income_tax_annual": 0})
    assert r.status_code == 200
    d = r.json()
    assert d["variable_per_year"] == 60000 and d["fixed_per_year"] == 540000
    assert 0 < d["inhand_monthly"] < d["gross_monthly"]
    o = client.post(f"{C}/calc/offers", json={"ctc_a": 500000, "ctc_b": 600000, "variable_pct_b": 30})
    assert o.status_code == 200 and "inhand_difference_monthly" in o.json()
    assert client.post(f"{C}/calc/ctc", json={"annual_ctc": 0}).status_code == 422


def test_income_tax_is_never_estimated():
    from backend.samarthya import calc
    a = calc.ctc(1_000_000)
    b = calc.ctc(1_000_000, income_tax_annual=50_000)
    assert round(a["inhand_per_year_fixed_only"] - b["inhand_per_year_fixed_only"]) == 50_000  # only what the user typed
    assert "Income tax is the figure you type in" in a["assumptions"]


def test_scam_checker_flags_known_patterns_and_never_says_safe(client):
    out = client.post(f"{C}/scam-check", json={"text": FEE}).json()
    ids = {f["id"] for f in out["flags"]}
    assert out["verdict"] == "many_flags" and {"fee", "no_interview", "chat_only", "free_mail"} <= ids
    assert all(f["source"].startswith("https://") for f in out["flags"]) and "1930" in out["help"]["report"]
    clean = client.post(f"{C}/scam-check", json={"text": "Interview for the analyst role is on Monday at our Pune office; bring your CV."}).json()
    assert clean["verdict"] == "none_found" and "does not mean" in clean["summary"]
    assert "genuine" not in clean["verdict"]
    assert client.post(f"{C}/scam-check", json={"text": "short"}).status_code == 422


def test_scam_checker_flags_aicte_lookalike_domain(client):
    out = client.post(f"{C}/scam-check", json={"text": "Offer letter from AICTE, verify at www.aicte-jobs-portal.com now please"}).json()
    assert "impersonation" in {f["id"] for f in out["flags"]}
    ok = client.post(f"{C}/scam-check", json={"text": "Register for the AICTE internship at internship.aicte-india.org later this week"}).json()
    assert "impersonation" not in {f["id"] for f in ok["flags"]}


def test_pasted_scam_text_is_not_stored(client, container):
    secret = "UNIQUE-PASTE-7731 pay registration fee today on whatsapp"
    client.post(f"{C}/scam-check", json={"text": secret})
    import sqlite3
    conn = sqlite3.connect(container.db.path)
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for t in tables:
        for row in conn.execute(f"SELECT * FROM {t}"):
            assert "UNIQUE-PASTE-7731" not in " ".join(map(str, row)), t
