# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Field comparisons: each field turns a pair of records into one discrete level.

The levels and their order are fixed here; their weights are learned (fs.py).
A level named "missing" means one side has no value: it adds no evidence.
"""
from __future__ import annotations

from functools import lru_cache

from namevariants import key_tokens, match as name_match
from namevariants.core import _merge_compounds
from .records import Record, norm_text_tokens

LEVELS = {
    "name": ["exact", "strong", "fuzzy", "initials", "partial_most", "partial_one", "other"],
    "dob": ["exact", "partial", "swap", "near", "conflict", "missing"],
    "country": ["agree", "disagree", "missing"],
    "ids": ["agree", "conflict", "missing"],
    "address": ["high", "mid", "low", "missing"],
    "role": ["agree", "disagree", "missing"],
    "links": ["shared2", "shared1", "none", "missing"],
    "source": ["same", "different"],
}
AGREE = {  # levels that count as agreement (anchors) for the challenger and the playbook
    "name": {"exact", "strong", "fuzzy", "initials"},
    "dob": {"exact"},
    "country": {"agree"},
    "ids": {"agree"},
    "address": {"high"},
    "role": {"agree"},
    "links": {"shared2", "shared1"},
    "source": set(),
}
CONFLICT = {"dob": {"conflict"}, "ids": {"conflict"}, "country": {"disagree"}}


_NS: dict = {}      # (name a, name b) after scan repair -> name score
_NL: dict = {}      # (name a, name b) as given -> name level
_CACHE_MAX = 3_000_000


def _name_cmp(a: str, b: str):
    """Name score and the aligned words (for explanations). Not cached: the engine needs
    only the score and the level, which are cached below."""
    r = name_match(a, b)
    return r.score, tuple((p["query"], p["candidate"], p["why"], p["score"]) for p in r.pairs)


def _name_score(a: str, b: str) -> float:
    k = (a, b)
    hit = _NS.get(k)
    if hit is None:
        hit = name_match(a, b).score
        if len(_NS) > _CACHE_MAX:
            _NS.clear()
        _NS[k] = hit
    return hit


def _prefill_chunk(chunk):
    out = []
    for a, b in chunk:
        lvl = _name_level(a, b)
        ra, rb = ocr_repair(a), ocr_repair(b)
        out.append((a, b, lvl, ra, rb, 1.0 if lvl == 0 else _name_score(ra, rb)))
    return out


def prefill_names(name_pairs, workers: int = 1, min_pairs: int = 20_000) -> int:
    """Compare every distinct pair of names once, in `workers` processes, and keep the
    results for compare(). The comparisons are pure functions of the two names, so the
    answers are the same as computing them one by one; only the time changes. Falls back to
    one process where processes cannot be started (for example in the browser)."""
    todo = list(dict.fromkeys(k for k in name_pairs if k not in _NL))
    if not todo:
        return 0
    if workers > 1 and len(todo) >= min_pairs:
        try:
            import multiprocessing as mp
            ctx = mp.get_context("fork")
            size = max(2000, len(todo) // (workers * 8))
            chunks = [todo[i:i + size] for i in range(0, len(todo), size)]
            with ctx.Pool(workers) as pool:
                for part in pool.imap(_prefill_chunk, chunks):
                    for a, b, lvl, ra, rb, sc in part:
                        _NL[(a, b)] = lvl
                        if lvl != 0:
                            _NS[(ra, rb)] = sc
            return len(todo)
        except (ImportError, OSError, ValueError, NotImplementedError):
            pass
    for a, b in todo:
        if _name_level(a, b) != 0:
            _name_score(ocr_repair(a), ocr_repair(b))
    return len(todo)


@lru_cache(maxsize=200_000)
def _keyset(a: str):
    return tuple(sorted(key_tokens(a)[0]))


@lru_cache(maxsize=200_000)
def ocr_repair(name: str) -> str:
    """Undo common scan misreads inside words (1>l, 0>o, rn>m, cl>d, vv>w, 5>s),
    on both names alike, so 'Moharned L0ulla' and 'Mohamed Loulla' compare as equal."""
    from .blocking import ocr_fix
    from namevariants import normalize
    return " ".join(ocr_fix(t) for t in normalize(name).split())


def _name_level(a: str, b: str) -> int:
    k = (a, b)
    hit = _NL.get(k)
    if hit is None:
        hit = _name_level_calc(a, b)
        if len(_NL) > _CACHE_MAX:
            _NL.clear()
        _NL[k] = hit
    return hit


def _name_level_calc(a: str, b: str) -> int:
    """Structured name level from the word-by-word alignment.

    exact    same words
    strong   every word of the shorter name matches a word of the other closely (>= 0.95:
             same word, same given name in another form), at most one extra word
    fuzzy    as strong, but some matches are only spelling-close or sound-alike (>= 0.88)
    initials as fuzzy, but some words match only by an initial
    partial_most  two or more words match, but each name has a word the other lacks
    partial_one   one word matches and the rest differ (a shared surname with a
                  different given name, for example)
    other    nothing usable
    Both names first have common scan misreads undone (ocr_repair).
    """
    a, b = ocr_repair(a), ocr_repair(b)
    ka, kb = _keyset(a), _keyset(b)
    if ka and ka == kb:
        return 0
    if not ka or not kb:
        return 6
    sc, pairs = _name_cmp(a, b)
    if len(_NS) <= _CACHE_MAX:
        _NS[(a, b)] = sc
    qa, ca = list(key_tokens(a)[0]), list(key_tokens(b)[0])
    # words one name writes together and the other apart count as one word (as match() aligns them)
    ca = _merge_compounds(qa, ca)[0]
    qa = _merge_compounds(ca, qa)[0]
    full = [(x, y, w) for x, y, w, sc in pairs if w != "initial" and sc >= 0.88]
    inits = [(x, y, w) for x, y, w, sc in pairs if w == "initial"]
    if not full:
        return 6
    used_q = {x for x, _, _ in full + inits}
    used_c = {y for _, y, _ in full + inits}
    un_q = [t for t in qa if t not in used_q and len(t) > 1]
    un_c = [t for t in ca if t not in used_c and len(t) > 1]
    if (un_q and un_c) or len(un_q) + len(un_c) > 1:
        return 4 if len(full) >= 2 else 5
    if inits:
        return 3
    close = all(w in ("exact", "same given name in another form") for _, _, w in full)
    return 1 if close else 2


def name_level(a: Record, b: Record) -> tuple[int, float]:
    lvl = _name_level(a.name_latin, b.name_latin)
    return lvl, (1.0 if lvl == 0 else _name_score(ocr_repair(a.name_latin), ocr_repair(b.name_latin)))


def dob_level(a: Record, b: Record) -> int:
    (ya, ma, da), (yb, mb, db) = a.dob_parts, b.dob_parts
    if ya is None or yb is None:
        return 5
    full_a, full_b = None not in (ma, da), None not in (mb, db)
    if full_a and full_b:
        if (ya, ma, da) == (yb, mb, db):
            return 0
        if ya == yb and ma == db and da == mb:
            return 2
        if (ya == yb and ma == mb) or (abs(ya - yb) == 1 and ma == mb and da == db):
            return 3
        return 4
    # at least one partial date: consistent on what both give?
    if ya != yb:
        return 3 if abs(ya - yb) == 1 else 4
    if ma is not None and mb is not None and ma != mb:
        return 4
    return 1


def country_level(a: Record, b: Record) -> int:
    if not a.country or not b.country:
        return 2
    return 0 if a.country == b.country else 1


def ids_level(a: Record, b: Record) -> int:
    shared = set(a.ids) & set(b.ids)
    if not shared:
        return 2
    return 0 if any(a.ids[k] == b.ids[k] for k in shared) else 1


def _jac(x: set, y: set) -> float:
    return len(x & y) / len(x | y) if x and y else 0.0


def address_level(a: Record, b: Record) -> int:
    ta, tb = norm_text_tokens(a.address), norm_text_tokens(b.address)
    if not ta or not tb:
        return 3
    j = _jac(ta, tb)
    return 0 if j >= 0.6 else 1 if j >= 0.3 else 2


def role_level(a: Record, b: Record) -> int:
    ta, tb = norm_text_tokens(a.role), norm_text_tokens(b.role)
    if not ta or not tb:
        return 2
    return 0 if _jac(ta, tb) >= 0.5 else 1


def links_level(shared: int | None) -> int:
    if shared is None:
        return 3
    return 0 if shared >= 2 else 1 if shared == 1 else 2


_BASE_CACHE: dict = {}
_SHARED: dict = {}          # one dict per distinct comparison vector, shared by every pair that has it


def _share(v: dict) -> dict:
    """Return the shared copy of this vector. Vectors are never changed after they are
    made, so pairs with the same levels can point at one dict; with hundreds of
    thousands of pairs and a few thousand distinct vectors this saves most of the memory."""
    key = tuple(v.values())
    hit = _SHARED.get(key)
    if hit is None:
        if len(_SHARED) > 1_000_000:
            _SHARED.clear()
        hit = _SHARED[key] = v
    return hit


def compare(a: Record, b: Record, shared_links: int | None) -> tuple[dict, float]:
    """Comparison vector {field: level index} and the raw name score."""
    key = (id(a), id(b))
    hit = _BASE_CACHE.get(key)
    if hit is not None and hit[2] is a and hit[3] is b:
        v = dict(hit[0])
        v["links"] = links_level(shared_links)
        return _share(v), hit[1]
    v, ns = _compare(a, b, shared_links)
    if len(_BASE_CACHE) > 2_000_000:
        _BASE_CACHE.clear()
    v = _share(v)
    _BASE_CACHE[key] = (v, ns, a, b)
    return v, ns


def with_links(base: dict, shared_links: int | None) -> dict:
    """The shared vector equal to `base` with the links level for `shared_links`."""
    lv = links_level(shared_links)
    if base["links"] == lv:
        return base
    v = dict(base)
    v["links"] = lv
    return _share(v)


def compare_base(a: Record, b: Record) -> tuple[dict, float]:
    """compare() without its cache, for callers that keep the result per pair themselves."""
    v, ns = _compare(a, b, None)
    return _share(v), ns


def clear_name_caches() -> None:
    _NS.clear()
    _NL.clear()


def _compare(a: Record, b: Record, shared_links: int | None) -> tuple[dict, float]:
    nl, ns = name_level(a, b)
    vec = {
        "name": nl,
        "dob": dob_level(a, b),
        "country": country_level(a, b),
        "ids": ids_level(a, b),
        "address": address_level(a, b),
        "role": role_level(a, b),
        "links": links_level(shared_links),
        "source": 0 if a.source == b.source else 1,
    }
    return vec, ns


def level_name(f: str, i: int) -> str:
    return LEVELS[f][i]


def is_missing(f: str, i: int) -> bool:
    return LEVELS[f][i] == "missing"


def name_explanation(a: Record, b: Record):
    return _name_cmp(ocr_repair(a.name_latin), ocr_repair(b.name_latin))[1]
