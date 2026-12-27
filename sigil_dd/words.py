# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The texts in English and French for files made outside the screens, worded the same way
the screens word them (web/src/i18n.ts, web/src/ui.tsx)."""
from __future__ import annotations

import json
import math
import os
import re

from .countries import name_of

LANGS = ("en", "fr")
_HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "i18n")
_texts: dict = {}
NN = "\u202f"
MONTHS = {"en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
          "fr": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()}


def _load(lang):
    if lang not in _texts:
        with open(os.path.join(_HERE, lang + ".json"), encoding="utf-8") as fh:
            _texts[lang] = json.load(fh)
    return _texts[lang]


_TURNS, _OTHER_WAY = re.compile("[\u202a-\u202e\u2066-\u2069]"), re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")


def calm(s: str) -> str:
    """A name inside a sentence must not turn the rest of it round."""
    s = _TURNS.sub("", s)
    return f"\u2068{s}\u2069" if _OTHER_WAY.search(s) else s


class Words:
    def __init__(self, lang: str):
        self.lang = lang if lang in LANGS else "en"
        self.texts = _load(self.lang)

    def t(self, key: str, **params) -> str:
        s = self.texts.get(key, key)
        if "|" in s:
            one, many = s.split("|")
            n = params.get("n")
            s = one if n == 1 or (self.lang == "fr" and n == 0) else many

        def fill(m):
            v = params.get(m.group(1))
            return "" if v is None else self.num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else calm(str(v))
        return re.sub(r"([^.])\.\.(?!\.)", r"\1.", re.sub(r"\{(\w+)\}", fill, s))          # "... S.A.." has one stop too many

    def has(self, key: str) -> bool:
        return key in self.texts

    def num(self, n, digits: int = 0) -> str:
        q = 10 ** digits
        n = math.floor(abs(n) * q + 0.5 + 1e-9) / q * (-1 if n < 0 else 1)
        whole, _, rest = f"{abs(n):.{digits}f}".partition(".")
        rest = rest.rstrip("0")
        whole = re.sub(r"(?<=\d)(?=(\d{3})+$)", "," if self.lang == "en" else NN, whole)
        return ("-" if n < 0 else "") + whole + (("." if self.lang == "en" else ",") + rest if rest else "")

    def percent(self, x: float, digits: int = 0) -> str:
        return self.num(x, digits) + ("%" if self.lang == "en" else NN + "%")

    def pct(self, p: float) -> str:
        """A probability as people read it: never 100%, because an estimate is never certain."""
        if p >= 0.999:
            return "over 99.9%" if self.lang == "en" else f"plus de 99,9{NN}%"
        if 0 < p < 0.001:
            return "under 0.1%" if self.lang == "en" else f"moins de 0,1{NN}%"
        return self.percent(p * 100, 1 if p > 0.99 or p < 0.01 else 0)

    def when(self, iso: str | None) -> str:
        """A day, or a moment in UTC: a file is read in many places, so the zone is written."""
        m = re.match(r"(\d{4})-(\d\d)-(\d\d)(?:T(\d\d):(\d\d))?", iso or "")
        if not m:
            return iso or ""
        y, mo, d, h, mi = m.groups()
        month = MONTHS[self.lang][int(mo) - 1] if 1 <= int(mo) <= 12 else mo
        day = f"{month} {int(d)}, {y}" if self.lang == "en" else f"{int(d)} {month} {y}"
        return day + (f", {h}:{mi} UTC" if h else "")

    def join(self, items) -> str:
        items = [str(x) for x in items]
        if len(items) < 2:
            return "".join(items)
        last = " and " if self.lang == "en" else " et "
        if len(items) == 2:
            return last.join(items)
        return ", ".join(items[:-1]) + ("," if self.lang == "en" else "") + last + items[-1]

    def place(self, w: dict | None) -> str:
        if not w:
            return ""
        if "statement" in w or "record" in w:
            return self.t("src.where_statement", item=str(w.get("item")))
        if "item" in w:
            return self.t("src.where_item", item=str(w["item"]))
        if w.get("sheet"):
            return self.t("src.where_sheet_row", sheet=w["sheet"], row=str(w["row"]))
        return self.t("src.where_row", row=str(w.get("row")))

    def places(self, ws: list, most: int = 3) -> str:
        return ", ".join(self.place(w) for w in ws[:most]) + (" " + self.t("src.where_more", n=len(ws) - most) if len(ws) > most else "")

    def country(self, c: dict | None) -> str:
        if not c:
            return ""
        text, code = c.get("text") or "", c.get("code")
        if len(text) <= 3 and code:
            text = name_of(code, self.lang)
        text = text or code or ""
        return f"{text} ({code})" if code and text != code else text

    def share(self, s) -> str:
        if not s:
            return self.t("map.no_share")
        a, b = self.percent(s[0], 2), self.percent(s[1], 2)
        return a if abs(s[0] - s[1]) < 0.005 else self.t("map.to", a=a, b=b)

    def times(self, w: float) -> str:
        """How many times likelier, from log odds."""
        if abs(w) < 0.05:
            return self.t("m.nothing").lower()
        x = math.exp(min(abs(w), 60))
        if x >= 1e6:
            shown = self.num(x / 1e6) + (" million" if self.lang == "en" else " millions de")
        elif x >= 100:
            shown = self.num(float(f"{x:.2g}"))
        else:
            shown = self.num(x, 0 if x >= 10 else 1)
        return self.t("m.times_for" if w > 0 else "m.times_against", x=shown)
