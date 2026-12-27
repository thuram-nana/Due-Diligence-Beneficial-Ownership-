# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""What the search probably missed, and why something was not found.

1. People that no source holds (capture-recapture, Chao 1987, Biometrics 43):
   each resolved person has a capture history, the set of sources that hold
   them. With f1 people seen in exactly one source and f2 in exactly two,

       N_hat = S + f1^2 / (2 f2)                 (S + f1(f1-1)/2 when f2 = 0)
       var   = f2 [ (f1/f2)^4 / 4 + (f1/f2)^3 + (f1/f2)^2 / 2 ]
       95% interval: [S + (N_hat-S)/C, S + (N_hat-S) C],
                     C = exp(1.96 sqrt(log(1 + var / (N_hat-S)^2)))

   Capture-recapture assumes the sources are independent. Sources that copy
   each other overlap more than chance and make N_hat too small, so sources
   that probably copied each other (dependence.py) are merged into one
   before counting. N_hat is a lower bound under unequal catchability.

   Linkage errors also bias it: a person whose records were not joined looks
   like two people seen once each, which inflates f1. So the estimate is
   repeated over groupings sampled from the model: each scored pair across
   two groups is joined with its probability p, and the spread of N_hat over
   the samples is reported with it.

2. Links the model missed: the expected number of true matches among the
   pairs it did not link, sum of p over scored pairs below the threshold, plus
   a random sample of pairs that blocking never scored, scaled up to all of
   them.

3. Gaps for one case: for each source, a reason why the subject was not
   confirmed there (see GAP_REASONS).
"""
from __future__ import annotations

import math
from collections import Counter

GAP_REASONS = {
    "found": "a confirmed record is in this source",
    "not_searched": "the search log has no search of this source",
    "source_closed": "the source is not open to you",
    "out_of_range": "the source does not cover the period that matters",
    "script": "the source is in another script and the search was not transliterated",
    "near_miss": "records here come close on the name; a spelling the search did not try may be the one",
    "conflict": "a candidate was found but an identifier or date contradicts it",
    "review": "a candidate was found but needs a reviewer's decision",
    "likely_absent": "searched with variants, nothing close: probably not in this source",
}


def chao(groups, records, source_map: dict | None = None) -> dict:
    hist = []
    for g in groups:
        srcs = {records[i].source for i in g}
        if source_map:
            srcs = {source_map.get(s, s) for s in srcs}
        hist.append(len(srcs))
    S = len(hist)
    c = Counter(hist)
    f1, f2 = c.get(1, 0), c.get(2, 0)
    k = len({(source_map or {}).get(r.source, r.source) for r in records})
    if k < 2:
        return {"observed": S, "estimate": None, "note": "needs at least two independent sources"}
    if f2 > 0:
        est = S + f1 * f1 / (2 * f2)
        ratio = f1 / f2
        var = f2 * (ratio ** 4 / 4 + ratio ** 3 + ratio ** 2 / 2)
    else:
        est = S + f1 * (f1 - 1) / 2
        var = f1 * (f1 - 1) / 2 + f1 * (2 * f1 - 1) ** 2 / 4 - f1 ** 4 / (4 * max(est, 1))
        var = max(var, 0.0)
    unseen = est - S
    if unseen > 0:
        C = math.exp(1.96 * math.sqrt(math.log(1 + var / unseen ** 2)))
        lo, hi = S + unseen / C, S + unseen * C
    else:
        lo = hi = S
    return {"observed": S, "estimate": round(est, 1), "interval95": [round(lo, 1), round(hi, 1)],
            "unseen": round(unseen, 1), "f1": f1, "f2": f2, "independent_sources": k,
            "coverage": {s: round(n / est, 3) for s, n in _per_source(groups, records, source_map).items()} if est else {}}


def _per_source(groups, records, source_map):
    cnt = Counter()
    for g in groups:
        for s in {(source_map or {}).get(records[i].source, records[i].source) for i in g}:
            cnt[s] += 1
    return dict(sorted(cnt.items()))


def missed_links(p_scored: list[float], tau: float, p_outside_sample: list[float], outside_total: int) -> dict:
    below = sum(p for p in p_scored if p < tau)
    sample_mean = sum(p_outside_sample) / len(p_outside_sample) if p_outside_sample else 0.0
    outside = sample_mean * outside_total
    return {"expected_missed_scored": round(below, 2), "expected_missed_unscored": round(outside, 2),
            "expected_missed_total": round(below + outside, 2), "outside_sample": len(p_outside_sample),
            "outside_total_pairs": outside_total}


def _in_range(src, year):
    if year is None:
        return True
    lo = int(str(src.coverage_from)[:4]) if src.coverage_from else None
    hi = int(str(src.coverage_to)[:4]) if src.coverage_to else None
    return (lo is None or year >= lo) and (hi is None or year <= hi)


def gaps(case_index: int, result, sources: list, search_log: list[dict] | None = None,
         period_year: int | None = None) -> list[dict]:
    """Why the case subject was or was not found in each source.

    search_log entries: {"source": id, "variants": bool, "transliterated": bool}.
    period_year: the year that matters (for example when the role was held)."""
    recs = result.records
    searched = {e["source"]: e for e in (search_log or [])}
    group = next((g for g in result.groups if case_index in g), [case_index])
    gset = set(group)
    out = []
    for src in sources:
        sid = src.id
        here = [i for i in gset if recs[i].source == sid and i != case_index]
        cand = []
        for (a, b), k in result.pair_index.items():
            if case_index in (a, b):
                o = b if a == case_index else a
                if recs[o].source == sid:
                    cand.append((o, k))
        if here:
            verdict = result.group_verdict.get(tuple(group), {}).get("verdict")
            reason = "found" if verdict == "accept" else "review"
        elif not src.accessible:
            reason = "source_closed"
        elif sid not in searched and not any(recs[i].source == sid for i in range(len(recs))):
            reason = "not_searched"
        elif not _in_range(src, period_year):
            reason = "out_of_range"
        elif src.script != "latin" and not searched.get(sid, {}).get("transliterated", False):
            reason = "script"
        elif any(result.vecs[k]["ids"] == 1 or result.vecs[k]["dob"] == 4 for _, k in cand
                 if result.name_scores[k] >= 0.82):
            reason = "conflict"
        elif any(result.p[k] >= 0.2 for _, k in cand) or any(0.6 <= result.name_scores[k] < 0.82 for _, k in cand):
            reason = "near_miss" if not any(result.p[k] >= result.tau for _, k in cand) else "review"
        else:
            reason = "likely_absent"
        best = sorted(cand, key=lambda t: -result.p[t[1]])[:3]
        out.append({"source": sid, "reason": reason, "meaning": GAP_REASONS[reason],
                    "closest": [{"record": recs[o].id, "name": recs[o].name, "p": round(result.p[k], 4),
                                 "name_score": round(result.name_scores[k], 4)} for o, k in best]})
    return out


def chao_sampled(groups, records, pairs, p, tau, source_map=None, samples: int = 40, seed: int = 3):
    """Chao estimate averaged over groupings sampled from the pair probabilities."""
    import random
    rng = random.Random(seed)
    gid = {}
    for g, mem in enumerate(groups):
        for i in mem:
            gid[i] = g
    cross = [(gid[a], gid[b], q) for (a, b), q in zip(pairs, p) if gid[a] != gid[b] and q >= 0.02]
    ests = []
    for _ in range(samples):
        parent = list(range(len(groups)))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for ga, gb, q in cross:
            if rng.random() < q:
                ra, rb = find(ga), find(gb)
                if ra != rb:
                    parent[ra] = rb
        merged = {}
        for g, mem in enumerate(groups):
            merged.setdefault(find(g), []).extend(mem)
        c = chao(list(merged.values()), records, source_map)
        if c.get("estimate") is not None:
            ests.append(c["estimate"])
    if not ests:
        return None
    ests.sort()
    return {"mean": round(sum(ests) / len(ests), 1), "range90": [ests[int(0.05 * (len(ests) - 1))],
                                                                 ests[int(0.95 * (len(ests) - 1))]],
            "samples": len(ests)}
