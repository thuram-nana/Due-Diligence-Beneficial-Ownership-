# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""An investigation outlives the engine that made its runs. old_engine/ holds three, made by earlier previews: with
engine 5 the invented example with three decisions and a small one with names in several scripts, and with an earlier
copy of engine 6.0.0 a register of 700 people of which nobody said whether it lists each one once."""
import json
import os
import zipfile

import pytest

from sigil_dd import casework, exports, matching, report
from sigil_dd.api import Api, Request
from sigil_dd.util import AppError
from sigil_dd.workspace import Workspace

WHO = "Test Reviewer"
OLD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "old_engine")
TEXTS = {x: json.load(open(os.path.join(os.path.dirname(casework.__file__), "i18n", x + ".json"), encoding="utf-8")) for x in ("en", "fr")}


@pytest.fixture
def api(tmp_path):
    return Api(Workspace(str(tmp_path / "w")))


def bring(api, name, made="engine5.zip"):
    with zipfile.ZipFile(os.path.join(OLD, made)) as z:
        return api.ws.bring_in(z.read(name))


def ask(api, method, path, body=b"", status=200, **q):
    r = api.handle(Request(method, path, q, body if isinstance(body, bytes) else json.dumps(body).encode(), WHO))
    assert r.status == status, r.body[:300]
    return json.loads(r.body)


def result(case, rid):
    return [(m["kind"], m["a"], m["b"], m["p"], m["view"], m["detail"]) for m in case.all("SELECT * FROM matches WHERE run_id=? ORDER BY kind, a, b", rid)]


def test_the_old_run_opens_and_names_its_engine(api):
    cid = bring(api, "example5.sdd")
    case = api.ws.case(cid)
    assert case.verify()["ok"]
    run = ask(api, "GET", f"/api/cases/{cid}")["run"]
    assert run["engine"]["version"] == "5.0.0" and run["engine_now"]["version"] == matching.engine_identity()["version"] == "6.0.0"
    m = casework.match(case, "R1-M1")
    assert m["run"]["engine"]["version"] == "5.0.0" and casework.check_match(case, "R1-M1")["ok"]
    assert exports.gather(case)["ok"]
    html = report.html(case, WHO, {"lang": "en"}).decode()
    assert "ddlink 5.0.0, code " + run["engine"]["code_sha256"][:8] in html and run["engine"]["code_sha256"] in html


def test_the_example_gives_the_same_result_with_the_new_engine(api):
    """What version 6 changed (names in scripts without spelling rules, words written together) does not touch the example."""
    cid = bring(api, "example5.sdd")
    case = api.ws.case(cid)
    again = casework.compare_repeat(case, WHO, "R1", matching.execute(casework.repeat_job(case, "R1")))
    assert again == {"run": "R1", "same": True, "same_engine": False}
    api.ws.wait(ask(api, "POST", f"/api/cases/{cid}/runs", {})["id"])
    run = ask(api, "GET", f"/api/cases/{cid}")["run"]
    assert run["id"] == "R2" and run["engine"]["version"] == "6.0.0" and run["engine_now"] is None
    assert result(case, "R1") == result(case, "R2")
    assert ask(api, "GET", f"/api/cases/{cid}")["counts"]["verdict"]["supported"] == 3 and case.verify()["ok"]      # the decisions hold for the new run


def test_names_in_other_scripts_from_the_old_preview(api):
    cid = bring(api, "scripts5.sdd")
    case = api.ws.case(cid)
    old = {(m["a"], m["b"]) for m in case.all("SELECT a, b FROM matches WHERE run_id='R1'")}
    assert case.verify()["ok"] and {(f"S1-{i}", f"S2-{i}") for i in range(61, 65)} <= old
    with pytest.raises(AppError) as e:
        casework.repeat_job(case, "R1")
    assert e.value.code == "repeat_old_engine"
    api.ws.wait(ask(api, "POST", f"/api/cases/{cid}/runs", {})["id"])
    new = {(m["a"], m["b"]) for m in case.all("SELECT a, b FROM matches WHERE run_id='R2'")}
    assert {(f"S1-{i}", f"S2-{i}") for i in range(61, 65)} <= new and case.verify()["ok"]


def test_two_copies_of_one_version_are_told_apart(api):
    """The number is the same, 6.0.0, the code is not: every place that names an engine names its code too."""
    cid = bring(api, "register6a.sdd", "engine6a.zip")
    case = api.ws.case(cid)
    run = ask(api, "GET", f"/api/cases/{cid}")["run"]
    was, now = run["engine"], run["engine_now"]
    assert case.verify()["ok"] and was["version"] == now["version"] == "6.0.0" and was["code_sha256"][:8] != now["code_sha256"][:8]
    assert casework.match(case, "R1-M1")["run"]["engine"] == was and casework.check_match(case, "R1-M1")["ok"]
    for lang in TEXTS:
        assert all("{engine}" in TEXTS[lang][k] for k in ("h.run", "h.run_repeated_same", "h.run_repeated_differs")) and "{code}" in TEXTS[lang]["m.engine_is"]
        assert "6.0.0, code " + was["code_sha256"][:8] in report.html(case, WHO, {"lang": lang}).decode()
    again = casework.compare_repeat(case, WHO, "R1", matching.execute(casework.repeat_job(case, "R1")))
    assert again == {"run": "R1", "same": False, "same_engine": False}
    api.ws.wait(ask(api, "POST", f"/api/cases/{cid}/runs", {})["id"])
    log = [e["data"]["engine"]["code_sha256"] for e in casework.history(case)["items"] if e["type"] in ("run", "run_repeated")]
    assert log == [now["code_sha256"], now["code_sha256"], was["code_sha256"]] and case.verify()["ok"]


def test_one_shared_birthday_does_not_make_a_register_repeat_people(api):
    """Two different people with close names, born on the same day, among 700 that are listed once each. The earlier copy
    took that for proof that the register repeats people, and matched people inside it."""
    cid = bring(api, "register6a.sdd", "engine6a.zip")
    case = api.ws.case(cid)
    api.ws.wait(ask(api, "POST", f"/api/cases/{cid}/runs", {})["id"])
    old, new = (casework.run_row(case, r)["summary"]["kinds"]["person"]["once"]["S1"] for r in ("R1", "R2"))
    assert old == {"answer": "unknown", "used": False, "how": "learned", "checks": 115, "repeats": 1}
    assert new["used"] is True and new["repeats"] == 1 and new["same_day_by_chance"] >= 0

    name = {r["id"]: r["name"] for r in case.all("SELECT id, name FROM records")}

    def across(r):                                     # shown between the register and the list, weak ones left out: is it the same person?
        ms = [m for m in case.all("SELECT * FROM matches WHERE run_id=? AND view<>'weak'", r) if m["a"][:3] != m["b"][:3]]
        return sum(name[m["a"]] == name[m["b"]] for m in ms), sum(name[m["a"]] != name[m["b"]] for m in ms)
    assert across("R1") == (60, 10) and across("R2") == (60, 1)       # the one left is the pair with close names and one birthday


def test_the_question_about_listing_once_says_what_to_answer():
    for lang, t in TEXTS.items():
        assert "{yes}" in t["src.once_why"] and "{no}" in t["src.once_why"]
        assert t["src.yes"] in t["alert_once_unknown"] and t["src.unknown"] in t["alert_once_unknown"], lang
