# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The name level alone, fast, for large runs.

compare._name_level_calc() asks namevariants.match() for the full explained match (score,
aligned words, notes) and then reads the level off the aligned words. The level needs only the
alignment: the word-by-word similarities and the greedy pairing. name_level_fast() computes just
that, with the same rules in the same order, so it returns exactly the same level (checked
against _name_level_calc on every benchmark data set and on random pairs of real company names,
tests/test_v6.py). It skips the whole-name score, which the model does not use.

It uses namevariants' own Jaro-Winkler. A C++ Jaro (rapidfuzz) was tried and dropped: it
breaks some ties between matching letters differently and changed the level of a few pairs.
"""
from __future__ import annotations

from functools import lru_cache

from namevariants import key_tokens
from namevariants.core import _GIVEN, _skeleton, jaro_winkler as _jw_py, r4

_jw = _jw_py


@lru_cache(maxsize=2_000_000)
def _tok_sim(a: str, b: str) -> tuple:
    """namevariants.token_similarity, with the same branches: (score, kind) where kind is
    0 exact or another close reason, 1 initial, 2 spelling or sound."""
    if a == b:
        return 1.0, "exact"
    if not (a.isascii() and b.isascii()):
        return 0.0, "different"
    ga = _GIVEN.get(a)
    if ga is not None and ga == _GIVEN.get(b):
        return 0.95, "same given name in another form"
    if (len(a) == 1 and b.startswith(a)) or (len(b) == 1 and a.startswith(b)):
        return 0.85, "initial"
    jw = _jw(a, b)
    if _skeleton(a) == _skeleton(b) and min(len(a), len(b)) >= 3:
        if jw < 0.9:
            return 0.9, "sounds alike"
    return jw, "spelling close" if jw >= 0.85 else "different"


def _merge(ref, toks):
    out, i = [], 0
    refs = set(ref)
    while i < len(toks):
        if i + 1 < len(toks) and toks[i] + toks[i + 1] in refs and toks[i] not in refs:
            out.append(toks[i] + toks[i + 1])
            i += 2
        else:
            out.append(toks[i])
            i += 1
    return out


def level_from_repaired(a: str, b: str, ka: tuple, kb: tuple) -> int:
    """The level of two names already passed through compare.ocr_repair, with their sorted
    key-token sets ka and kb. Mirrors compare._name_level_calc line by line."""
    if ka and ka == kb:
        return 0
    if not ka or not kb:
        return 6
    q0 = key_tokens(a)[0]
    c0 = key_tokens(b)[0]
    c = _merge(q0, list(c0))
    q = _merge(c, list(q0))
    if not q or not c:
        return 6
    cells = []
    for i, x in enumerate(q):
        for j, y in enumerate(c):
            s, why = _tok_sim(x, y)
            cells.append((s, i, j, why))
    cells.sort(key=lambda t: (-t[0], t[1], t[2]))
    used_i, used_j, pairs = set(), set(), []
    for s, i, j, why in cells:
        if i in used_i or j in used_j or s < 0.7:
            continue
        used_i.add(i)
        used_j.add(j)
        pairs.append((i, q[i], c[j], why, r4(s)))
    pairs.sort(key=lambda t: t[0])
    full = [(x, y, w) for _, x, y, w, sc in pairs if w != "initial" and sc >= 0.88]
    inits = [(x, y, w) for _, x, y, w, sc in pairs if w == "initial"]
    if not full:
        return 6
    used_q = {x for x, _, _ in full + inits}
    used_c = {y for _, y, _ in full + inits}
    un_q = [t for t in q if t not in used_q and len(t) > 1]
    un_c = [t for t in c if t not in used_c and len(t) > 1]
    if (un_q and un_c) or len(un_q) + len(un_c) > 1:
        return 4 if len(full) >= 2 else 5
    if inits:
        return 3
    close = all(w in ("exact", "same given name in another form") for _, _, w in full)
    return 1 if close else 2


def name_level_fast(a: str, b: str) -> int:
    from .compare import _keyset, ocr_repair
    ra, rb = ocr_repair(a), ocr_repair(b)
    return level_from_repaired(ra, rb, _keyset(ra), _keyset(rb))
