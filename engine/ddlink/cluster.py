# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Turning pair probabilities into groups of records (one group = one person).

Constrained correlation clustering, solved greedily: every scored pair gets a
weight w = logit(p) - logit(tau); start with one record per group and keep
merging the two groups whose summed cross weight is largest and positive,
unless any cross pair carries a hard conflict (cannot-link), or both groups
hold a record from a source that lists each person once. Unscored pairs count
w_unscored each (0 by default, negative in the engine: see MATH.md part 12). This respects transitivity, which pairwise thresholding does not:
A~B and B~C with A clearly not C will not all be joined just because two
edges are strong.

Afterwards, contradictions are listed: strongly negative pairs inside a group
and strongly positive pairs split across groups.
"""
from __future__ import annotations

import heapq
import math
from collections import defaultdict

EPS = 1e-9      # a merge weight within this of zero counts as zero (see key_of below)


def correlation_cluster(n: int, scored: dict, tau: float = 0.5, cannot: set | None = None,
                        exclusive: list | None = None, w_unscored: float = 0.0):
    """scored: {(i, j): p} with i < j. Returns list of groups (sorted lists).

    cannot: pairs that may never share a group (hard conflicts).
    exclusive: optional label per record (None for no constraint); two groups that
        both hold a record with the same label may not merge. Used for sources that
        hold each person at most once.
    w_unscored: weight of each record pair that blocking never scored (<= 0). The
        merge weight of two groups is the sum over all cross pairs, scored or not,
        so a group cannot grow through a chain whose ends were never comparable.
    """
    cannot = cannot or set()
    lt = math.log(tau / (1 - tau))
    parent = list(range(n))
    members = {i: [i] for i in range(n)}
    labels = {i: ({exclusive[i]} if exclusive and exclusive[i] is not None else set()) for i in range(n)}
    cross = defaultdict(float)          # (ga, gb) -> summed weight of scored cross pairs
    count = defaultdict(int)            # (ga, gb) -> number of scored cross pairs
    blocked = set()                     # group pairs that may never merge
    adj = defaultdict(set)
    for (i, j), p in scored.items():
        p = min(max(p, 1e-9), 1 - 1e-9)
        w = math.log(p / (1 - p)) - lt
        cross[(i, j)] += w
        count[(i, j)] += 1
        adj[i].add(j)
        adj[j].add(i)
    for (i, j) in cannot:
        blocked.add((min(i, j), max(i, j)))
        adj[i].add(j)
        adj[j].add(i)

    def eff(key):
        a, b = key
        return cross.get(key, 0.0) + (len(members[a]) * len(members[b]) - count.get(key, 0)) * w_unscored

    # Merges are taken in order of weight, with weights equal to 9 decimal places treated as
    # equal and settled by record order. Without the rounding, a tie between two merges could
    # be settled by rounding noise in the 14th decimal, which can change when the arithmetic
    # is done in another order; with it, the same data always gives the same groups.
    def key_of(w, a, b):
        return (-round(w, 9), a, b, w)

    heap = [key_of(cross[k], k[0], k[1]) for k in cross if cross[k] > EPS and k not in blocked]
    heapq.heapify(heap)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    while heap:
        _, a, b, w_pushed = heapq.heappop(heap)
        if find(a) != a or find(b) != b or a == b:
            continue
        key = (min(a, b), max(a, b))
        if key in blocked or key not in cross:
            continue
        w = eff(key)
        if w <= EPS:
            continue
        if abs(w - w_pushed) > 1e-9:
            heapq.heappush(heap, key_of(w, key[0], key[1]))  # stale entry: weight changed since pushed
            continue
        if labels[a] & labels[b]:
            blocked.add(key)
            continue
        # merge b into a
        parent[b] = a
        members[a].extend(members.pop(b))
        labels[a] |= labels.pop(b)
        nb = adj.pop(b, set())
        adj[a] |= nb
        adj[a].discard(a)
        adj[a].discard(b)
        for c in list(adj[a]):
            if find(c) != c or c == a:
                adj[a].discard(c)
                continue
            k_ac, k_bc = (min(a, c), max(a, c)), (min(b, c), max(b, c))
            wbc, nbc = cross.pop(k_bc, None), count.pop(k_bc, 0)
            if k_bc in blocked:
                blocked.add(k_ac)
            if wbc is not None:
                cross[k_ac] = cross.get(k_ac, 0.0) + wbc
                count[k_ac] = count.get(k_ac, 0) + nbc
            adj[c].discard(b)
            adj[c].add(a)
            if k_ac not in blocked and k_ac in cross:
                e = eff(k_ac)
                if e > EPS:
                    heapq.heappush(heap, key_of(e, k_ac[0], k_ac[1]))
        cross.pop(key, None)
        count.pop(key, None)
    return sorted(sorted(m) for m in members.values())


def contradictions(groups, scored: dict, hi: float = 0.9, lo: float = 0.1):
    gid = {}
    for g, mem in enumerate(groups):
        for i in mem:
            gid[i] = g
    inside, split = [], []
    for (i, j), p in scored.items():
        if gid[i] == gid[j] and p < lo:
            inside.append((i, j, p))
        elif gid[i] != gid[j] and p > hi:
            split.append((i, j, p))
    return inside, split
