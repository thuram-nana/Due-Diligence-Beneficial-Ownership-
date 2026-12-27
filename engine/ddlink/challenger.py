# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The challenger: before a group of records is accepted as one person, it
argues against it, and lists every objection it can support with numbers.

Objections and their severity:

  conflict           two records in the group disagree on an identifier, a full
                     date of birth or country                        blocking for identifiers
  name_only          a record joins the group on its name alone       review
  coincidence        E = N_pop * f(name) * prod u_f(level) over the other agreeing
                     fields: the number of other people in a population of N_pop
                     (the population estimate, unless the user sets it)
                     expected to agree this well by chance           review if E >= 0.05,
                                                                     blocking if E >= 1
  single_field       dropping one agreeing field's evidence sends the link
                     below the threshold                             review
  close_alternative  the record's best link outside the group is within a factor
                     of 4 in odds of its best link inside             review
  copied_support     the group's sources are probably copies of one another, so
                     it has fewer independent sources than records    review
  contradiction      a strongly negative pair sits inside the group   review

Verdict: accept (no objection), review (only review objections), reject
(any blocking objection).
"""
from __future__ import annotations

import math

from .compare import AGREE, CONFLICT, LEVELS
from .dependence import effective_support
from .fs import sigmoid

ALT_MARGIN = math.log(4.0)


def challenge(group, ctx) -> dict:
    """ctx carries: records, pair_index {(i,j): k}, vecs, p, logit, model, log_r,
    freq, tau, n_pop, dep, best_out {i: (j, p)}, contradictions_in (set of pairs)."""
    recs = ctx["records"]
    objections = []
    if len(group) < 2:
        return {"verdict": "single", "objections": []}
    gset = set(group)
    pairs_in = []
    for a in group:
        for b in group:
            if a < b and (a, b) in ctx["pair_index"]:
                pairs_in.append((a, b, ctx["pair_index"][(a, b)]))
    # conflicts
    for a, b, k in pairs_in:
        v = ctx["vecs"][k]
        for f, bad in CONFLICT.items():
            if LEVELS[f][v[f]] in bad:
                objections.append({"kind": "conflict", "severity": "blocking" if f == "ids" else "review",
                                   "records": [recs[a].id, recs[b].id], "field": f,
                                   "detail": f"{f} disagrees between {recs[a].id} and {recs[b].id}"})
    # per record: its best link inside the group
    model = ctx["model"]
    for x in group:
        best = None
        for a, b, k in pairs_in:
            if x in (a, b) and (best is None or ctx["logit"][k] > ctx["logit"][best[2]]):
                best = (a, b, k)
        if best is None:
            continue
        a, b, k = best
        v = ctx["vecs"][k]
        other = b if x == a else a
        agreeing = [f for f in v if LEVELS[f][v[f]] in AGREE[f]]
        nonname = [f for f in agreeing if f != "name"]
        if not nonname:
            objections.append({"kind": "name_only", "severity": "review", "records": [recs[x].id],
                               "detail": f"{recs[x].id} is in this group on its name alone"})
        # coincidence
        r = ctx["freq"].pair(recs[a].name_latin, recs[b].name_latin)
        chance = r
        for f in nonname:
            chance *= model.u[f][v[f]]
        e = ctx["n_pop"] * chance
        if e >= 0.05:
            objections.append({"kind": "coincidence", "severity": "blocking" if e >= 1 else "review",
                               "records": [recs[x].id, recs[other].id], "expected": round(e, 3),
                               "detail": f"about {e:.2g} other people in {ctx['n_pop']:,} would match "
                                         f"{recs[x].id} this well by chance"})
        # single field
        contrib = model.contributions(v, ctx["log_r"][k])
        total = ctx["logit"][k]
        for f in agreeing:
            c = contrib.get(f, 0.0) + (contrib["name_frequency"] if f == "name" else 0.0)
            if c > 0 and sigmoid(total - c) < ctx["tau"]:
                objections.append({"kind": "single_field", "severity": "review", "records": [recs[x].id, recs[other].id],
                                   "field": f, "detail": f"the link {recs[x].id}-{recs[other].id} rests on {f}"})
        # close alternative outside the group
        alt = ctx["best_out"].get(x)
        if alt and alt[0] not in gset:
            j, la = alt
            if ctx["logit"][k] - la < ALT_MARGIN:
                objections.append({"kind": "close_alternative", "severity": "review",
                                   "records": [recs[x].id, recs[j].id],
                                   "detail": f"{recs[x].id} fits {recs[j].id}, outside the group, almost as well"})
    # copied support
    srcs = sorted({recs[i].source for i in group})
    if len(srcs) >= 2:
        eff = effective_support(srcs, ctx["dep"])
        if eff < len(srcs) - 0.5:
            objections.append({"kind": "copied_support", "severity": "review", "sources": srcs,
                               "effective_sources": round(eff, 2),
                               "detail": f"{len(srcs)} sources but only about {eff:.1f} independent ones"})
    for a, b in ctx["contradictions_in"]:
        if a in gset and b in gset:
            objections.append({"kind": "contradiction", "severity": "review", "records": [recs[a].id, recs[b].id],
                               "detail": f"{recs[a].id} and {recs[b].id} look like different people but are grouped "
                                         f"through other records"})
    # de-duplicate
    seen, uniq = set(), []
    for o in objections:
        key = (o["kind"], tuple(sorted(o.get("records", []))), o.get("field"))
        if key not in seen:
            seen.add(key)
            uniq.append(o)
    verdict = "accept"
    if any(o["severity"] == "blocking" for o in uniq):
        verdict = "reject"
    elif uniq:
        verdict = "review"
    return {"verdict": verdict, "objections": uniq}
