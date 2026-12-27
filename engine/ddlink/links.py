# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Linked entities (for example companies a person is tied to), resolved
together with the people. This is the collective step.

Pass 0: two link strings are the same entity when their normalised names
match strongly (>= 0.92 with the name matcher, after legal-form words such
as SARL or Ltd are removed).
Pass k >= 1: two link strings that match only moderately (0.82 to 0.92) are
also joined when records that mention them were put in the same person group
in pass k-1. People then share an entity when their resolved entity sets
overlap, and that count feeds the "links" field of the next pass.
(Bhattacharya and Getoor, "Collective entity resolution in relational data",
ACM TKDD 2007, resolve references jointly in the same spirit.)
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

from namevariants import match as name_match, normalize
from namevariants.core import _skeleton

LEGAL_FORMS = {"sarl", "sa", "sas", "sasu", "suarl", "ltd", "limited", "llc", "inc", "plc", "gmbh", "ag", "bv",
               "nv", "co", "corp", "corporation", "company", "cie", "et", "and", "the", "group", "groupe",
               "holding", "holdings", "gie", "ets", "etablissements", "spa", "srl", "pty", "pte", "kk", "bhd", "sdn"}


@lru_cache(maxsize=100_000)
def org_key(s: str) -> str:
    toks = [t for t in normalize(s).replace("-", " ").replace("'", "").split() if t not in LEGAL_FORMS]
    return " ".join(toks) or normalize(s)


class LinkResolver:
    def __init__(self, records):
        self.records = records
        self.mentions = defaultdict(set)            # key -> record indices
        for i, r in enumerate(records):
            for l in r.links:
                self.mentions[org_key(str(l))].add(i)
        self.keys = sorted(self.mentions)
        blocks = defaultdict(list)
        for k in self.keys:
            for t in k.split():
                if len(t) >= 3:
                    blocks[_skeleton(t)].append(k)
        self.cand = {}
        for ks in blocks.values():
            ks = sorted(set(ks))
            for a in range(len(ks)):
                for b in range(a + 1, len(ks)):
                    pair = (ks[a], ks[b])
                    if pair not in self.cand:
                        self.cand[pair] = name_match(ks[a], ks[b]).score
        self.entity = {k: k for k in self.keys}
        self._ent_cache = {}

    def resolve(self, groups=None):
        gid = {}
        for g, mem in enumerate(groups or []):
            for i in mem:
                gid[i] = g
        parent = {k: k for k in self.keys}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for (a, b), s in self.cand.items():
            join = s >= 0.92
            if not join and s >= 0.82 and gid:
                ga = {gid.get(i) for i in self.mentions[a]}
                gb = {gid.get(i) for i in self.mentions[b]}
                join = bool((ga & gb) - {None})
            if join:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
        self.entity = {k: find(k) for k in self.keys}
        self._ent_cache = {}
        return self

    def entities_of(self, i):
        c = self._ent_cache.get(i)
        if c is None:
            c = self._ent_cache[i] = frozenset(self.entity[org_key(str(l))] for l in self.records[i].links)
        return c

    def shared(self, i, j):
        a, b = self.entities_of(i), self.entities_of(j)
        if not a or not b:
            return None
        return len(a & b)
