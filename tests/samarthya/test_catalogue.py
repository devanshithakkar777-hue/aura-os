"""The draft catalogue copied from Samarthya stays draft, sourced and honest about its gaps."""
from __future__ import annotations

from backend.samarthya import catalogue
from backend.samarthya.workflow import Actor, WorkflowError, transition

import pytest


def test_seed_files_are_byte_identical_to_samarthya():
    assert catalogue.verify_seed() == []
    assert catalogue.manifest()["origin_commit"].startswith("0fb06f0")


def test_every_row_is_an_unreviewed_draft_with_a_dated_source():
    items = catalogue.load()
    assert len(items) == 906
    assert {i.status for i in items} == {"draft"} and all(i.reviewed_by is None for i in items)
    assert all(i.source is not None and i.last_verified is not None for i in items)
    assert all(i.origin.startswith("samarthya:content/imports/") for i in items)


def test_counts_are_what_samarthya_built_not_padded():
    s = catalogue.summary()
    assert s["counts"]["qualification"] == 722 and s["counts"]["role"] == 127 and s["counts"]["sector"] == 22
    assert s["qualification_catalogue"]["published"] == 0
    assert s["needs_real_source"] == {"qualification": 565}
    assert s["by_status"] == {"draft": 906}


def test_empty_fields_stay_not_yet_verified_never_guessed():
    mbbs = next(i for i in catalogue.by_kind("qualification") if i.slug == "mbbs")
    assert mbbs.data.get("duration_years") is None  # 4.5 years + internship does not fit; left blank as in Samarthya
    assert "duration_years" in catalogue.unverified_fields(mbbs)
    assert "nmc.org.in" in mbbs.source.url  # enrich replaced the source with the council's own page


def test_placeholder_sourced_rows_cannot_enter_review():
    row = next(i for i in catalogue.by_kind("qualification") if "samarthya.example" in i.source.url)
    with pytest.raises(WorkflowError, match="placeholder"):
        transition(row, Actor("me", "Devanshi"), "submit")


def test_opportunities_carry_no_invented_deadlines():
    assert all(not i.data.get("deadline") for i in catalogue.by_kind("opportunity"))


def test_catalogue_api_labels_drafts(client):
    r = client.get("/api/v1/samarthya/catalogue/qualification", params={"q": "mbbs"}).json()
    assert r["total"] >= 1 and "not facts" in r["notice"].lower()
    assert all(i["label"] == "Draft, not reviewed" and i["provenance"]["reviewed"] is False for i in r["items"])
    assert client.get("/api/v1/samarthya/catalogue/unknown").status_code == 404
    assert client.get("/api/v1/samarthya/catalogue").json()["seed_untouched"] is True
