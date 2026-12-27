# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Name frequency model for the term-frequency (TF) adjustment.

f(name) = max( f_full(name key), prod_t f_tok(t) )

The product treats name parts as independent, which under-states how often
common combinations occur (Splink's docs note the same over-adjustment when
first name and surname are adjusted separately). Taking the larger of the
product and the observed full-name frequency keeps the estimate from ever
calling a common combination rare. Counts are add-half smoothed. After the first pass, frequencies are recounted
over resolved people rather than records.
"""
from __future__ import annotations

import math
from collections import Counter
from functools import lru_cache

from namevariants import key_tokens
from namevariants.core import _skeleton


def name_keys(name: str) -> list[str]:
    return list(_name_keys(name))


@lru_cache(maxsize=200_000)
def _name_keys(name: str) -> tuple:
    return tuple(k for k in (_skeleton(t) for t in key_tokens(name)[0]) if k)


class NameFrequency:
    def __init__(self, names: list[str], alpha: float = 0.5, groups: list | None = None):
        """With groups (lists of indices into names, one list per resolved person),
        each person counts once: a person who appears in four sources does not make
        their own name look four times as common."""
        self.alpha = alpha
        self.tok = Counter()
        self.full = Counter()
        units = groups if groups else [[i] for i in range(len(names))]
        for g in units:
            toks, fulls = set(), set()
            for i in g:
                ks = name_keys(names[i])
                toks |= set(ks)
                fulls.add(" ".join(sorted(ks)))
            self.tok.update(toks)
            self.full.update(fulls)
        self.R = max(1, len(units))
        self.Vt = max(1, len(self.tok))
        self.Vf = max(1, len(self.full))
        self._cache = {}

    def f_tok(self, k: str) -> float:
        return (self.tok.get(k, 0) + self.alpha) / (self.R + self.alpha * self.Vt)

    def f_full(self, key: str) -> float:
        return (self.full.get(key, 0) + self.alpha) / (self.R + self.alpha * self.Vf)

    def freq(self, name: str) -> float:
        if name in self._cache:
            return self._cache[name]
        v = self._freq(name)
        self._cache[name] = v
        return v

    def _freq(self, name: str) -> float:
        ks = _name_keys(name)
        if not ks:
            return 1.0
        prod = math.prod(self.f_tok(k) for k in ks)
        return min(1.0, max(self.f_full(" ".join(sorted(ks))), prod))

    def pair(self, a: str, b: str) -> float:
        """Use the more common of the two names: the cautious choice."""
        return max(self.freq(a), self.freq(b))
