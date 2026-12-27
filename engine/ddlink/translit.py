# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Non-Latin scripts to Latin, before name comparison.

Covers Cyrillic, Greek and Arabic letters with simple one-to-one tables.
Arabic is written without most vowels, so Arabic and Latin forms meet mainly
through the consonant skeleton used by the sound-alike key; results are
weaker there. Every other script (Han, Hangul, kana, Hebrew, Thai, Indic and
the rest) passes through unchanged, with script "other": namevariants keeps its
letters as written and compares its words exactly (no spelling variants), so the
same name matches itself and a different name does not, but a name in one script
never meets its romanised form.
"""
from __future__ import annotations

import unicodedata

CYRILLIC = dict(zip("абвгдежзийклмнопрстуфхцчшщъыьэюяёіїєґў",
                    ["a", "b", "v", "g", "d", "e", "zh", "z", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s",
                     "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya", "e", "i", "yi",
                     "ye", "g", "u"]))
GREEK = dict(zip("αβγδεζηθικλμνξοπρσςτυφχψωάέήίόύώϊϋΐΰ",
                 ["a", "v", "g", "d", "e", "z", "i", "th", "i", "k", "l", "m", "n", "x", "o", "p", "r", "s", "s",
                  "t", "y", "f", "ch", "ps", "o", "a", "e", "i", "i", "o", "y", "o", "i", "y", "i", "y"]))
ARABIC = {
    "ا": "a", "أ": "a", "إ": "i", "آ": "a", "ٱ": "a", "ء": "", "ؤ": "u", "ئ": "i", "ب": "b", "ت": "t", "ث": "th",
    "ج": "j", "ح": "h", "خ": "kh", "د": "d", "ذ": "dh", "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s",
    "ض": "d", "ط": "t", "ظ": "z", "ع": "a", "غ": "gh", "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m",
    "ن": "n", "ه": "h", "و": "ou", "ي": "i", "ى": "a", "ة": "a", "پ": "p", "چ": "ch", "ژ": "zh", "گ": "g",
    "ی": "i", "ک": "k", "ـ": "",
}
TABLES = {"cyrillic": CYRILLIC, "greek": GREEK, "arabic": ARABIC}


def script_of(text: str) -> str:
    """The main script of a string: latin, cyrillic, greek, arabic, other or none."""
    counts: dict[str, int] = {}
    for ch in text:
        if not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        for s in ("LATIN", "CYRILLIC", "GREEK", "ARABIC"):
            if name.startswith(s):
                counts[s.lower()] = counts.get(s.lower(), 0) + 1
                break
        else:
            counts["other"] = counts.get("other", 0) + 1
    if not counts:
        return "none"
    return max(sorted(counts), key=lambda k: counts[k])


def to_latin(text: str) -> tuple[str, str]:
    """Return (latin_text, script). Scripts without a table come back unchanged."""
    script = script_of(text)
    if script in ("latin", "none"):
        return text, script
    if script == "other":
        return text, script
    out = []
    for ch in text:
        low = ch.lower()
        table = None
        for t in TABLES.values():
            if low in t:
                table = t
                break
        if table is None:
            if unicodedata.category(ch).startswith("M"):
                continue           # Arabic short-vowel marks and similar
            out.append(ch)
        else:
            out.append(table[low])
    return "".join(out), script
