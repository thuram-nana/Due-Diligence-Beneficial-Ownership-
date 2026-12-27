# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The path from files to decisions, on the invented example."""
import json
import math
import sqlite3

import pytest

from sigil_dd import casework, example
from sigil_dd.store import CaseFile
from sigil_dd.util import AppError
from sigil_dd.workspace import Workspace

WHO = "Test Reviewer"


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    ws = Workspace(str(tmp_path_factory.mktemp("cases")))
    cid = example.make(ws, WHO, "en")
    return ws, cid


@pytest.fixture
def case(made, tmp_path):
    """A fresh copy of the example for each test."""
    ws, cid = made
    p = tmp_path / "copy.sdd"
    p.write_bytes(ws.copy_out(cid))
    c = CaseFile.open(str(p))
    yield c
    c.close()


def find(case, a, b):
    """The match between two names, whatever its strength."""
    got = [m for m in casework.matches(case, None, {"count": 200})["items"]
           if {a, b} == {m["records"][0]["name"], m["records"][1]["name"]}]
    assert got, (a, b)
    return got[0]


def test_example_reads_as_intended(case):
    s = casework.sources(case)
    assert [x["format"] for x in s] == ["xlsx", "csv", "csv", "bods", "csv"]
    assert all(not x["stats"]["notes"] for x in s)
    assert s[3]["stats"]["check"]["errors"] == 1 and s[3]["stats"]["check"]["groups"][0]["code"] == "rule_entity_as_beneficial_owner"
    assert case.meta("case")["invented"] is True
    cols = {c: m["to"] for c, m in s[2]["mapping"]["columns"].items()}
    assert cols == {"Company number": "company_id", "Company name": "company", "Name": "name", "Type": "kind", "Date of birth": "dob", "Nationality": "country",
                    "Address": "address", "Position": "role", "Shares %": "share", "From": "start", "To": "end"}


def test_every_match_can_be_followed_to_its_files(case):
    """The release rule: source records, matching logic, configuration and decision, for each match shown."""
    all_ = [r["id"] for r in case.all("SELECT id FROM matches ORDER BY n")]
    assert len(all_) > 100
    head = case.head()["hash"]
    for mid in all_:
        m = casework.match(case, mid)
        total = sum(s[2] for s in m["detail"]["steps"])
        assert abs(1 / (1 + math.exp(-total)) - m["p"]) < 1e-5
        assert not [s for s in m["detail"]["steps"] if s[0] == "other" and abs(s[2]) > 1e-3]
        assert m["config"] and m["run"]["engine"]["code_sha256"] and m["run"]["input_hash"] and m["threshold"]
        for r in m["records"]:
            assert r["where"] and m["sources"][r["source"]]["file_sha"]
        assert m["verdict"] == "candidate" and m["decisions"] == []
    for mid in all_[::23]:
        got = casework.check_match(case, mid)
        assert got["ok"], got
    assert case.head()["hash"] == head              # looking changes nothing


def test_decision_and_history(case):
    m = find(case, "E. Varesko Tamm", "Varesko-Tamm, Elodie")
    with pytest.raises(AppError, match="reason_needed"):
        casework.decide(case, WHO, m["id"], "supported", " ")
    with pytest.raises(AppError, match="reviewer_needed"):
        casework.decide(case, "", m["id"], "supported", "same birth date")
    done = casework.decide(case, WHO, m["id"], "supported", "Same date of birth and address")
    assert done["verdict"] == "supported"
    with pytest.raises(AppError, match="decision_changed"):
        casework.decide(case, "Someone Else", m["id"], "rejected", "I had the old page open")
    last = done["decisions"][0]["seq"]
    done = casework.decide(case, "Someone Else", m["id"], "rejected", "On reflection, two people", last)
    assert [d["verdict"] for d in done["decisions"]] == ["rejected", "supported"] and done["decisions"][0]["replaces"] == last
    assert case.verify()["ok"]


def test_what_follows_from_decisions(case):
    a = find(case, "E. Varesko Tamm", "Varesko-Tamm, Elodie")
    b = find(case, "E. Varesko Tamm", "Élodie VARESKO")
    c = find(case, "Varesko-Tamm, Elodie", "Élodie VARESKO")
    casework.decide(case, WHO, a["id"], "supported", "same birth date")
    casework.decide(case, WHO, b["id"], "supported", "same name and year")
    m = casework.match(case, c["id"])
    assert m["verdict"] == "candidate" and m["follows"] == "supported" and {x["match_id"] for x in m["because"]} == {a["id"], b["id"]}
    casework.decide(case, WHO, b["id"], "rejected", "changed my mind", casework.match(case, b["id"])["decisions"][0]["seq"])
    m = casework.match(case, c["id"])
    assert m["follows"] == "rejected" and [x["verdict"] for x in m["because"]] == ["supported", "rejected"]
    casework.decide(case, WHO, c["id"], "supported", "a clash on purpose")
    assert casework.Identity(casework.decisions(case)).clashes() == [(b["a"], b["b"])]
    assert casework.match(case, b["id"])["clash"]


def test_together_needs_only_what_is_needed(case):
    before = casework.matches(case, None, {})["counts"]["to_review"]
    while groups := casework.together(case)["groups"]:
        g = groups[0]
        for x in g["items"]:
            m = casework.match(case, x["id"])
            lv = {s[0]: s[1] for s in m["detail"]["steps"]}
            assert m["view"] == "strong" and lv["name"] in ("exact", "strong") and (lv["ids"] == "agree" or lv["dob"] == "exact")
        n = casework.decide_together(case, WHO, g["rule"], g["kind"], [x["id"] for x in g["items"]], "Same number and name")
        assert n == len(g["items"])
        with pytest.raises(AppError, match="decision_changed"):
            casework.decide_together(case, WHO, g["rule"], g["kind"], [g["items"][0]["id"]], "again")
    c = casework.matches(case, None, {})["counts"]
    assert c["to_review"] < before / 4 and c["verdict"]["supported"] > 60
    d = casework.match(case, g["items"][0]["id"])["decisions"][0]
    assert d["together"] == {"rule": g["rule"], "n": len(g["items"])}
    assert case.verify()["ok"]


def test_together_respects_a_rejection(case):
    g = next(x for x in casework.together(case)["groups"] if x["kind"] == "person")
    x = g["items"][0]
    casework.decide(case, WHO, x["id"], "rejected", "Two people, both known to me")
    left = [i for y in casework.together(case)["groups"] for i in y["items"]]
    who = casework.Identity({**casework.decisions(case), **{(i["a"]["id"], i["b"]["id"]): {"verdict": "supported"} for i in left}})
    assert not who.same(x["a"]["id"], x["b"]["id"]) and not who.clashes()


def test_same_name_is_not_same_person(case):
    """Two people called Jonas Merriveld, 22 years apart: shown, and not as strong evidence."""
    m = find(case, "Jonas Merriveld", "Jonas MERRIVELD")
    assert m["view"] != "strong"
    assert dict((s[0], s[1]) for s in casework.match(case, m["id"])["detail"]["steps"])["dob"] == "conflict"


@pytest.mark.parametrize("sql, what", [
    ("UPDATE decisions SET verdict='rejected'", "decision"), ("UPDATE events SET actor='Nobody' WHERE seq=3", "history"),
    ("DELETE FROM events WHERE seq=2", "history"), ("UPDATE records SET name='Someone Else' WHERE id='S3-5'", "source"),
    ("UPDATE matches SET detail=replace(detail, '0.', '0.9') WHERE n=1", "run"), ("UPDATE files SET content=content || x'00' WHERE rowid=1", "file"),
    ("DELETE FROM decisions", "decision"), ("UPDATE source_about SET about=replace(about,'yes','no')", "source"),
    ("UPDATE meta SET value=replace(value,'invented','real') WHERE key='case'", "case")])
def test_tampering_shows(case, sql, what):
    casework.decide(case, WHO, find(case, "E. Varesko Tamm", "Varesko-Tamm, Elodie")["id"], "supported", "same birth date")
    if "meta" not in sql:
        with pytest.raises(sqlite3.DatabaseError):
            case.db.execute(sql)                    # the file itself refuses
    path = case.path
    db = sqlite3.connect(path)                      # someone with the file goes round that
    saved = db.execute("SELECT sql FROM sqlite_master WHERE type='trigger'").fetchall()
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall():
        db.execute(f"DROP TRIGGER {name}")
    db.execute(sql)
    for (s,) in saved:
        db.execute(s)
    db.commit()
    db.close()
    again = CaseFile.open(path)
    v = again.verify()
    again.close()
    assert not v["ok"] and what in {p["what"] for p in v["problems"]}


def test_foreign_files_are_refused(tmp_path):
    ws = Workspace(str(tmp_path / "w"))
    p = tmp_path / "x.db"
    db = sqlite3.connect(p)
    db.execute("CREATE TABLE t(a)")
    db.commit()
    db.close()
    for data, code in ((b"not a database at all", "case_not_ours"), (p.read_bytes(), "case_not_ours")):
        with pytest.raises(AppError, match=code):
            ws.bring_in(data)
    assert ws.list() == [] and not list((tmp_path / "w").iterdir())


def test_file_with_added_trigger_is_refused(case, tmp_path):
    db = sqlite3.connect(case.path)
    db.execute("CREATE TRIGGER evil AFTER INSERT ON meta BEGIN SELECT 1; END")
    db.commit()
    db.close()
    with pytest.raises(AppError, match="case_not_ours"):
        CaseFile.open(case.path)


def test_repeat_gives_the_same_result(made):
    ws, cid = made
    c = ws.case(cid)
    j = ws.wait(ws.start(cid, casework.repeat_job(c, "R1"), lambda r: {"repeat": casework.compare_repeat(c, WHO, "R1", r)})["id"])
    assert j["repeat"] == {"run": "R1", "same": True, "same_engine": True}


def test_source_changes_make_the_run_old(case):
    assert casework.matches(case, None, {})["current"]
    casework.describe_source(case, WHO, "S5", {"set_aside": True, "set_aside_reason": "wrong country"})
    assert not casework.matches(case, None, {})["current"]
    casework.describe_source(case, WHO, "S5", {"set_aside": False})
    assert casework.matches(case, None, {})["current"]


def test_a_failed_change_leaves_nothing(case):
    head = case.head()
    n = case.value("SELECT COUNT(*) FROM records")
    with pytest.raises(AppError, match="once_needed"):
        casework.add_source(case, WHO, "more.csv", b"Name,Country\nAnn Example,Novaria\nBo Example,Novaria\n", None, None, {"name": "More", "kind": "list"})
    assert case.head() == head and case.value("SELECT COUNT(*) FROM records") == n


def test_example_in_french_differs_only_in_words(tmp_path, made):
    ws = Workspace(str(tmp_path))
    c = ws.case(example.make(ws, WHO, "fr"))
    en = made[0].case(made[1])
    assert "inventé" in c.meta("case")["title"]
    assert casework.run_row(c)["result_hash"] != "" and json.dumps(casework.matches(c, None, {"count": 200})["items"]) == \
        json.dumps(casework.matches(en, None, {"count": 200})["items"])
