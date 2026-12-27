# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Candidate pairs. Only pairs that share a blocking key are scored.

Keys per record (version 3):
  t   each name word's sound-alike key
  o   the same after undoing common scan misreads (1>l, 0>o, rn>m, cl>d, vv>w, 5>s)
  p   the first four letters of each word of four letters or more (scan-corrected)
  d   each word of five letters or more with one letter deleted (except the first),
      so a word with one typo still meets its correct spelling
  tt  each pair of name words, as two sound-alike keys
  n   the whole name's key
  id  any identifier;  dob  a full date of birth
A key shared by more than max_block records is too common to compare all its
pairs (a very common surname, say). Its records are then compared only
through the finer keys they also carry (tt, n, id, dob) and through the key
paired with the birth year. Version 2 dropped records with no birth year from
such keys; in the development data that alone lost about 5% of true pairs.
"""
from __future__ import annotations

import random
from collections import defaultdict
from functools import lru_cache
from itertools import combinations

from namevariants import key_tokens
from namevariants.core import _skeleton
from .records import Record

OCR_FIX = [("rn", "m"), ("vv", "w"), ("cl", "d"), ("1", "l"), ("0", "o"), ("5", "s"), ("6", "b"), ("9", "g")]


@lru_cache(maxsize=200_000)
def ocr_fix(t: str) -> str:
    for a, b in OCR_FIX:
        t = t.replace(a, b)
    return t


@lru_cache(maxsize=200_000)
def _name_block_keys(name: str) -> tuple:
    toks = [t for t in key_tokens(name)[0] if t]
    out = set()
    sk = []
    for t in toks:
        s = _skeleton(t)
        so = _skeleton(ocr_fix(t))
        if len(t) >= 2:
            out.add(("t", s))
            out.add(("o", so))
            sk.append(so)
        if len(t) >= 4:
            out.add(("p", ocr_fix(t)[:4]))
        c = ocr_fix(t)
        if len(c) >= 5:
            for i in range(1, len(c)):
                out.add(("d", c[:i] + c[i + 1:]))   # one letter deleted: catches a typo'd surname
    sk = sorted(set(k for k in sk if k))
    for a, b in combinations(sk, 2):
        out.add(("tt", a, b))
    if sk:
        out.add(("n", " ".join(sk)))
    return tuple(sorted(out))


def record_keys(r: Record) -> list[tuple]:
    out = list(_name_block_keys(r.name_latin))
    out += [("id", t, v) for t, v in r.ids.items()]
    y, m, d = r.dob_parts
    if None not in (y, m, d):
        out.append(("dob", y, m, d))
    return out


COARSE = {"t", "o", "p", "d"}


def candidate_pairs(records: list[Record], max_block: int = 250):
    blocks = defaultdict(list)
    for i, r in enumerate(records):
        for k in set(record_keys(r)):
            blocks[k].append(i)
    pairs = {}
    kind_bit = {}
    oversized = 0
    for k, idx in blocks.items():
        if len(idx) < 2:
            continue
        if len(idx) > max_block:
            oversized += 1
            if k[0] not in COARSE:
                continue          # a finer key this common carries little; skip it
            sub = defaultdict(list)
            for i in idx:
                y = records[i].dob_parts[0]
                if y is not None:
                    sub[y].append(i)
            groups = [g for g in sub.values() if len(g) <= max_block]
            kind = k[0] + "y"
        else:
            groups = [idx]
            kind = k[0]
        bit = kind_bit.setdefault(kind, 1 << len(kind_bit))
        for g in groups:
            for a, b in combinations(sorted(g), 2):
                pairs[(a, b)] = pairs.get((a, b), 0) | bit
    keys = sorted(pairs)
    # stage 2 of training needs to know which pairs came from name keys and which from
    # date or identifier keys; the finer name keys count as name keys. Each pair keeps
    # its key kinds as a bit mask while blocking (far less memory than a set per pair),
    # and the same few frozen sets are shared between pairs.
    norm = {"tt": "t", "ty": "t", "oy": "t", "py": "t", "dy": "t", "o": "t", "p": "t", "d": "t"}
    names = {b: k for k, b in kind_bit.items()}
    shared = {}

    def kinds_of(mask):
        ks = shared.get(mask)
        if ks is None:
            ks = shared[mask] = frozenset(norm.get(names[b], names[b]) for b in names if mask & b)
        return ks
    kinds = [kinds_of(pairs[k]) for k in keys]
    return keys, {"blocks": len(blocks), "oversized_keys": oversized, "kinds": kinds}


def sample_outside(records: list[Record], pairs: set, m: int, seed: int = 7):
    """Up to m random record pairs that blocking did not keep (for the missed-link estimate)."""
    n = len(records)
    total = n * (n - 1) // 2
    outside = total - len(pairs)
    if outside <= 0 or n < 2:
        return [], 0
    rng = random.Random(seed)
    got, tries = set(), 0
    while len(got) < min(m, outside) and tries < 20 * m:
        a, b = rng.randrange(n), rng.randrange(n)
        tries += 1
        if a == b:
            continue
        a, b = min(a, b), max(a, b)
        if (a, b) not in pairs:
            got.add((a, b))
    return sorted(got), outside
