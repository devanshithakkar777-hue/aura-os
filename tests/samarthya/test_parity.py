"""The parity matrix covers every BUILD_STATUS feature and never overstates integration."""
from __future__ import annotations

import re
from pathlib import Path

from backend.samarthya import parity

ROOT = Path(__file__).resolve().parents[2]


def test_matrix_is_valid_and_honest():
    assert parity.validate() == []
    s = parity.summary()
    assert s["pillars"] == 27 and s["verified_windows"] == 0 and s["release_ready"] == 0
    assert "integrated" not in s["by_integration"]


def test_every_partial_row_points_at_an_existing_test():
    for f in parity.FEATURES:
        if f.integration != "none":
            assert (ROOT / f.test).is_file(), f"{f.id}: {f.test}"


def test_all_27_pillars_and_seven_destinations_present():
    origins = {f.origin for f in parity.FEATURES}
    assert {f"P{i}" for i in range(1, 28)} <= origins
    assert {"learn", "explore", "practise", "grow", "live", "connect", "journey"} <= {f.destination for f in parity.FEATURES}


def test_build_status_not_built_items_are_not_claimed():
    not_built = [f for f in parity.FEATURES if f.origin == "not-built"]
    assert len(not_built) >= 19
    assert all(f.samarthya_status in ("not_built", "partial", "human_only") for f in not_built)
    assert all(f.integration == "none" for f in not_built)


def test_doc_matrix_matches_the_data():
    doc = (ROOT / "docs" / "SAMARTHYA_FEATURE_PARITY_MATRIX.md").read_text(encoding="utf-8")
    ids = set(re.findall(r"^\| `([a-z0-9-]+)` \|", doc, re.M))
    assert ids == {f.id for f in parity.FEATURES}, "regenerate with: python scripts/samarthya_parity.py"


def test_capabilities_api(client):
    r = client.get("/api/v1/samarthya/capabilities").json()
    assert r["summary"]["features"] == len(parity.FEATURES)
    assert all(f["release_ready"] is False for f in r["features"])
    learn = client.get("/api/v1/samarthya/capabilities", params={"destination": "learn"}).json()["features"]
    assert learn and all(f["destination"] == "learn" for f in learn)
    ov = client.get("/api/v1/samarthya").json()
    assert len(ov["destinations"]) == 7 and ov["published_items"] == 0


def test_privacy_defaults_deny_and_delete_needs_typed_confirmation(client):
    p = client.get("/api/v1/samarthya/privacy").json()
    assert all(s["shared_with_agents"] == [] for s in p["scopes"]) and p["aggregate_min_k"] == 10
    assert any(s["scope"] == "wellness.samarthya_journal" and s["sensitive"] for s in p["scopes"])
    assert client.post("/api/v1/samarthya/delete", json={"confirm": "yes"}).status_code == 422
    assert client.post("/api/v1/samarthya/delete", json={"confirm": "DELETE SAMARTHYA"}).status_code == 200
    assert client.get("/api/v1/samarthya/export").json()["domain"] == "samarthya"
