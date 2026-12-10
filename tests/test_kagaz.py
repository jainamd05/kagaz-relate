"""Smoke tests. Each test builds a throwaway copy of the store, so data/kagaz.rl is untouched.

    pytest -q
"""
from __future__ import annotations

import datetime as dt
import os

import pytest


@pytest.fixture(autouse=True)
def temp_store(tmp_path, monkeypatch):
    monkeypatch.setenv("KAGAZ_DB", str(tmp_path / "test.rl"))
    monkeypatch.setenv("KAGAZ_TODAY", "2026-12-09")
    from kagaz import seed
    seed.build(fresh=True)
    yield


def status(rep, scheme_id):
    return next(s for s in rep["schemes"] if s["id"] == scheme_id)


def test_store_is_single_file():
    from kagaz import db
    assert db.db_path().is_file()


def test_eligibility_verdicts_are_written_as_edges():
    from kagaz import db
    rows = db.run("MATCH (:Student {id:'rahul'})-[:ELIGIBLE_FOR]->(s:Scheme) RETURN collect(s.id) AS ids")
    assert rows[0]["ids"] == ["sc_postmatric"]
    rows = db.run("""MATCH (:Student {id:'aisha'})-[r:NOT_ELIGIBLE_FOR]->(:Scheme {id:'aicte_pragati'})
                     RETURN r.failed AS failed""")
    assert rows[0]["failed"] == ["c_pr_year"]


def test_or_group_picks_the_fastest_income_proof():
    from kagaz import planner
    rep = planner.report("priya")
    todo = {t["doc"]: t for t in rep["to_get"]}
    # expired income certificate is renewed through the 1-day self-declaration, not the 7-day Talathi report
    assert "self_declaration" in todo and "talathi_report" not in todo
    assert todo["income_cert"]["start_day"] == 1 and todo["income_cert"]["ready_day"] == 16
    assert todo["income_cert"]["replaces_expired"] is True


def test_critical_chain_and_deadline_status():
    from kagaz import planner
    rahul = status(planner.report("rahul"), "sc_postmatric")
    assert rahul["critical_path"] == ["domicile", "caste_cert", "caste_validity"]
    assert rahul["status"] == "tight" and rahul["ready_on"] == "2027-01-24"
    aisha = status(planner.report("aisha"), "aicte_saksham")
    assert aisha["status"] == "not_possible"


def test_receipt_is_enough_for_caste_validity():
    from kagaz import planner
    todo = {t["doc"]: t for t in planner.report("rahul")["to_get"]}
    assert todo["caste_validity"]["receipt_only"] is True
    assert todo["caste_validity"]["ready_day"] == todo["caste_validity"]["start_day"] + 1


def test_marking_a_document_updates_the_plan():
    from kagaz import planner
    before = status(planner.report("aisha"), "aicte_saksham")["ready_on"]
    planner.set_holding("aisha", "disability_cert", True)
    after = status(planner.report("aisha"), "aicte_saksham")["ready_on"]
    assert dt.date.fromisoformat(after) < dt.date.fromisoformat(before)


def test_why_uses_shortest_paths_with_sources():
    from kagaz import planner
    paths = planner.why("priya", "ration_card")
    assert paths and all(p["chain"][-1] == "Ration card" for p in paths)
    assert all(src for p in paths for src in p["sources"])


def test_ask_cites_or_refuses():
    from kagaz import ask
    ok = ask.route("priya", "Why do I need the ration card?")
    assert ok["citations"]
    no = ask.route("priya", "What's the capital of France?")
    assert no["answer"] == ask.REFUSAL and not no["citations"]


def test_read_only_store_refuses_writes():
    from kagaz import db
    with pytest.raises(Exception):
        db.run("MATCH (s:Scheme) DETACH DELETE s", read_only=True)
