# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Files that are wrong, broken or meant to do harm. Each is read properly or refused in
plain words. None may crash the app, lose rows without saying so, or run anything."""
import csv
import io
import json
import os
import random
import sqlite3
import struct
import zipfile

import pytest

from sigil_dd import casework, example, exports, ownership, readers, report
from sigil_dd.api import Api, Request
from sigil_dd.store import CaseFile
from sigil_dd.util import AppError
from sigil_dd.workspace import Workspace

TEXTS = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sigil_dd", "i18n", "en.json"), encoding="utf-8"))
WHO = "Test Reviewer"
HEAD = "Name,Date of birth,Nationality\n"


@pytest.fixture
def api(tmp_path):
    return Api(Workspace(str(tmp_path / "w")))


def ask(api, method, path, body=b"", status=200, **query):
    r = api.handle(Request(method, path, {k: str(v) for k, v in query.items()}, body if isinstance(body, bytes) else json.dumps(body).encode(), WHO))
    out = json.loads(r.body) if r.type.startswith("application/json") else r.body
    assert r.status == status, (r.status, str(out)[:300])
    if status >= 400:
        assert "err." + out["error"] in TEXTS, out
    return out


def new(api, title="t"):
    return ask(api, "POST", "/api/cases", {"title": title})["id"]


def bring(api, cid, name, data, about=None, mapping=None):
    up = ask(api, "POST", f"/api/cases/{cid}/uploads", data, name=name)
    got = ask(api, "POST", f"/api/cases/{cid}/sources", {"upload": up["upload"], "mapping": mapping or up.get("suggested"), "sheet": (up.get("reading") or {}).get("sheet"),
                                                         "about": {"name": name, "once_person": "no", "once_entity": "no", **(about or {})}})
    return up, got["source"]


def names(api, cid):
    return [r["name"] for r in ask(api, "GET", f"/api/cases/{cid}/records", count=200)["items"]]


# ------------------------------------------------------------ what must be refused

def xlsx(sheet="", workbook=None, extra=None, compress=zipfile.ZIP_DEFLATED):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    parts = {"xl/workbook.xml": workbook or f'<workbook {ns} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="A" sheetId="1" r:id="rId1"/></sheets></workbook>',
             "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
             "xl/worksheets/sheet1.xml": f"<worksheet {ns}><sheetData>{sheet}</sheetData></worksheet>", **(extra or {})}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compress) as z:
        for k, v in parts.items():
            z.writestr(k, v)
    return out.getvalue()


ROW = '<row r="1"><c r="A1" t="inlineStr"><is><t>Name</t></is></c><c r="B1" t="inlineStr"><is><t>Date of birth</t></is></c></row>'
BOMB = '<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;"><!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;">]><worksheet>&c;</worksheet>'
REFUSED = {
    "nothing": (b"", "file_empty"), "only spaces": (b"  \n \n", "file_empty"), "only a mark": (b"\xef\xbb\xbf", "file_empty"),
    "only a header": (HEAD.encode(), "file_no_rows"), "commas only": (b",,,\n,,,\n", "file_empty"),
    "a program": (b"MZ\x90\x00\x03" + b"\x00" * 500, "file_unknown"), "utf-16 without its mark": ("Name;Born\nAda;1970\n".encode("utf-16-le"), "file_unknown"),
    "a quote that never closes": (b'Name,Born\nAda,1970\n"Bola,1971\nChidi,1972\nDede,1973\n', "file_open_quote"),
    "too many rows": (b"Name\n" + b"A\n" * 20_001, "file_too_many_rows"), "too many columns": ((",".join(f"c{i}" for i in range(201)) + "\n" + "x," * 200 + "\n").encode(), "file_too_many_columns"),
    "too large": (b"Name\n" + b"A" * 50_000_001, "file_too_large"),
    "a list of numbers": (b"[1,2,3]", "json_not_records"), "a list of lists": (b'[["a"],["b"]]', "json_not_records"), "an empty list": (b"[]", "json_not_records"),
    "not a number": (b'[{"name": NaN}]', "file_unreadable"), "a bad second line": (b'{"name":"A"}\n{"name":\n', "file_bad_line"),
    "deep json": (b'{"a":' * 5000 + b"1" + b"}" * 5000, "file_unreadable"),
    "a word file": (xlsx(extra={"word/document.xml": "<x/>"}).replace(b"xl/workbook.xml", b"xx/workbook.xml"), "file_unknown"),
    "a cut excel file": (xlsx(ROW)[:300], "file_unreadable"), "an excel file with entities": (xlsx(extra={"xl/worksheets/sheet1.xml": BOMB}), "file_unsafe"),
    "entities in another encoding": (xlsx(extra={"xl/worksheets/sheet1.xml": ('<?xml version="1.0" encoding="utf-16"?>' + BOMB).encode("utf-16")}), "file_unsafe"),
    "entities behind a code page": (xlsx(extra={"xl/worksheets/sheet1.xml": b'<?xml version="1.0" encoding="cp037"?>' + BOMB.encode("cp037")}), "file_unsafe"),
    "an excel bomb": (xlsx(extra={"xl/media/x.bin": b"\0" * 310_000_000}), "file_unsafe"), "an excel file without a sheet": (xlsx(workbook="<workbook/>"), "file_no_sheet"),
    "broken xml": (xlsx("<row"), "file_unreadable"), "a password": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"E\0n\0c\0r\0y\0p\0t\0e\0d\0" * 40, "file_old_excel")}


@pytest.mark.parametrize("case", REFUSED, ids=str)
def test_refused_in_plain_words(api, case):
    data, code = REFUSED[case]
    cid = new(api)
    out = ask(api, "POST", f"/api/cases/{cid}/uploads", data, status=400, name="file.csv")
    assert out["error"] == code
    if case == "a quote that never closes":
        assert out["params"]["line"] == 3
    assert ask(api, "GET", f"/api/cases/{cid}")["sources"] == [] and ask(api, "GET", f"/api/cases/{cid}/verify")["ok"]


def test_missing_and_impossible_columns(api):
    cid = new(api)
    up = ask(api, "POST", f"/api/cases/{cid}/uploads", b"Colour,Size\nred,3\nblue,4\n", name="a.csv")
    for mapping, code in (("x", "mapping_bad"), ({"rows": "people", "columns": {}}, "mapping_no_name"),
                          ({"rows": "people", "columns": {"Nope": {"to": "name"}}}, "mapping_bad"), ({"rows": "people", "columns": {"Colour": {"to": "__class__"}}}, "mapping_bad"),
                          ({"rows": "column", "columns": {"Colour": {"to": "name"}}}, "mapping_no_kind"), ({"rows": "people", "columns": {"Colour": {"to": "name"}, "Size": {"to": "share"}}}, "mapping_no_company"),
                          ({"rows": "people", "columns": {"Colour": "name"}}, "mapping_bad"), ({"rows": "people", "columns": [1]}, "mapping_bad")):
        r = api.handle(Request("POST", f"/api/cases/{cid}/sources", {}, json.dumps({"upload": up["upload"], "mapping": mapping, "about": {"name": "x", "once_person": "no", "once_entity": "no"}}).encode(), WHO))
        assert r.status in (400, 422), (mapping, r.body)
        if code:
            assert json.loads(r.body)["error"] == code, mapping


# ------------------------------------------------------------- what must be read right

READ = {
    "semicolons": ("Name;Date of birth;Nationality\nAda, Lady;1815-12-10;GB\n", ["Ada, Lady"]), "tabs": ("Name\tDate of birth\nAda\t1815\n", ["Ada"]), "bars": ("Name|Date of birth\nAda|1815\n", ["Ada"]),
    "excel's hint": ("sep=;\nName;Date of birth\nAda;1815\n", ["Ada"]), "old mac lines": ("Name,Date of birth\rAda,1815\rBola,1900\r", ["Ada", "Bola"]),
    "commas in quotes": ('Name;Remark\n"Ada; Lady";a,b,c\nBola;d,e,f\n', ["Ada; Lady", "Bola"]), "blank lines": ("\n\n" + HEAD + "\nAda,1815,GB\n\n\nBola,1900,NG\n", ["Ada", "Bola"]),
    "a title above": ("Extract of the register\nMade on 1 May 2026\n\n" + HEAD + "Ada,1815,GB\nBola,1900,NG\n", ["Ada", "Bola"]), "short rows": (HEAD + "Ada\nBola,1900\n", ["Ada", "Bola"]),
    "one column": ("Name\nAda\nBola\n", ["Ada", "Bola"]), "line breaks in a cell": ('Name,Address\nAda,"1 Road\nTown"\nBola,x\n', ["Ada", "Bola"]),
    "scripts": (HEAD + '<script>alert(1)</script>,1970,GB\n"""><img src=x onerror=alert(1)>",1971,GB\n', ["<script>alert(1)</script>", '"><img src=x onerror=alert(1)>']),
    "formulas": (HEAD + "=1+1,1970,GB\n\"=HYPERLINK(\"\"http://x\"\",\"\"y\"\")\",1971,GB\n@SUM(A1),1972,GB\n", ["=1+1", '=HYPERLINK("http://x","y")', "@SUM(A1)"]),
    "accents": (HEAD + "Zoé Ngô Bà Đặng,1970,CM\nŁukasz Żółć,1971,PL\n", ["Zoé Ngô Bà Đặng", "Łukasz Żółć"]), "arabic": (HEAD + "محمد عبد الله,1970,EG\nنور,1971,EG\n", ["محمد عبد الله", "نور"]),
    "chinese": (HEAD + "王小明,1970,CN\n李娜,1971,CN\n", ["王小明", "李娜"]), "cyrillic and hebrew": (HEAD + "Иван Петров,1970,RU\nדוד לוי,1971,IL\n", ["Иван Петров", "דוד לוי"]),
    "marks that turn the text round": (HEAD + "\u202egnirtS lived,1970,GB\n\u2067abc\u2069,1971,GB\n", ["gnirtS lived", "abc"]), "faces": (HEAD + "👩🏽‍⚖️ Ada,1970,GB\n", ["👩🏽‍⚖️ Ada"])}


@pytest.mark.parametrize("case", READ, ids=str)
def test_read_as_written(api, case):
    text, want = READ[case]
    for enc in ("utf-8", "utf-8-sig", "utf-16"):
        cid = new(api)
        up, src = bring(api, cid, "file.csv", text.encode(enc))
        assert names(api, cid) == want, enc
        if case == "a title above":
            assert up["notes"] == [["note_lines_above", {"n": 2}]]
            assert ask(api, "GET", f"/api/cases/{cid}/records")["items"][0]["where"] == [{"row": 5}]
        g = exports.gather(api.ws.case(cid))
        assert not exports.reread(api.ws.case(cid)) and g["ok"]


def test_hidden_characters_are_told_and_kept_in_the_original(api):
    cid = new(api)
    up, src = bring(api, cid, "f.csv", (HEAD + "\u202eA\u00adda,1970,GB\nBola,1970,GB\n").encode())
    assert ["note_hidden_marks", {"n": 1}] in up["notes"]
    r = ask(api, "GET", f"/api/cases/{cid}/records/S1-1")["record"]
    assert r["name"] == "Ada" and r["raw"]["Name"] == "\u202eA\u00adda"


def test_month_first_dates(api):
    cid = new(api)
    _, src = bring(api, cid, "f.csv", (HEAD + "Ada,02/06/1980,US\nBola,06/25/1981,US\nChidi,1982,US\n").encode())
    assert [r["fields"]["dob"] for r in ask(api, "GET", f"/api/cases/{cid}/records")["items"]] == ["1980-02-06", "1981-06-25", "1982"]
    assert any(n[0] == "note_month_first" for n in src["stats"]["notes"])
    cid = new(api)
    bring(api, cid, "f.csv", (HEAD + "Ada,02/06/1980,US\nBola,25/06/1981,US\n").encode())
    assert ask(api, "GET", f"/api/cases/{cid}/records")["items"][0]["fields"]["dob"] == "02/06/1980"


SCRIPTS = [("王小明", "王小明", "exact"), ("דוד לוי", "דוד לוי", "exact"), ("김민준", "김민준", "exact"), ("राम कुमार", "राम कुमार", "exact"), ("นภา สุขใจ", "นภา สุขใจ", "exact"), ("გიორგი ბერიძე", "გიორგი ბერიძე", "exact"),
           ("محمد عبد الله الحسني", "محمد عبد الله الحسني", "exact"), ("Иван Петров", "Ivan Petrov", "exact"), ("王小明", "李建国", "other"), ("דוד לוי", "משה כהן", "other"), ("山田太郎", "Taro Yamada", "other")]


def test_names_in_any_script_are_compared(api):
    """Equal names are equal in every script. The engine alone reads Chinese or Hebrew as empty."""
    from sigil_dd import matching
    rnd = random.Random(3)
    fill = [("".join(rnd.choice("bdklmnrst") + rnd.choice("aeiou") for _ in range(3)).title() + " " + "".join(rnd.choice("bdklmnrst") + rnd.choice("aeiou") for _ in range(3)).title(), f"{rnd.randrange(1940, 2000)}-0{rnd.randrange(1, 9)}-1{rnd.randrange(9)}") for _ in range(120)]
    for k in (0, 1):
        if k == 0:
            cid = new(api)
        rows = [f"{n},{d},GB" for n, d in fill] + [f"{p[k]},1970-0{i % 9 + 1}-2{i % 9},GB" for i, p in enumerate(SCRIPTS)]
        _, src = bring(api, cid, f"{k}.csv", (HEAD + "\n".join(rows) + "\n" * (k + 1)).encode())
        assert next(n[1]["n"] for n in src["stats"]["notes"] if n[0] == "note_script") >= 8
    case = api.ws.case(cid)
    api.ws.wait(ask(api, "POST", f"/api/cases/{cid}/runs", {})["id"])
    for i, (a, b, want) in enumerate(SCRIPTS):
        m = case.one("SELECT id FROM matches WHERE a=? AND b=?", f"S1-{121 + i}", f"S2-{121 + i}")
        if m:
            d = casework.match(case, m["id"])["detail"]
            assert dict((s[0], s[1]) for s in d["steps"])["name"] == want, (a, b, d["steps"])
            assert any(o["kind"] == "script" for o in d["objections"]) == (a == "山田太郎"), (a, b)
            assert all(x in a.lower() or x not in d["read"][0]["name"] for x in d["read"][0]["name"].split() if not x.isascii())
        else:
            assert want == "other", (a, b)
    assert exports.gather(case)["ok"] and matching.engine_identity()["name"] == "ddlink"


def test_western_text_without_a_mark(api):
    cid = new(api)
    up, _ = bring(api, cid, "f.csv", (HEAD + "Zoé Müller,1970,FR\n").encode("cp1252"))
    assert up["reading"]["encoding"] == "windows-1252" and names(api, cid) == ["Zoé Müller"]


def test_same_names_twice_in_the_header(api):
    cid = new(api)
    up = ask(api, "POST", f"/api/cases/{cid}/uploads", b"Name,Name,,Name\nAda,Bola,x,Chidi\n", name="a.csv")
    assert up["columns"] == ["Name", "Name (2)", "Column 3", "Name (3)"]
    up, _ = bring(api, cid, "a.csv", b"Name,Name,,Name\nAda,Bola,x,Chidi\n", mapping={"rows": "people", "columns": {"Name (2)": {"to": "name"}}})
    assert names(api, cid) == ["Bola"]


def test_very_long_cells(api):
    cid = new(api)
    bring(api, cid, "a.csv", (HEAD + "A" * 100_000 + ",1970,GB\n" + "x " * 4000 + ",1970,GB\n" + "A" * 100_000 + ",1970,GB\n").encode())
    j = ask(api, "POST", f"/api/cases/{cid}/runs", {})
    assert api.ws.wait(j["id"])["state"] == "done"
    assert all(len(n) <= 5000 for n in names(api, cid))
    report.html(api.ws.case(cid), WHO, {"lang": "en"})


def test_excel_oddities(api):
    cells = {"nan": '<c r="B2"><v>NaN</v></c>', "inf": '<c r="B2"><v>1e999</v></c>', "far date": '<c r="B2" s="1"><v>2958465</v></c>', "bad style": '<c r="B2" s="x"><v>5</v></c>',
             "bad string": '<c r="B2" t="s"><v>99</v></c>', "error": '<c r="B2" t="e"><v>#REF!</v></c>', "far column": '<c r="ZZZZZ2"><v>1</v></c>', "no reference": "<c><v>1</v></c>"}
    styles = '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts><numFmt numFmtId="x" formatCode="yyyy"/></numFmts><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="y"/></cellXfs></styleSheet>'
    for what, c in cells.items():
        for wb in (None, '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><workbookPr date1904="1"/><sheets><sheet name="A" sheetId="1" r:id="rId1"/></sheets></workbook>'):
            data = xlsx(ROW + f'<row r="x"><c r="A2" t="inlineStr"><is><t>Ada</t></is></c>{c}</row>', workbook=wb, extra={"xl/styles.xml": styles})
            cid = new(api)
            bring(api, cid, "a.xlsx", data)
            assert names(api, cid) == ["Ada"], what


def test_wrapped_json(api):
    cid = new(api)
    bring(api, cid, "a.json", json.dumps({"count": 2, "results": [{"name": "Ada", "born": "1815"}, {"name": "Bola", "born": 1900}]}).encode())
    assert names(api, cid) == ["Ada", "Bola"]


# -------------------------------------------------------------- nothing gets out alive

EVIL = '<script>alert(1)</script>"\'><img src=x onerror=alert(1)>&amp;{{x}}'


def test_nothing_from_a_file_runs_in_the_report(api):
    cid = new(api, EVIL)
    ask(api, "PUT", f"/api/cases/{cid}", {"title": EVIL, "question": EVIL, "basis": EVIL, "reference": EVIL[:100]})
    rows = [["Company", "Company number", "Name", "Date of birth", "Nationality", "Address", "Position", "Shares %"]]
    rows += [[EVIL + str(i % 2), f"{i % 2}{EVIL}", EVIL + "Ada", "1970-01-01", EVIL, EVIL, EVIL, "60"] for i in range(4)]
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    bring(api, cid, EVIL.replace("/", "") + ".csv", out.getvalue().encode(), {"name": EVIL, "origin": EVIL, "note": EVIL})
    j = ask(api, "POST", f"/api/cases/{cid}/runs", {})
    assert api.ws.wait(j["id"])["state"] == "done"
    for m in ask(api, "GET", f"/api/cases/{cid}/matches", count=5)["items"]:
        ask(api, "POST", f"/api/cases/{cid}/matches/{m['id']}/decision", {"verdict": "supported", "reason": EVIL})
    import re
    from html.parser import HTMLParser
    for lang in ("en", "fr"):
        page = report.html(api.ws.case(cid), EVIL, {"lang": lang, "matches": "all"}).decode()
        tags = set()

        class P(HTMLParser):
            def handle_starttag(self, tag, attrs):
                tags.add(tag)
                for k, v in attrs:
                    assert not k.startswith("on") and "javascript:" not in (v or "") and not (k in ("src", "href") and v), (tag, k, v)
        P().feed(page)
        assert not tags & {"script", "img", "iframe", "a", "link", "object", "form"}, tags
        assert "&lt;script&gt;" in page and not re.search(r"https?://(?!www\.w3\.org/2000/svg)", page.split("</style>")[-1])


def test_no_formula_leaves_as_a_formula(api):
    cid = new(api)
    bad = ["=cmd|' /C calc'!A0", "+1+1", "-2+3", "@SUM(A1:A9)", "\t=1", "=HYPERLINK(\"http://x\")"]
    out = io.StringIO()
    csv.writer(out).writerows([["Name", "Date of birth"], *([b, "1970-01-01"] for b in bad for _ in range(2))])
    bring(api, cid, "a.csv", out.getvalue().encode())
    api.ws.wait(ask(api, "POST", f"/api/cases/{cid}/runs", {})["id"])
    for m in ask(api, "GET", f"/api/cases/{cid}/matches", count=200)["items"]:
        ask(api, "POST", f"/api/cases/{cid}/matches/{m['id']}/decision", {"verdict": "inconclusive", "reason": "=1+1 test"})
    for lang, sep in (("en", ","), ("fr", ";")):
        got = list(csv.reader(io.StringIO(exports.decisions_csv(api.ws.case(cid), {"lang": lang, "matches": "all"}).decode("utf-8-sig")), delimiter=sep))
        assert len(got) > 3 and all(c[:1] not in ("=", "+", "-", "@", "\t", "\r") for r in got for c in r)


# ------------------------------------------------------------------- broken ownership data

def _twist(x, rnd):
    """Change one place in the data to something of another kind."""
    odd = [None, "", 0, -1, 1e308, True, [], {}, [None], {"a": 1}, "x" * 300, "2026-99-99", ["x", 3, {}], "\u202e", "9999-12-31T00:00:00Z"]
    spots, stack = [], [x]
    while stack:
        v = stack.pop()
        for k in (v if isinstance(v, dict) else range(len(v)) if isinstance(v, list) else ()):
            spots.append((v, k))
            if isinstance(v[k], (dict, list)):
                stack.append(v[k])
    for _ in range(rnd.choice((1, 1, 2, 5))):
        v, k = rnd.choice(spots)
        if isinstance(v, dict) and k in v:
            if rnd.random() < 0.3:
                del v[k]
            else:
                v[k] = rnd.choice(odd)
        elif isinstance(v, list) and k < len(v):
            v[k] = rnd.choice(odd)


def _whole(case):
    ownership.view(case)
    ownership.checks(case)
    exports.ownership_zip(case, {"lang": "fr"})


@pytest.mark.parametrize("seed", range(4))
def test_twisted_ownership_data_never_crashes(tmp_path, seed):
    rnd, base = random.Random(seed), json.loads(example.open_file("estmark-beneficial-owners.json"))
    read = 0
    for n in range(60):
        items = json.loads(json.dumps(base))
        _twist(items, rnd)
        case = casework.open_case(str(tmp_path / f"{n}.sdd"), WHO, {"title": "t"})
        try:
            casework.add_source(case, WHO, "x.json", json.dumps(items).encode(), None, None, {"name": "x", "once_person": "no", "once_entity": "no"})
        except AppError as e:
            assert "err." + e.code in TEXTS
        else:
            read += 1
            _whole(case)
            assert case.verify()["ok"]
        case.close()
    assert read > 40


# ------------------------------------------------------------------------ random damage

@pytest.mark.parametrize("name", [s[0] for s in example.SOURCES])
def test_random_damage_never_crashes(name):
    rnd, data = random.Random(name), example.open_file(name)
    for n in range(150):
        b = bytearray(data)
        for _ in range(rnd.choice((1, 3, 30))):
            what, i = rnd.random(), rnd.randrange(len(b))
            if what < 0.4:
                b[i] = rnd.randrange(256)
            elif what < 0.7:
                del b[i:i + rnd.choice((1, 10, 1000))]
            elif what < 0.9:
                b[i:i] = rnd.choice((b'"', b"\n", b",", b"\x00", b"<", b"{", b"\xff", b"&", b"\r"))
            else:
                b = b[:max(1, i)]
            if len(b) < 2:
                b = bytearray(b"ab")
        try:
            fmt = readers.sniff(name, bytes(b))
            casework.look(name, bytes(b))
            if fmt == "csv":
                readers.read_csv(bytes(b))
        except AppError as e:
            assert "err." + e.code in TEXTS, e.code


@pytest.fixture(scope="module")
def whole(tmp_path_factory):
    ws = Workspace(str(tmp_path_factory.mktemp("whole")))
    cid = example.make(ws, WHO, "en")
    case = ws.case(cid)
    for m in casework.matches(case, None, {"count": 6})["items"]:
        casework.decide(case, WHO, m["id"], "supported", "same number", None)
    return ws.copy_out(cid)


@pytest.mark.parametrize("seed", range(3))
def test_a_damaged_investigation_is_never_trusted(whole, tmp_path, seed):
    """Whatever byte is hit, the file is refused or shown to be broken, unless nothing that counts was touched."""
    api, rnd = Api(Workspace(str(tmp_path))), random.Random(seed)
    good = CaseFile.open(_put(tmp_path / "good", whole))
    want = good.verify()
    good.close()
    refused = 0
    for n in range(40):
        b = bytearray(whole)
        for _ in range(rnd.choice((1, 1, 20))):
            i = rnd.randrange(len(b))
            b[i] ^= 1 << rnd.randrange(8)
        if n % 10 == 9:
            b = b[:rnd.randrange(len(b))]
        r = api.handle(Request("POST", "/api/cases/bring-in", {}, bytes(b), WHO))
        out = json.loads(r.body)
        if r.status >= 400:
            refused += 1
            assert r.status < 500 and out["error"].startswith(("case_", "file_")), out
        else:
            assert ask(api, "GET", f"/api/cases/{out['id']}/verify") == want
            ask(api, "GET", f"/api/cases/{out['id']}")
    assert refused > 25


def _put(p, data):
    p.write_bytes(data)
    return str(p)


@pytest.mark.parametrize("change", ["UPDATE decisions SET verdict='rejected' WHERE seq=(SELECT MIN(seq) FROM decisions)", "UPDATE events SET data=replace(data,'supported','rejected')", "DELETE FROM events WHERE seq=(SELECT MAX(seq) FROM events)",
                                    "UPDATE records SET name='Someone Else' WHERE n=1", "UPDATE matches SET p=0.5 WHERE n=1", "UPDATE files SET content=zeroblob(10)", "DELETE FROM decisions", "UPDATE runs SET settings='{}'"],
                         ids=lambda s: " ".join(s.split()[:3]))
def test_quiet_changes_are_found(whole, tmp_path, change):
    """Someone opens the file with other tools, takes the guards off, changes a line and puts the guards back."""
    p = _put(tmp_path / "x.sdd", whole)
    db = sqlite3.connect(p)
    guards = db.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger'").fetchall()
    for name, _ in guards:
        db.execute(f'DROP TRIGGER "{name}"')
    db.execute(change)
    for _, sql in guards:
        db.execute(sql)
    db.commit()
    db.close()
    c = CaseFile.open(p)
    assert not c.verify()["ok"]
    c.close()
    with pytest.raises(AppError) as e:
        Workspace(str(tmp_path / "w")).bring_in(open(p, "rb").read())
    assert e.value.code == "case_history_broken"


# ------------------------------------------------------------------------ interruptions

def test_a_full_disk_changes_nothing(api):
    cid = new(api)
    bring(api, cid, "a.csv", (HEAD + "Ada,1970,GB\nAda,1970,GB\n").encode())
    case = api.ws.case(cid)
    before = case.head()
    case.db.execute("PRAGMA max_page_count=%d" % (case.value("PRAGMA page_count") + 1))
    up = ask(api, "POST", f"/api/cases/{cid}/uploads", (HEAD + "Bola,1970,NG\n" * 5000).encode(), name="b.csv")
    out = ask(api, "POST", f"/api/cases/{cid}/sources", {"upload": up["upload"], "mapping": up["suggested"], "about": {"name": "b", "once_person": "no", "once_entity": "no"}}, status=507)
    assert out["error"] == "disk_full" and case.head() == before and case.verify()["ok"]
    case.db.execute("PRAGMA max_page_count=1000000")
    ask(api, "POST", f"/api/cases/{cid}/sources", {"upload": up["upload"], "mapping": up["suggested"], "about": {"name": "b", "once_person": "no", "once_entity": "no"}})


def test_two_windows_cannot_overwrite_each_other(api, whole):
    cid = ask(api, "POST", "/api/cases/bring-in", whole)["id"]
    m = next(m for m in ask(api, "GET", f"/api/cases/{cid}/matches", verdict="candidate")["items"] if not m["follows"])
    ask(api, "POST", f"/api/cases/{cid}/matches/{m['id']}/decision", {"verdict": "supported", "reason": "first window", "seen": None})
    assert ask(api, "POST", f"/api/cases/{cid}/matches/{m['id']}/decision", {"verdict": "rejected", "reason": "second window", "seen": None}, status=409)["error"] == "decision_changed"
    # a double tap sends the same thing twice: one entry
    assert [d["reason"] for d in ask(api, "GET", f"/api/cases/{cid}/matches/{m['id']}")["decisions"]] == ["first window"]


def test_a_stopped_program_leaves_a_whole_file(tmp_path, whole):
    """Kill the program in the middle of its work, many times: the file opens and its history holds."""
    import signal
    import subprocess
    import sys
    import time
    p = _put(tmp_path / "x.sdd", whole)
    code = ("import sys; sys.path.insert(0, %r)\nfrom sigil_dd.store import CaseFile\nfrom sigil_dd import casework\nc = CaseFile.open(%r)\n"
            "ids = [m['id'] for m in casework.matches(c, None, {'count': 100})['items']]\nprint('go', flush=True)\n"
            "while True:\n    for i in ids:\n        d = casework.match(c, i)['decisions']\n        casework.decide(c, 'Kill Test', i, 'supported' if not d or d[0]['verdict'] != 'supported' else 'inconclusive', 'again', d[0]['seq'] if d else None)\n"
            % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p))
    last = 0
    for n in range(6):
        w = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        assert w.stdout.readline() == b"go\n"
        time.sleep(0.05 + 0.07 * n)
        w.send_signal(signal.SIGKILL if hasattr(signal, "SIGKILL") else signal.SIGTERM)
        w.wait()
        c = CaseFile.open(p)
        v = c.verify()
        c.close()
        assert v["ok"] and v["entries"] >= last, v
        last = v["entries"]
    assert last > 30


def test_numbers_and_queries_from_outside(api, whole):
    cid = ask(api, "POST", "/api/cases/bring-in", whole)["id"]
    for path, q in (("matches", {"start": "x"}), ("records", {"count": "-1"}), ("records", {"start": "1e9"}), ("history", {"start": "a"}), ("matches", {"start": -5, "count": 10 ** 30}), ("history", {"count": 10 ** 30}),
                    ("map", {"focus": "nope"}), ("map", {"day": "2026-02-30"}), ("checks", {"day": "x"}), ("map", {"focus": ",".join(["S1-1"] * 500)}), ("points", {"text": "%_' OR 1=1 --"}), ("records", {"text": "%_' OR 1=1 --"}),
                    ("report", {"lang": "../../x", "day": "0"}), ("export/none", {}), ("matches/R9-M9", {}), ("sources/S99", {}), ("records/'", {})):
        r = api.handle(Request("GET", f"/api/cases/{cid}/{path}", {k: str(v) for k, v in q.items()}, b"", WHO))
        assert r.status < 500, (path, q, r.body[:200])
    for bad in ("../x", "..", "x" * 300, "%00", "a/b"):
        assert api.handle(Request("GET", f"/api/cases/{bad}", {}, b"", WHO)).status == 404
