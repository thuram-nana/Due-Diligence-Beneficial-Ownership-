# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""English and French hold the same texts, every text the code asks for exists, and none is left over."""
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EN, FR = (json.load(open(os.path.join(HERE, "sigil_dd", "i18n", f"{x}.json"), encoding="utf-8")) for x in ("en", "fr"))


def _source():
    out = []
    for top in ("web/src", "sigil_dd"):
        for d, _, names in os.walk(os.path.join(HERE, top)):
            if "static" in d or "__pycache__" in d:
                continue
            out += [open(os.path.join(d, n), encoding="utf-8").read() for n in names if n.endswith((".ts", ".tsx", ".py"))]
    return "\n".join(out)


def test_same_keys_and_places():
    assert set(EN) == set(FR)
    for k in EN:
        assert ("|" in EN[k]) == ("|" in FR[k]), k
        assert set(re.findall(r"\{(\w+)\}", EN[k])) == set(re.findall(r"\{(\w+)\}", FR[k])), k


def test_french_spacing():
    for k, v in FR.items():
        assert not re.search(r"[^\u202f\u00a0\s][;?!»](?=\s|$)", v), (k, v)
        assert not re.search(r"\w:(\s|$)", v), (k, v)
        assert "'" not in v, k


def test_every_error_has_a_text():
    src = _source()
    for code in set(re.findall(r'AppError\("(\w+)"', src)):
        assert "err." + code in EN, code


def test_every_key_used_exists():
    src = _source()
    missing = {k for k in re.findall(r'\bt\(\s*"([\w.]+)"', src) if k not in EN and not k.endswith((".", "_"))}
    assert not missing


def test_no_text_is_left_over():
    src = _source()
    whole = set(re.findall(r"[\w.]+", src))
    built = {m for m in re.findall(r'["`]([a-z]+\.[\w.]*?)(?:"\s*\+|\$\{)', src)} | {"h.", "std.", "err.", "bods."}
    left = [k for k in EN if k not in whole and not any(k.startswith(b) for b in built)]
    assert not left


def test_no_dash_or_jargon():
    for lang in (EN, FR):
        for k, v in lang.items():
            assert "—" not in v and "–" not in v, k
