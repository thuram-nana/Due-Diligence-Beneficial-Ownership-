# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""How many matches wait for a decision: every screen and every saved file must give one number.
Found in a browser: after one decision the menu said 174, and the saved report and list said 175."""
import csv
import io
import json
import re

import pytest

from sigil_dd import casework, example, exports, matching, ownership, report
from sigil_dd.api import Api, Request
from sigil_dd.words import Words
from sigil_dd.workspace import Workspace

WHO = "Test Reviewer"


@pytest.fixture()
def app(tmp_path):
    ws = Workspace(str(tmp_path))
    return Api(ws), example.make(ws, WHO, "en")


def ask(app, path="", **query):
    r = app[0].handle(Request("GET", f"/api/cases/{app[1]}{path}" if path is not None else "/api/cases", {k: str(v) for k, v in query.items()}, b"", WHO))
    assert r.status == 200, r.body[:200]
    return r.body


def one_number(app):
    """Ask every place, in both languages, and give the number of matches waiting and the counts by standing."""
    case = app[0].ws.case(app[1])
    data = json.loads(ask(app))
    n, v = data["counts"]["to_review"], data["counts"]["verdict"]
    got = {"first screen": next(c["to_review"] for c in json.loads(ask(app, None))["cases"] if c["id"] == app[1])}
    m = json.loads(ask(app, "/matches", verdict="candidate", view="strong,unclear", count=1))
    got["list"], got["filter, standing"], got["filter, evidence"] = m["total"], m["facets"]["verdict"]["candidate"], m["facets"]["view"]["strong"] + m["facets"]["view"]["unclear"]
    got["checks"] = sum(i["n"] for g in ownership.checks(case)["groups"] if g["code"] == "to_review" for i in g["items"])
    for lang in ("en", "fr"):
        t = Words(lang).t
        for which in ("", "all"):
            page = re.sub(r"\s", " ", report.html(case, WHO, {"lang": lang, "matches": which}).decode())
            say = lambda key, k: re.sub(r"\s", " ", report.e(t(key, n=k)))                                       # noqa: E731
            some = re.compile("|".join({re.escape(say("rep.s_open", 999)).replace("999", r"([\d,  ]+)"), re.escape(say("rep.s_open", 1)).replace("1", "(1)", 1)}))
            said = [int(re.sub(r"\D", "", "".join(filter(None, x.groups())))) for x in some.finditer(page)]
            assert len(said) <= 1
            got[f"report {lang} {which}"] = said[0] if said else 0
            assert say("rep.g_open", n) in page or not n, "the heading above those matches"
            items = exports.gather(case, which == "all")["items"]
            shown = t("rep.s_matches", n=len(items), **{k: v[k] for k in ("supported", "rejected", "inconclusive")}, follow=sum(i["group"] == "follow" for i in items))
            assert re.sub(r"\s", " ", report.e(shown)) in page, "decided matches count the same in the app and in the report"
            assert len(items) == sum(sum(i["group"] == k for i in items) for k in ("open", "behind", "weak", "follow", "single", "together"))
            rows = list(csv.DictReader(io.StringIO(exports.decisions_csv(case, {"lang": lang, "matches": which}).decode("utf-8-sig")), delimiter=";" if lang == "fr" else ","))
            assert len(rows) == len(items)
            weak = sum(i["group"] == "weak" for i in items)
            got[f"list file {lang} {which}"] = sum(r[t("csv.standing")] == t("verdict.candidate") for r in rows) - weak
            got[f"evidence {lang} {which}"] = json.loads(exports.evidence(case, WHO, {"lang": lang, "matches": which}))["check"]["to_review"]
    assert set(got.values()) == {n}, (n, got)
    return n, v


def test_one_decision_leaves_one_number_everywhere(app):
    case = app[0].ws.case(app[1])
    assert one_number(app)[0] == 176
    first = casework.matches(case, None, {"count": 1})["items"][0]
    casework.decide(case, WHO, first["id"], "supported", "Same birth date and same name")
    n, v = one_number(app)
    assert (n, v["supported"]) == (174, 1)                                    # 176, less the one decided, less one that now asks the same as another
    behind = [m for m in casework.matches(case, None, {"count": 200})["items"] if m["behind"]]
    assert len(behind) == 1
    m = casework.match(case, behind[0]["id"])
    assert m["behind"] == behind[0]["behind"] and m["verdict"] == "candidate" and not m["follows"]
    casework.decide(case, WHO, m["behind"], "rejected", "Two people")         # deciding the stronger one settles it, as the texts say
    m = casework.match(case, m["id"])
    assert m["follows"] == "rejected" and m["behind"] is None
    n, v = one_number(app)
    assert (n, v["supported"], v["rejected"]) == (173, 1, 1)


def test_the_number_holds_all_the_way_to_nothing_left(app):
    case, seen = app[0].ws.case(app[1]), []
    for g in (casework.together(case)["groups"][0], casework.together(case)["groups"][-1]):
        now = next(x for x in casework.together(case)["groups"] if (x["rule"], x["kind"]) == (g["rule"], g["kind"]))
        casework.decide_together(case, WHO, now["rule"], now["kind"], [i["id"] for i in now["items"]], "Same number and name")
        seen.append(one_number(app)[0])
    verdicts = ["inconclusive", "supported", "rejected", "supported"]
    while left := casework.matches(case, None, {"count": 1, "verdict": "candidate", "view": "strong,unclear"})["items"]:
        casework.decide(case, WHO, left[0]["id"], verdicts[len(seen) % 4], "Read both rows")
        seen.append(casework.matches(case, None, {"count": 1})["counts"]["to_review"])
        if len(seen) % 12 == 0:
            assert one_number(app)[0] == seen[-1]
    assert one_number(app)[0] == 0 and seen == sorted(seen, reverse=True) and len(set(seen)) == len(seen), "each decision brings the number down"


def test_decisions_from_an_earlier_run_count_the_same(app):
    """A second run that no longer finds a decided match: the decision still stands, on the screens as in the report."""
    case = app[0].ws.case(app[1])
    low = casework.matches(case, None, {"count": 200, "verdict": "candidate", "view": "strong,unclear", "kind": "person"})["items"][-2:]
    for m, verdict in zip(low, ("supported", "rejected")):
        casework.decide(case, WHO, m["id"], verdict, "Read both rows")
    job = casework.job(case,{"kinds": ["entity"], "threshold": None, "different_ids_exclude": False})
    casework.save_run(case, WHO, job, matching.execute(job))
    n, v = one_number(app)
    assert v["supported"] == 1 and v["rejected"] == 1 and n > 0
    kept = casework.matches(case, None, {"count": 200, "verdict": "supported"})["items"]
    assert [m["id"] for m in kept] == [low[0]["id"]]
    last = casework.match(case, low[0]["id"])["decisions"][0]["seq"]
    casework.decide(case, WHO, low[0]["id"], "candidate", "Taken back", last)
    assert one_number(app)[1]["supported"] == 0
