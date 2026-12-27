# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Every step of the guide fits its card on a small laptop, so that nobody misses a line below the edge. The height is
worked out from the widths of the letters (plex_widths.json: IBM Plex Sans, thousandths of its size) and the measures
in styles.css. For the layout of 25 December it gave the same height as Chromium, to the pixel, for every step."""
import json
import os
import re

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*p):
    with open(os.path.join(HERE, *p), encoding="utf-8") as fh:
        return fh.read()


CSS = read("web", "src", "styles.css")
PLAN = json.loads(read("web", "src", "guide", "plan.json"))
WIDTHS = {int(w): {c: int(n) / 1000 for n, cs in x.items() for c in cs} for w, x in json.loads(read("tests", "plex_widths.json")).items()}
ROOM = 372 - 1 - 2 * 20                                   # the card, without its border and padding
SMALL = dict(top=14, gap=10, title=22, say=16, pad=5, line=1.4, foot=10 + 40 + 12 + 1)
SMALLER = dict(top=10, gap=8, title=20, say=15, pad=4, line=1.34, foot=8 + 40 + 8 + 1)


def lines(*runs) -> int:
    """How many lines these texts take, one after the other: (text, weight, size)."""
    n, x = 1, 0.0
    for s, weight, px in runs:
        w = WIDTHS[weight]
        for word in s.split(" "):
            wide = sum(w.get(c, 0.7) for c in word) * px
            if x and x + wide > ROOM:
                n, x = n + 1, 0.0
            x += wide + w[" "] * px
    return n


def height(t: dict, chapter: str, stop: dict, m: dict) -> float:
    k, gap = f"tour.{chapter}.{stop['id']}", m["gap"]
    h = m["top"] + 42 + gap + 5 + gap + lines((t[k + "_t"], 500, m["title"])) * m["title"] * 1.2 + gap + lines((t[k], 400, m["say"])) * m["say"] * 1.5 + gap + m["foot"]
    if stop.get("keys"):
        h += gap
    for key in stop.get("keys", []):
        own = PLAN["labels"][key]
        h += 1 + 2 * m["pad"] + lines((t[own or "name." + key].split("|")[0], 600, 15), (t["what." + key], 400, 15)) * 15 * m["line"]
    return h


@pytest.mark.parametrize("window,m", [(768, SMALL), (741, SMALL), (650, SMALLER)])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_every_step_fits_its_card(lang, window, m):
    t = json.loads(read("sigil_dd", "i18n", lang + ".json"))
    over = {f"{c['id']}.{s['id']}": round(height(t, c["id"], s, m) - window) for c in PLAN["chapters"] for s in c["stops"] if not s.get("picture")}
    assert {k: v for k, v in over.items() if v > 0} == {}, "shorten these texts: so many pixels stand below the edge"


def test_the_measures_are_those_of_the_style_sheet():
    def block(rule):
        i = CSS.index(rule)
        return CSS[i:CSS.index("\n}", i)]
    small, smaller = block("@media (max-width: 1099px), (max-height: 940px)"), block("@media (max-width: 1099px), (max-height: 740px)")
    assert CSS.index("(max-height: 940px)") < CSS.index("(max-height: 740px)")
    assert re.search(r"\.tourcard \{[^}]*top: 0[^}]*width: 372px", CSS)
    for m, b in ((SMALL, small), (SMALLER, smaller)):
        assert f".tourcard {{ padding-top: {m['top']}px; gap: {m['gap']}px }}" in b
        assert re.search(rf"\.explained > div \{{ padding: {m['pad']}px 0;[^}}]*line-height: {m['line']} \}}", b)
    assert "display: inline" in small and ".tourfoot { padding: 10px 20px 12px }" in small and ".tourfoot { padding: 8px 20px }" in smaller
    assert ".tourcard h2 { font-size: 1.25rem }" in smaller and ".tourcard .say { font-size: 0.9375rem }" in smaller
