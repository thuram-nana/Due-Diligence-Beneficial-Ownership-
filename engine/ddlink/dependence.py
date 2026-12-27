# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Which sources copied each other, and how many independent sources back a claim.

Idea from Dong, Berti-Equille and Srivastava, "Integrating conflicting data:
the role of source dependence" (PVLDB 2009): two independent sources rarely
make the same mistake, so sharing an unusual value is strong evidence that
one copied the other.

For sources s, t and each confidently resolved person that both describe, each
field gives one observation:

  same-unusual  both give the same value, and it differs from what the
                person's other sources say (a shared misspelling, a shared wrong
                date). The consensus leaves out the two sources being tested, so a
                copied mistake cannot become the majority and hide itself.
  same-usual    both give the value the other sources give
  different     they give different values

With copy rate c and chance q that two independent sources share an unusual
value, the likelihood ratios (copying : independent) are

  same-unusual  (c + (1 - c) q) / q
  different     (1 - c)
  same-usual    1 (both models expect sources to agree on the right value,
                so it is left out rather than guessed)

Only fields where at least one source gives an unusual value are informative.

and P(dependent) = sigmoid(logit(prior) + sum log LR).

Effective support for a value backed by sources s_1..s_k (ordered by size):
  n_eff = sum_i prod_{j<i} (1 - P(dep(s_i, s_j)))
so a copy adds almost nothing, and k independent sources count as k.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from namevariants import normalize
from .fs import logit, sigmoid

FIELDS_FOR_COPY = ("name", "dob", "address")


def _value(r, f):
    if f == "name":
        return normalize(r.name_latin) or None
    if f == "dob":
        return "-".join("" if x is None else str(x) for x in r.dob_parts) if r.dob_parts[0] else None
    if f == "address":
        return normalize(r.address) if r.address else None
    return None


def source_dependence(records, groups, prior: float = 0.1, c: float = 0.8, q: float = 0.02,
                      min_obs: int = 3, rounds: int = 3):
    """Returns {(s, t): {"p": P(dependent), "same_unusual": k, "same_usual": k, "different": k}}.

    The consensus for a pair (s, t) is taken from the other sources only, each
    value weighted by its effective support (so sources already found to copy
    each other count about once), ties going to the spelling that is more common
    across all records. The estimate is repeated `rounds` times, each round using
    the dependence found in the round before."""
    gfreq = {f: Counter() for f in FIELDS_FOR_COPY}
    for r in records:
        for f in FIELDS_FOR_COPY:
            v = _value(r, f)
            if v:
                gfreq[f][v] += 1
    lr = {"same_unusual": math.log((c + (1 - c) * q) / q), "same_usual": 0.0, "different": math.log(1 - c)}
    dep = {}
    out = {}
    for _ in range(max(1, rounds)):
        obs = defaultdict(Counter)
        for g in groups:
            if len(g) < 2:
                continue
            recs = [records[i] for i in g]
            for f in FIELDS_FOR_COPY:
                by_src = {}
                for r in recs:
                    v = _value(r, f)
                    if v:
                        by_src.setdefault(r.source, v)
                srcs = sorted(by_src)
                if len(srcs) < 2:
                    continue
                for i in range(len(srcs)):
                    for j in range(i + 1, len(srcs)):
                        s_, t = srcs[i], srcs[j]
                        vs, vt = by_src[s_], by_src[t]
                        if vs != vt:
                            obs[(s_, t)]["different"] += 1
                            continue
                        rest = [x for x in srcs if x not in (s_, t)]
                        if not rest:
                            continue
                        support = {}
                        for x in rest:
                            support.setdefault(by_src[x], []).append(x)
                        consensus = max(support, key=lambda v: (round(effective_support(support[v], dep), 6),
                                                                gfreq[f][v], v))
                        obs[(s_, t)]["same_usual" if vs == consensus else "same_unusual"] += 1
        out = {}
        for k, cnt in obs.items():
            n = cnt["same_unusual"] + cnt["different"]
            score = logit(prior) + sum(lr[x] * v for x, v in cnt.items())
            out[k] = {"p": sigmoid(score) if n >= min_obs else prior, "observations": n, **dict(cnt)}
        dep = out
    return out


def dep_p(dep: dict, s: str, t: str, default: float = 0.0) -> float:
    if s == t:
        return 1.0
    k = (min(s, t), max(s, t))
    return dep.get(k, {}).get("p", default)


def effective_support(sources: list[str], dep: dict, sizes: dict | None = None) -> float:
    """Number of independent sources behind a value (Dong et al. style discounting)."""
    srcs = sorted(set(sources), key=lambda s: (-(sizes or {}).get(s, 0), s))
    total = 0.0
    for i, s in enumerate(srcs):
        w = 1.0
        for t in srcs[:i]:
            w *= 1 - dep_p(dep, s, t)
        total += w
    return total


def merge_dependent(sources: list[str], dep: dict, threshold: float = 0.5) -> dict:
    """Map each source to a representative, joining sources that probably copied each other."""
    parent = {s: s for s in sources}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for (s, t), d in dep.items():
        if d["p"] >= threshold and s in parent and t in parent:
            a, b = find(s), find(t)
            if a != b:
                parent[max(a, b)] = min(a, b)
    return {s: find(s) for s in sources}
