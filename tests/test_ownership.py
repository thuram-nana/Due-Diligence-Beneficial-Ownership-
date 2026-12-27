# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The map, the checks, the report and the files saved from it, on the invented example."""
import csv
import io
import json
import re
import zipfile

import pytest

from sigil_dd import casework, example, exports, ownership, report
from sigil_dd.report import e
from sigil_dd.store import CaseFile
from sigil_dd.words import Words, calm
from sigil_dd.workspace import Workspace

WHO = "Test Reviewer"
TWO = re.compile("Nominees|BRISEMOOR|Brisemoor|MERRIVELD|Merriveld")


def decide_all(c, wrong=False):
    while casework.together(c)["groups"]:
        g = casework.together(c)["groups"][0]
        casework.decide_together(c, WHO, g["rule"], g["kind"], [i["id"] for i in g["items"]], "Same number and name")
    for _ in range(80):
        left = casework.matches(c, None, {"count": 1, "verdict": "candidate", "view": "strong,unclear"})["items"]
        if not left:
            return
        a, b = left[0]["records"]
        names = a["name"] + b["name"]
        two = bool(TWO.search(names)) or (not wrong and "Quayside" in names and "Tidewater" in names)
        casework.decide(c, WHO, left[0]["id"], "rejected" if two else "supported", "Read both rows", None)


@pytest.fixture(scope="module")
def blank(tmp_path_factory):
    ws = Workspace(str(tmp_path_factory.mktemp("cases")))
    return ws.copy_out(example.make(ws, WHO, "en"))


@pytest.fixture(scope="module")
def decided(blank, tmp_path_factory):
    p = tmp_path_factory.mktemp("decided") / "right.sdd"
    p.write_bytes(blank)
    c = CaseFile.open(str(p))
    decide_all(c)
    yield c
    c.close()


@pytest.fixture(scope="module")
def wrong(blank, tmp_path_factory):
    """The same, but two companies that own one another were taken for one."""
    p = tmp_path_factory.mktemp("wrong") / "wrong.sdd"
    p.write_bytes(blank)
    c = CaseFile.open(str(p))
    decide_all(c, wrong=True)
    yield c
    c.close()


def by_name(v):
    return {n["name"]: k for k, n in v["nodes"].items()}


# --------------------------------------------------------------------- the map

def test_before_any_decision_nobody_is_joined(blank, tmp_path):
    p = tmp_path / "x.sdd"
    p.write_bytes(blank)
    c = CaseFile.open(str(p))
    v = ownership.view(c)
    assert all(len(n["records"]) == 1 for n in v["nodes"].values())
    assert not v["common"], "a match nobody decided must not place anyone above two companies"
    assert v["maybe"], "what is not settled is drawn beside the map"
    c.close()


def test_people_behind_two_bidders_rest_on_decisions(decided):
    v = ownership.view(decided)
    top = {v["nodes"][x["node"]]["name"]: x for x in v["common"]}
    person = next(x for n, x in top.items() if "Varesko" in n)
    assert len(person["focus"]) == 2
    assert v["nodes"][person["node"]]["roles"], "the public office comes with its source"
    ids = {r["id"] for r in v["nodes"][person["node"]]["records"]}
    joined = [d for d in casework.decisions(decided).values() if d["verdict"] == "supported" and d["a"] in ids and d["b"] in ids]
    assert len(joined) >= len(ids) - 1 and all(d["reason"] and d["actor"] == WHO for d in joined)


def test_shares_multiply_along_the_way(decided):
    v = ownership.view(decided)
    names = {k: n["name"] for k, n in v["nodes"].items()}
    dock = next(c for c in v["chains"] if names[c["start"]].startswith("Dockline"))
    end = next(e for e in dock["ends"] if "Varesko" in names[e["node"]])
    # 70% of the company, 80% of that owner, 75% of that one
    assert end["low"] == pytest.approx(70 * .8 * .75, abs=.01) and end["complete"]


def test_a_circle_is_named_and_not_multiplied(decided):
    v = ownership.view(decided)
    ring = [r for c in v["chains"] for r in c["circles"]]
    assert ring and all(len(r) > 1 for r in ring)
    codes = {g["code"] for g in ownership.checks(decided)["groups"]}
    assert "circle" in codes and "owns_self" not in codes


def test_a_wrong_match_that_makes_a_company_own_itself_is_pointed_out(wrong):
    group = next(g for g in ownership.checks(wrong)["groups"] if g["code"] == "owns_self")
    item = group["items"][0]
    assert group["level"] == "problem" and item["claims"] and item["because"]
    assert casework.match(wrong, item["because"][0]["match"])["verdict"] == "supported", "it leads to the decision to look at again"
    v = ownership.view(wrong)
    k = item["nodes"][0]["id"]
    assert all(r != [k] for c in v["chains"] for r in c["circles"])
    loop = next(x for x in v["picture"]["lines"] if x["id"] == f"{k}>{k}")
    box = next(b for b in v["picture"]["boxes"] if b["id"] == k)
    xs = [float(x) for x in re.findall(r"-?\d+\.?\d*", loop["d"])][::2]
    assert max(xs) > box["x"] + box["w"], "the loop is drawn outside its own box"
    assert b"owns itself" in report.html(wrong, WHO, {"lang": "en"})


@pytest.mark.parametrize("width", [300, 326, 356, 420, 639, 640, 800, 1176, None])
def test_no_two_boxes_overlap_and_a_phone_can_show_the_whole_width(decided, width):
    v = ownership.view(decided, width=width)
    p = v["picture"]
    assert {b["id"] for b in p["boxes"]} == set(v["nodes"]) and {x["id"] for x in p["lines"]} == {e["id"] for e in v["edges"]}
    for i, a in enumerate(p["boxes"]):
        assert a["x"] >= 0 and a["y"] >= 0 and a["x"] + a["w"] <= p["w"] and a["y"] + a["h"] <= p["h"]
        for b in p["boxes"][i + 1:]:
            assert a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"], (a, b)
    if width and width < 640:
        assert max(width, 326) / p["w"] >= .8, "from 360 pixels up, the whole width shows at a size people can read"


def test_long_names_break_where_they_have_a_hyphen():
    assert ownership._wrap("Varesko-Tamm, Elodie", 12, 4) == ["Varesko-", "Tamm, Elodie"]
    assert all(len(x) <= 12 for x in ownership._wrap("Anticonstitutionnellement-Zorg " * 3, 12, 4))
    assert ownership._wrap("", 12, 4) == [""]


def test_the_day_decides_what_is_drawn(decided):
    now, before = ownership.view(decided), ownership.view(decided, day="2010-01-01")
    assert now["day"] != before["day"]
    live = lambda v: {e["id"] for e in v["edges"] if e["live"]}          # noqa: E731
    assert live(now) != live(before)


# -------------------------------------------------------- the report and files

@pytest.mark.parametrize("lang", ["en", "fr"])
def test_every_match_in_the_report_names_records_run_and_reviewer(decided, lang):
    page = report.html(decided, WHO, {"lang": lang}).decode()
    made = casework.decisions(decided).values()
    assert len(made) > 100
    for d in made:
        for x in (d["match_id"], d["a"], d["b"]):
            assert re.search(rf"\b{re.escape(x)}\b", page), x
        assert e(d["reason"]) in page
    assert WHO in page and casework.run_row(decided)["id"] in page
    for s in decided.all("SELECT sha256, name FROM files"):
        assert s["sha256"] in page and e(s["name"]) in page


def test_the_report_stands_alone_and_runs_nothing(decided):
    page = report.html(decided, WHO, {"lang": "en"}).decode()
    assert "<script" not in page.lower() and not re.search(r"\son\w+=", page)
    outside = [u for u in re.findall(r"(?:src|href|url\()=?[\"']?(\w+:[^\"')\s]{0,40})", page) if not u.startswith("data:")]
    assert not outside
    assert "default-src 'none'" in page


def test_a_name_with_code_in_it_is_only_text():
    assert e("<img src=x onerror=alert(1)>") == "&lt;img src=x onerror=alert(1)&gt;"
    assert calm("a\u202eb") == "ab"


@pytest.mark.parametrize("lang,sep", [("en", ","), ("fr", ";")])
def test_the_list_of_decisions_opens_in_a_spreadsheet(decided, lang, sep):
    raw = exports.decisions_csv(decided, {"lang": lang, "matches": "all"})
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=sep))
    assert len(rows) > 50 and len({len(r) for r in rows}) == 1
    assert not any(cell[:1] in "=+@" and cell for r in rows[1:] for cell in r), "no cell may start a formula"


def test_the_evidence_file_repeats_every_decision(decided):
    d = json.loads(exports.evidence(decided, WHO, {"lang": "en"}))
    text = json.dumps(d)
    for x in casework.decisions(decided).values():
        assert f'"{x["match_id"]}"' in text and json.dumps(x["reason"]) in text


def test_exported_ownership_data_keeps_the_original_statements(decided):
    z = zipfile.ZipFile(io.BytesIO(exports.ownership_zip(decided, {"lang": "en"})))
    names = z.namelist()
    assert any(n.endswith(".json") for n in names) and all(not n.startswith("/") and ".." not in n for n in names)
    for n in names:
        if n.endswith(".json"):
            assert isinstance(json.loads(z.read(n)), (list, dict))


# ------------------------------------------------------------------ the words

def test_numbers_and_shares_read_as_each_language_writes_them():
    en, fr = Words("en"), Words("fr")
    assert en.num(1234.5, 1) == "1,234.5"
    assert re.sub(r"\s", " ", fr.num(1234.5, 1)) == "1 234,5"
    assert en.pct(.99999) != "100%", "an estimate is never shown as certain"
    assert "99" in fr.pct(.99999)
    assert Words("xx").num(1) == "1"


def test_nothing_on_the_map_is_drawn_outside_it(blank, decided, tmp_path):
    """An arc between two boxes of the top row was cut off by the edge."""
    p = tmp_path / "one.sdd"
    p.write_bytes(blank)
    c = CaseFile.open(str(p))
    m = casework.matches(c, None, {"count": 1, "verdict": "candidate", "view": "strong,unclear"})["items"][0]
    casework.decide(c, WHO, m["id"], "supported", "Same name and date of birth", None)
    pair = [r["id"] for r in m["records"]]
    for case, focus in ((c, None), (c, pair), (decided, None)):
        for width in (None, 356, 326):
            v = ownership.view(case, focus, None, False, width)
            pic = v["picture"]
            for line in pic["dashes"] + pic["lines"]:
                n = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", line["d"])]
                ys = n[1::2]
                if "C" in line["d"] and "L" not in line["d"]:      # the curve itself, not the points that pull at it
                    y0, y1, y2, y3 = ys[:4]
                    ys = [(1 - t) ** 3 * y0 + 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3 * y3 for t in (i / 20 for i in range(21))]
                assert min(ys) >= 1 and max(ys) <= pic["h"] - 1, (focus, width, line)
    v = ownership.view(c, pair, None, False, 356)
    assert len(v["focus"]) == 1 and len(v["edges"]) == 1       # the two records are one box now, and the arrow of one of them is its arrow
    c.close()
