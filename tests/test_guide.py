# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The guide covers the whole app. A screen, button or field that is added without an explanation stops here,
and so does an explanation of something that is gone. (web/test/guide.mjs walks the guide on the screens themselves.)"""
import json
import os
import re

import pytest

from sigil_dd import example
from sigil_dd.api import ROUTES, Api, Request
from sigil_dd.workspace import Workspace

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(HERE, "web", "src")
PLAN = json.load(open(os.path.join(WEB, "guide", "plan.json"), encoding="utf-8"))
TEXTS = {x: json.load(open(os.path.join(HERE, "sigil_dd", "i18n", f"{x}.json"), encoding="utf-8")) for x in ("en", "fr")}
STOPS = [(c["id"], s) for c in PLAN["chapters"] for s in c["stops"]]
FILES = {os.path.relpath(os.path.join(d, n), WEB).replace(os.sep, "/"): open(os.path.join(d, n), encoding="utf-8").read()
         for d, _, names in os.walk(WEB) for n in names if n.endswith((".tsx", ".ts"))}
ALL = "\n".join(FILES.values())


KEYED = r'\s(?:data-g|g)=(?:"[^"]*"|\{(?:[^{}]|\{[^{}]*\})*\})'


def tags(src: str, names: str):
    """The opening tags of these elements, whole: a brace, a quote or an arrow inside one does not end it."""
    for m in re.finditer(rf"<({names})(?=[\s>])", src):
        depth, quote, i = 0, "", m.end()
        while i < len(src):
            c = src[i]
            if quote:
                quote = "" if c == quote else quote
            elif c in "\"'`":
                quote = c
            elif c in "{}":
                depth += 1 if c == "{" else -1
            elif c == ">" and not depth and src[i - 1] != "=":
                break
            i += 1
        yield m[1], src[m.start():i + 1], m.start()


def bare(name: str, src: str) -> list:
    """Controls that carry no key of the guide, a part that the keyboard can reach among them. One inside a label or a Field that carries it is covered by that."""
    out = []
    for tag, text, at in tags(src, "button|input|select|textarea|summary|a|div|g|Button|Field|Choices"):
        if tag in ("Button", "Field", "Choices"):
            if not re.search(r"\sg=", text):
                out.append(text)
            continue
        if tag in ("div", "g") and not re.search(r'tab[Ii]ndex=\{0\}|role="button"', text):
            continue
        if "data-g=" in text or 'class="hidden"' in text or re.search(r"\sid=\{(i|id)\}", text):
            continue
        label = src.rfind("<label", 0, at)
        if label >= 0 and "</label>" not in src[label:at] and "data-g=" in next(tags(src[label:], "label"))[1]:
            continue
        fieldset = src.rfind("<fieldset", 0, at)
        if fieldset >= 0 and "</fieldset>" not in src[fieldset:at] and "data-g=" in next(tags(src[fieldset:], "fieldset"))[1]:
            continue
        out.append(text)
    return [f"{name}: {x[:160]}" for x in out]


def test_every_control_carries_a_key_of_the_guide():
    left = [x for name, src in FILES.items() for x in bare(name, src)]
    assert left == []


def test_a_control_without_a_key_is_noticed():
    """The test itself is tested: take away one key after another, and each time it must say so."""
    tried = 0
    for name, src in FILES.items():
        for m in re.finditer(KEYED, src):
            if "g={g}" in m[0] or name == "ui.tsx" and re.search(r"\bg\(|typeof g", m[0]):          # passed on by Field and Choices; or the practice guide
                continue
            assert bare(name, src[:m.start()] + src[m.end():]), (name, m[0])
            tried += 1
    assert tried > 130


def test_every_key_is_explained_once_in_both_languages():
    where = {}
    for c, s in STOPS:
        for k in s.get("keys", []):
            where.setdefault(k, []).append(f"{c}.{s['id']}")
    assert set(where) == set(PLAN["labels"])
    assert {k: v for k, v in where.items() if len(v) > 1} == {}
    for lang, t in TEXTS.items():
        for k, own in PLAN["labels"].items():
            assert t.get("what." + k), (lang, k)
            assert t.get(own or "name." + k), (lang, k)
    for prefix in ("what.", "name."):
        assert [k for k in TEXTS["en"] if k.startswith(prefix) and k[5:] not in PLAN["labels"]] == []


def test_every_key_is_on_a_screen():
    built = {"side." + s for s in re.search(r"const NAV = \[(.*?)\]", FILES["app.tsx"])[1].replace('"', "").split(", ")}
    built |= {"d.supported", "d.rejected", "d.inconclusive", "rv.report", "rv.evidence", "rv.decisions", "rv.bods"}          # made from a list, as `rv.${f}`
    for k in PLAN["labels"]:
        assert k in built or re.search(rf"""(data-g|\bg)=(\{{[^}}]*)?["']{re.escape(k)}["']""", ALL), f"{k} is explained but stands on no screen"


def test_every_section_has_its_part_of_the_guide():
    sections = re.search(r"const SECTIONS = \[(.*?)\]", FILES["router.ts"])[1].replace('"', "").split(", ")
    nav = re.search(r"const NAV = \[(.*?)\]", FILES["app.tsx"])[1].replace('"', "").split(", ")
    assert sections == nav and nav[-1] == "guide"
    parts = {c["id"] for c in PLAN["chapters"]}
    assert set(nav) - {"guide"} <= parts and {"start", "match"} <= parts
    screens = {s["place"] for _, s in STOPS if s.get("place")}
    assert screens == set(nav) - {"guide"} | {"start"}


def test_every_step_points_at_something_and_has_its_words():
    for c, s in STOPS:
        for k in (f"chap.{c}", f"chap.{c}_why", f"tour.{c}.{s['id']}", f"tour.{c}.{s['id']}_t"):
            assert TEXTS["en"].get(k) and TEXTS["fr"].get(k), k
        if s.get("at"):
            assert re.search(rf"""\ba=["']{re.escape(s['at'])}["']|data-a=(\{{[^}}]*)?["']{re.escape(s['at'])}["']""", ALL), s["at"]
        if s.get("show"):
            assert f'useDemo("{s["show"]}")' in ALL, s["show"]
        assert bool(s.get("at")) == bool(s.get("place")), s
    ours = {f"{c}.{s['id']}" for c, s in STOPS}
    assert {re.sub(r"_t$", "", k[5:]) for k in TEXTS["en"] if re.match(r"tour\.\w+\.", k)} == ours
    assert {k[5:] for k in TEXTS["en"] if k.startswith("word.") and not k.endswith("_is")} == set(PLAN["words"])


@pytest.mark.parametrize("lang,quote", [("en", "“([^”]+)”"), ("fr", "«\\s*([^»]+?)\\s*»")])
def test_a_button_named_in_the_guide_is_named_as_it_is_written(lang, quote):
    t = TEXTS[lang]
    names = {v for k, v in t.items() if not k.startswith(("what.", "tour.", "setup.", "word.")) or k in ("tour.next", "tour.back")}
    for k, v in t.items():
        if k.startswith(("what.", "setup.", "tour.")):
            for q in re.findall(quote, v):
                assert q in names, (lang, k, q)


def test_the_words_are_short_and_plain():
    for lang, t in TEXTS.items():
        for k, v in t.items():
            if k.startswith(("what.", "tour.", "setup.", "word.", "chap.")):
                for x in v.split("|"):
                    for sentence in re.split(r"(?<=[.?!])\s", x):
                        assert len(sentence.split()) <= 32, (lang, k, sentence)
                    assert len(x.split()) <= 85, (lang, k)


# ------------------------------------------------------------------- the guide's own investigation

@pytest.fixture()
def app(tmp_path):
    ws = Workspace(str(tmp_path / "mine"))
    api = Api(ws)

    def call(method, path, body=None, who="Awa N."):
        r = api.handle(Request(method, path, {}, json.dumps(body).encode() if body is not None else b"", who))
        return r.status, (json.loads(r.body) if r.type.startswith("application/json") else r.body)
    call.ws = ws
    return call


def test_the_guide_never_touches_the_persons_own_work(app):
    mine = app("POST", "/api/cases", {"title": "Mine"})[1]["id"]
    s, g = app("POST", "/api/guide", {"lang": "fr"}, who="")
    assert s == 200 and g["row"]["title"] == example.CASE["fr"]["title"]
    assert [c["id"] for c in app("GET", "/api/cases")[1]["cases"]] == [mine]
    assert os.listdir(app.ws.folder) == [mine + ".sdd"]
    assert app("GET", f"/api/cases/{g['id']}")[1]["guide"] is True and app("GET", f"/api/cases/{mine}")[1]["guide"] is False
    assert app("POST", "/api/guide", {"lang": "fr"})[1]["id"] == g["id"]
    assert app("POST", "/api/guide", {"lang": "en"})[1]["id"] != g["id"]


def test_nothing_in_the_guides_example_can_be_changed(app):
    g = app("POST", "/api/guide", {})[1]
    before = app("GET", f"/api/cases/{g['id']}/history")[1]
    put = {"c": g["id"], "s": "S1", "m": g["match"], "r": "R1", "u": "x", "what": "report"}
    tried = 0
    for r in ROUTES:
        if "{c}" not in r["path"] or (r["method"] == "GET" and not re.search(r"/(file|evidence)$|/export/", r["path"])) or "/uploads/{u}" in r["path"]:
            continue
        path = re.sub(r"\{(\w+)\}", lambda m: put[m[1]], r["path"])
        s, b = app(r["method"], path, {})
        assert (s, b["error"]) == ((409, "guide_only")), (r["method"], path, s, b)
        tried += 1
    assert tried >= 13 and app("GET", f"/api/cases/{g['id']}/history")[1] == before


def test_the_guides_example_fills_every_screen(app):
    for lang in ("en", "fr"):
        g = app("POST", "/api/guide", {"lang": lang})[1]
        c = f"/api/cases/{g['id']}"
        v = app("GET", c)[1]
        assert v["counts"]["to_review"] > 5 and all(v["counts"]["verdict"][k] for k in ("supported", "rejected", "inconclusive")) and v["alerts"]
        assert app("GET", c + "/together")[1]["groups"]
        m, ch = app("GET", f"{c}/matches/{g['match']}")[1], app("GET", f"{c}/matches/{g['changed']}")[1]
        assert m["verdict"] == "candidate" and not m["follows"] and any(w[2] != "exact" for w in m["detail"]["words"])
        assert ch["verdict"] == "supported" and len(ch["decisions"]) == 2
        p = app("GET", c + "/map")[1]
        assert p["common"] and p["edges"] and p["maybe"] and any(e["paths"] for x in p["chains"] for e in x["ends"])
        k = app("GET", c + "/checks")[1]
        assert k["problems"] and any(x["level"] == "note" for x in k["groups"])
        assert app("GET", c + "/verify")[1]["ok"]
        s = app("POST", "/api/guide/sample", {"lang": lang})[1]
        seen = app("POST", f"{c}/uploads/{s['upload']}/preview", {"mapping": s["suggested"]})[1]
        assert seen["kinds"]["person"] > 1 and seen["kinds"]["entity"] > 1 and seen["first"]
        assert {"id", "name", "dob", "share"} <= {x["to"] for x in s["suggested"]["columns"].values()} | {"id"}


def test_two_windows_at_once_get_one_guide_and_it_goes_when_the_app_stops(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    ws = Workspace(str(tmp_path))
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lambda lang: example.guide(ws, lang), ["en", "fr", "en", "fr"]))
    assert len({x["id"] for x in got}) == len(ws.aside) == 2
    kept = os.path.dirname(ws._path(got[0]["id"]))
    assert len([n for n in os.listdir(kept) if n.endswith(".sdd")]) == 2 and ws.list() == []
    ws.close()
    assert not os.path.exists(kept) and not ws.open_files
