# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The full pipeline: block, compare, learn, calibrate, group, challenge, estimate.

    result = run(records, sources, labels, Config())

Nothing here fetches data. It works on the records it is given.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict, field

from .blocking import candidate_pairs, sample_outside
from .calibrate import Isotonic
from .challenger import challenge
from .cluster import contradictions, correlation_cluster
from .compare import LEVELS, clear_name_caches, compare, compare_base, level_name, name_explanation, with_links
from .dependence import merge_dependent, source_dependence
from .freq import NameFrequency
from .fs import FSModel, logit, sigmoid
from .links import LinkResolver
from .missed import chao, chao_sampled, missed_links
from .records import Record, Source, norm_text_tokens


def _default_workers() -> int:
    import os
    import sys
    if sys.platform == "emscripten":         # the browser: no processes
        return 1
    try:
        n = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        n = os.cpu_count() or 1
    return max(1, min(8, n))


@dataclass
class Config:
    tau: float = 0.5                 # decision threshold on P(same person), used when auto_tau is off
    auto_tau: bool = True            # pick the threshold that maximises expected F1 under the model
    abstain_margin: float = 0.15     # abstain when |p - tau| is below this ...
    n_pop: int | None = None         # population for the challenger's coincidence test (None: use the estimate)
    max_block: int = 400
    workers: int = 0                 # processes for comparing names: 0 = one per spare core, 1 = none (same results)
    use_tf: bool = True
    tf_weight: float = 1.0
    use_collective: bool = True
    collective_iters: int = 3
    use_calibration: bool = True     # isotonic map, fitted only on labels marked as a random calibration sample
    min_labels_for_calibration: int = 100
    pattern_prior: float = 10.0      # strength of the model's own rate when reviewer labels correct a pattern
    reviewer_error: float | None = None  # known reviewer error rate; None: estimate from check items
    hard_id_conflict: bool = False   # True: two different IDs of one type prove two people (v3 default)
    one_per_source: str = "learned"  # off | learned (from hard evidence, or as declared) | all
    min_source_checks: int = 10      # same-source pairs that could reveal a duplicate before "once" is learned
    unscored: str = "model"          # weight of pairs blocking never scored: "model" (estimated) or "zero"
    value_tf: bool = True            # rarity of the agreeing country and role, not only that they agree
    one_to_one: bool = True          # a record matches at most one record of a source that lists each person once
    use_challenger: bool = True
    use_dependence: bool = True
    alpha: float = 1.0
    m_prior: float = 10.0            # strength of the stated prior on m (pseudo-counts per field)
    interval_samples: int = 200
    outside_sample: int = 5000       # random unscored pairs standing in for all of them in EM
    fields: tuple = tuple(LEVELS)
    seed: int = 7

    def as_dict(self):
        d = asdict(self)
        d["fields"] = list(self.fields)
        return d


ONCE_ALPHA = 1e-3      # how unlikely by chance the same-day pairs must be to count as duplicates


def poisson_tail(k: int, lam: float) -> float:
    """P(X >= k) for X ~ Poisson(lam)."""
    if k <= 0:
        return 1.0
    if lam <= 0:
        return 0.0
    if k > lam + 12 * math.sqrt(lam) + 30:
        return 0.0
    term, cdf = math.exp(-lam), 0.0
    for i in range(k):
        cdf += term
        term *= lam / (i + 1)
    return max(0.0, 1.0 - cdf)


def same_day_by_chance(recs, sample: int = 20000, seed: str = "") -> float:
    """How many pairs of these records (one source) chance alone would give with names at
    least fuzzy-close, the same full date of birth and no identifier that disagrees, if
    names and dates were unrelated: the number of pairs born on the same day, times the share
    of random pairs whose names are that close (estimated from `sample` random pairs, with a
    fixed seed so runs repeat)."""
    full = [r for r in recs if None not in r.dob_parts]
    days = Counter(r.dob_parts for r in full)
    same_day = sum(c * (c - 1) // 2 for c in days.values())
    return same_day * close_share(len(full), lambda i: full[i], sample, seed) if same_day else 0.0


def close_share(n: int, get, sample: int, seed: str) -> float:
    """Share of random pairs of n records (get(i) gives record i) with names at least
    fuzzy-close and no disagreeing identifier."""
    import random
    from .compare import LEVELS as _L, ids_level
    from .fastname import name_level_fast
    if n < 2:
        return 0.0
    conflict = _L["ids"].index("conflict")
    rng = random.Random("once:" + seed)
    draws = min(sample, n * (n - 1) // 2)
    hits = 0
    for _ in range(draws):
        i = rng.randrange(n)
        j = rng.randrange(n - 1)
        j += j >= i
        a, b = get(i), get(j)
        if ids_level(a, b) != conflict and name_level_fast(a.name_latin, b.name_latin) <= 2:
            hits += 1
    return hits / draws


def learn_one_per_person(records, pairs, vecs, sources=None, min_checks=10):
    """For each source: does it hold any person more than once?

    A declared Source.one_per_person wins. Otherwise look at same-source pairs that
    could reveal a duplicate: names at least fuzzy-close and both records carrying an
    identifier of the same type or a full date of birth. An agreeing identifier is a
    duplicate. An agreeing full date, where no identifier disagrees, is one only if such
    pairs are more than chance explains: in a large source two different people with
    similar names are often born on the same day (version 6; version 5 took any one as
    proof, and then a register of a million people "held duplicates"). The chance is
    the number of such pairs born in the same year times the source's same-day chance;
    the dates count as duplicates when a Poisson count that large has probability under
    ONCE_ALPHA. If at least min_checks pairs exist and no duplicate is found, the source
    is taken to list each person once; with fewer checks it is left unknown.
    """
    declared = {s.id: s.one_per_person for s in (sources or []) if s.one_per_person is not None}
    ID_AGREE, ID_MISS = LEVELS["ids"].index("agree"), LEVELS["ids"].index("missing")
    ID_CONFLICT = LEVELS["ids"].index("conflict")
    DOB = LEVELS["dob"]
    full = {DOB.index(x) for x in ("exact", "swap", "near", "conflict") if x in DOB}
    checks, by_id, by_date = defaultdict(int), defaultdict(int), defaultdict(int)
    for (a, b), v in zip(pairs, vecs):
        s = records[a].source
        if s != records[b].source or v["name"] > 2:
            continue
        ra, rb = records[a], records[b]
        both_full = None not in ra.dob_parts and None not in rb.dob_parts
        if v["ids"] != ID_MISS or (both_full and v["dob"] in full):
            checks[s] += 1
            if v["ids"] == ID_AGREE:
                by_id[s] += 1
            elif both_full and v["ids"] != ID_CONFLICT:
                # two records with different register numbers are two entities, even if both
                # were registered on the same day under nearly the same name
                if DOB[v["dob"]] == "exact":
                    by_date[s] += 1
    out = {}
    for s in sorted({r.source for r in records}):
        lam = None
        dup = by_id[s]
        if by_date[s] and not by_id[s] and s not in declared:
            lam = same_day_by_chance([r for r in records if r.source == s], seed=str(s))
            if poisson_tail(by_date[s], lam) < ONCE_ALPHA:
                dup += by_date[s]
        info = {"checks": checks[s], "duplicates_seen": by_id[s] + by_date[s]}
        if lam is not None:
            info["same_day_by_chance"] = round(lam, 1)
        if s in declared:
            out[s] = {"once": declared[s], "how": "declared", **info}
        elif dup:
            out[s] = {"once": False, "how": "learned", **info}
        elif checks[s] >= min_checks:
            out[s] = {"once": True, "how": "learned", **info}
        else:
            out[s] = {"once": None, "how": "too little evidence", **info}
    return out


def one_to_one_odds(records, pairs, p, once):
    """Competing candidates. If source S lists each person once, record a can be the
    same person as at most one record of S, so the hypotheses "a is b1", "a is b2",
    ..., "a is none of them" exclude each other. With pairwise odds o = p / (1 - p),
    the posterior of one candidate is

        p'(a, b) = o_ab / (1 + sum_{c in S_b} o_ac + sum_{c in S_a} o_cb - o_ab)

    (the sums run over a's candidates in b's source and b's candidates in a's source,
    each only when that source is known to list each person once). With a single
    candidate on each side, p' = p."""
    src = [r.source for r in records]
    odds = [x / (1 - x) if x < 1 - 1e-12 else 1e12 for x in p]
    side = defaultdict(float)                 # (record, source) -> summed odds
    for k, (a, b) in enumerate(pairs):
        if src[a] == src[b]:
            continue
        if once.get(src[b], {}).get("once"):
            side[(a, src[b])] += odds[k]
        if once.get(src[a], {}).get("once"):
            side[(b, src[a])] += odds[k]
    out = list(p)
    for k, (a, b) in enumerate(pairs):
        if src[a] == src[b]:
            continue
        ra = side.get((a, src[b]), 0.0) if once.get(src[b], {}).get("once") else 0.0
        rb = side.get((b, src[a]), 0.0) if once.get(src[a], {}).get("once") else 0.0
        if not ra and not rb:
            continue
        o = odds[k]
        d = 1.0 + (ra - o if ra else 0.0) + (rb - o if rb else 0.0) + o
        out[k] = min(p[k], o / d)
    return out


def value_tf_terms(records, pairs, vecs, weight=1.0):
    """Log adjustment for agreeing on a common or a rare value (Splink-style term
    frequency): agreeing on value v is worth log(sum_w f_w^2) - log(f_v) more than
    an average agreement, f counted over records that carry the field."""
    adj = [0.0] * len(pairs)
    if weight == 0:
        return adj
    for f, key in (("country", lambda r: r.country), ("role", lambda r: " ".join(sorted(norm_text_tokens(r.role))) if r.role else None)):
        vals = [key(r) for r in records]
        cnt = Counter(v for v in vals if v)
        tot = sum(cnt.values())
        if not tot:
            continue
        s2 = sum((c / tot) ** 2 for c in cnt.values())
        agree = LEVELS[f].index("agree")
        for k, (a, b) in enumerate(pairs):
            if vecs[k][f] == agree:
                fv = max(cnt.get(vals[a], 1), cnt.get(vals[b], 1)) / tot
                adj[k] += weight * (math.log(s2) - math.log(fv))
    return adj


@dataclass
class Result:
    records: list
    sources: list
    config: Config
    pairs: list = field(default_factory=list)
    pair_index: dict = field(default_factory=dict)
    vecs: list = field(default_factory=list)
    name_scores: list = field(default_factory=list)
    log_r: list = field(default_factory=list)
    logit: list = field(default_factory=list)
    p: list = field(default_factory=list)
    p_lo: list = field(default_factory=list)
    p_hi: list = field(default_factory=list)
    decision: list = field(default_factory=list)
    source_once: dict = field(default_factory=dict)
    unscored_p: float | None = None
    groups: list = field(default_factory=list)
    group_verdict: dict = field(default_factory=dict)
    dependence: dict = field(default_factory=dict)
    population: dict = field(default_factory=dict)
    missed: dict = field(default_factory=dict)
    contradictions: dict = field(default_factory=dict)
    model: FSModel | None = None
    calibrator: Isotonic | None = None
    iterations: int = 0
    blocking: dict = field(default_factory=dict)
    label_report: dict = field(default_factory=dict)
    tau: float = 0.5

    # -------------------------------------------------------------- explain
    def explain(self, a: int, b: int) -> dict:
        key = (min(a, b), max(a, b))
        k = self.pair_index[key]
        v = self.vecs[k]
        ra, rb = self.records[key[0]], self.records[key[1]]
        contrib = self.model.contributions(v, self.log_r[k])
        return {
            "records": [ra.id, rb.id], "p": round(self.p[k], 4),
            "interval90": [round(self.p_lo[k], 4), round(self.p_hi[k], 4)], "decision": self.decision[k],
            "levels": {f: level_name(f, v[f]) for f in self.model.fields},
            "evidence_log_odds": {f: round(x, 3) for f, x in contrib.items()},
            "name_pairs": [list(x) for x in name_explanation(ra, rb)],
            "name_score": round(self.name_scores[k], 4),
        }

    def to_dict(self, max_pairs: int = 5000) -> dict:
        rid = [r.id for r in self.records]
        order = sorted(range(len(self.pairs)), key=lambda k: -self.p[k])[:max_pairs]
        return {
            "config": self.config.as_dict(),
            "iterations": self.iterations,
            "blocking": self.blocking,
            "model": self.model.to_dict() if self.model else None,
            "calibrator": self.calibrator.to_dict() if self.calibrator else None,
            "groups": [{"records": [rid[i] for i in g], **self.group_verdict.get(tuple(g), {})}
                       for g in self.groups if len(g) > 1],
            "pairs": [{"a": rid[self.pairs[k][0]], "b": rid[self.pairs[k][1]], "p": round(self.p[k], 4),
                       "interval90": [round(self.p_lo[k], 4), round(self.p_hi[k], 4)],
                       "decision": self.decision[k],
                       "levels": {f: level_name(f, self.vecs[k][f]) for f in self.model.fields}} for k in order],
            "dependence": [{"sources": list(k), **{x: (round(y, 4) if isinstance(y, float) else y) for x, y in v.items()}}
                           for k, v in sorted(self.dependence.items())],
            "population": self.population,
            "missed": self.missed,
            "labels": self.label_report,
            "contradictions": {k: [[rid[a], rid[b], round(p, 4)] for a, b, p in v] for k, v in self.contradictions.items()},
        }


def _labels_to_index(labels, records, pairs, pair_index):
    """labels: iterable of (record_id_a, record_id_b, 0/1). Unscored labelled pairs are added."""
    pos = {r.id: i for i, r in enumerate(records)}
    out, purpose = {}, {}
    for item in labels or []:
        a, b, y = item[0], item[1], item[2]
        if a not in pos or b not in pos or a == b:
            continue
        key = (min(pos[a], pos[b]), max(pos[a], pos[b]))
        if key not in pair_index:
            pair_index[key] = len(pairs)
            pairs.append(key)
        out[pair_index[key]] = int(y)
        purpose[pair_index[key]] = item[3] if len(item) > 3 else "review"
    return out, purpose


def expected_f1_threshold(p: list[float], lo: float = 0.2, hi: float = 0.8) -> float:
    """The threshold t that maximises the F1 expected under the model's own probabilities:

        E[F1](t) ~ 2 * sum_{p_k >= t} p_k / ( #{p_k >= t} + sum_k p_k )

    Uses no labels. Searched between lo and hi in steps of 0.01."""
    if not p:
        return 0.5
    total = sum(p)
    ps = sorted(p, reverse=True)
    best, best_t = -1.0, 0.5
    cum, j = 0.0, 0
    for step in range(int(round(hi * 100)), int(round(lo * 100)) - 1, -1):
        t = step / 100
        while j < len(ps) and ps[j] >= t:
            cum += ps[j]
            j += 1
        f = 2 * cum / (j + total) if (j + total) else 0.0
        if f > best:
            best, best_t = f, t
    return best_t


def pattern_correction(model, vecs, L, lab, purpose, cfg):
    """Reviewer labels correct the model where it is wrong, pattern by pattern.

    For a comparison pattern c (one level per field) with model mean probability
    pbar_c, and reviewer labels on n_c of its pairs, the corrected rate is

        q_c = (k_c + s * pbar_c) / (n_c + s)

    with s = pattern_prior and k_c the labelled matches counted softly: a label is
    replaced by the probability that the pair is a match given the label, the
    model and the reviewer's error rate e,

        P(match | label 1) = p (1-e) / (p (1-e) + (1-p) e)
        P(match | label 0) = p e / (p e + (1-p)(1-e)).

    Every pair in pattern c then moves by logit(q_c) - logit(pbar_c). e is
    estimated from check items (pairs the model is sure of, put in the queue on
    purpose): e = (wrong checks + 1) / (checks + 20), a Beta(1, 19) prior, so with
    no checks e starts at 5%.
    """
    pats = [tuple(v[f] for f in model.fields) for v in vecs]
    checks = [k for k in lab if purpose.get(k) == "check"]
    wrong = sum(1 for k in checks if (sigmoid(L[k]) >= 0.5) != bool(lab[k]))
    e = cfg.reviewer_error if cfg.reviewer_error is not None else (wrong + 1) / (len(checks) + 20)
    e = min(max(e, 1e-4), 0.45)
    s = cfg.pattern_prior
    by = {}
    for k, pat in enumerate(pats):
        by.setdefault(pat, []).append(k)
    shift = {}
    report = {}
    lab_by_pat = {}
    for k, y in lab.items():
        lab_by_pat.setdefault(pats[k], []).append((k, y))
    for pat, items in lab_by_pat.items():
        ks = by[pat]
        pbar = sum(sigmoid(L[k]) for k in ks) / len(ks)
        soft = 0.0
        for k, y in items:
            pk = sigmoid(L[k])
            soft += (pk * (1 - e)) / (pk * (1 - e) + (1 - pk) * e) if y else (pk * e) / (pk * e + (1 - pk) * (1 - e))
        q = (soft + s * pbar) / (len(items) + s)
        q = min(max(q, 1e-6), 1 - 1e-6)
        pb = min(max(pbar, 1e-6), 1 - 1e-6)
        d = math.log(q / (1 - q)) - math.log(pb / (1 - pb))
        shift[pat] = d
        report["|".join(LEVELS[f][l] for f, l in zip(model.fields, pat))] = {
            "pairs": len(ks), "labels": len(items), "model_rate": round(pbar, 4), "corrected_rate": round(q, 4)}
    newL = [x + shift.get(pat, 0.0) for x, pat in zip(L, pats)]
    # a labelled pair itself takes the label, softened by the reviewer error rate
    for k, y in lab.items():
        pk = sigmoid(L[k])
        post = (pk * (1 - e)) / (pk * (1 - e) + (1 - pk) * e) if y else (pk * e) / (pk * e + (1 - pk) * (1 - e))
        post = min(max(post, 1e-6), 1 - 1e-6)
        newL[k] = math.log(post / (1 - post))
    out = {"reviewer_error_used": round(e, 4), "checks": len(checks), "checks_wrong": wrong, "patterns": report,
           "_shift_by_pair": [shift.get(pat, 0.0) for pat in pats]}
    return newL, out


def _random_pairs(n, m, seed):
    import random
    rng = random.Random(seed + 1)
    out = []
    if n < 2:
        return out
    for _ in range(m):
        a, b = rng.randrange(n), rng.randrange(n)
        if a != b:
            out.append((min(a, b), max(a, b)))
    return out


def run(records: list[Record], sources: list[Source] | None = None, labels=None,
        config: Config | None = None) -> Result:
    cfg = config or Config()
    n = len(records)
    res = Result(records=records, sources=sources or [], config=cfg)
    pairs, res.blocking = candidate_pairs(records, cfg.max_block)
    pair_index = {pr: k for k, pr in enumerate(pairs)}
    kinds = res.blocking.pop("kinds")
    lab, purpose = _labels_to_index(labels, records, pairs, pair_index)
    kinds += [{"label"}] * (len(pairs) - len(kinds))
    freq = NameFrequency([r.name_latin for r in records])
    log_r = [math.log(freq.pair(records[a].name_latin, records[b].name_latin)) for a, b in pairs]
    resolver = LinkResolver(records) if cfg.use_collective and any(r.links for r in records) else None
    if not resolver and any(r.links for r in records):
        resolver = LinkResolver(records)        # links still compared, but without the collective passes
    iters = max(2, cfg.collective_iters) if cfg.use_collective else 1
    out_pairs, out_total = sample_outside(records, set(pairs), cfg.outside_sample, cfg.seed)
    out_log_r = [math.log(freq.pair(records[a].name_latin, records[b].name_latin)) for a, b in out_pairs]
    groups, model, cal, p, L, vecs, ns = None, None, None, [], [], [], []
    fields = tuple(cfg.fields)
    if cfg.workers != 1:
        from .compare import prefill_names
        prefill_names([(records[a].name_latin, records[b].name_latin) for a, b in list(pairs) + list(out_pairs)],
                      cfg.workers if cfg.workers > 0 else _default_workers())
    base = None
    for it in range(max(1, iters)):
        if resolver:
            resolver.resolve(groups if cfg.use_collective else None)
        if groups is not None and cfg.use_collective:
            # recount name frequencies over the people found so far
            freq = NameFrequency([r.name_latin for r in records], groups=groups)
            log_r = [math.log(freq.pair(records[a].name_latin, records[b].name_latin)) for a, b in pairs]
            out_log_r = [math.log(freq.pair(records[a].name_latin, records[b].name_latin)) for a, b in out_pairs]
        if base is None:
            # every field but links is fixed across the passes: compare each pair once
            base = [compare_base(records[a], records[b]) for a, b in pairs]
            obase = [compare_base(records[a], records[b])[0] for a, b in out_pairs]
            ns = [x[1] for x in base]
            if len(pairs) > 200_000:
                clear_name_caches()          # large run: the per-pair results above are all it needs
        vecs = [with_links(bv, resolver.shared(a, b) if resolver else None) for (bv, _), (a, b) in zip(base, pairs)]
        model = FSModel(fields, cfg.alpha, cfg.tf_weight if cfg.use_tf else 0.0, cfg.m_prior)
        ovecs = [with_links(bv, resolver.shared(a, b) if resolver else None) for bv, (a, b) in zip(obase, out_pairs)]
        w_out = (out_total / len(out_pairs)) if out_pairs else 0.0
        model.train(vecs, log_r, kinds, ovecs, out_log_r, w_out, lab)
        L = model.log_odds_many(vecs, log_r)
        vt = value_tf_terms(records, pairs, vecs) if cfg.value_tf else [0.0] * len(pairs)
        L = [x + y for x, y in zip(L, vt)]
        res.label_report = {}
        if lab:
            L, res.label_report = pattern_correction(model, vecs, L, lab, purpose, cfg)
        cal = None
        calk = sorted(k for k in lab if purpose.get(k) == "calibration")
        if cfg.use_calibration and len(calk) >= cfg.min_labels_for_calibration and 0 < sum(lab[k] for k in calk) < len(calk):
            cal = Isotonic().fit([L[k] for k in calk], [lab[k] for k in calk])
        p = [cal(x) if cal else sigmoid(x) for x in L]
        once = learn_one_per_person(records, pairs, vecs, sources, cfg.min_source_checks)
        if cfg.one_to_one and cfg.one_per_source != "off":
            once_used = once if cfg.one_per_source == "learned" else {s: {"once": True} for s in once}
            p2 = one_to_one_odds(records, pairs, p, once_used)
            shift = [logit(min(max(b, 1e-12), 1 - 1e-12)) - logit(min(max(a, 1e-12), 1 - 1e-12)) for a, b in zip(p, p2)]
            p = p2
            L = [x + d for x, d in zip(L, shift)]
        else:
            shift = [0.0] * len(pairs)
        cannot = {pairs[k] for k, v in enumerate(vecs) if v["ids"] == 1} if cfg.hard_id_conflict else set()
        tau = expected_f1_threshold(p) if cfg.auto_tau else cfg.tau
        res.tau = tau
        if cfg.one_per_source == "all":
            excl = [r.source for r in records]
        elif cfg.one_per_source == "learned":
            excl = [r.source if once[r.source]["once"] else None for r in records]
        else:
            excl = None
        w_un = 0.0
        if cfg.unscored == "model" and ovecs:
            # P(same person) for a pair blocking never scored, from the random sample of such pairs
            vt_out = value_tf_terms(records, out_pairs, ovecs) if cfg.value_tf else [0.0] * len(out_pairs)
            p_un = sum(sigmoid(x + t) for x, t in zip(model.log_odds_many(ovecs, out_log_r), vt_out)) / len(ovecs)
            p_un = min(max(p_un, 1e-12), 0.5)
            w_un = logit(p_un) - logit(tau)
        res.source_once, res.unscored_p = once, (sigmoid(w_un + logit(tau)) if w_un else None)
        new_groups = correlation_cluster(n, {pairs[k]: p[k] for k in range(len(pairs))}, tau, cannot,
                                         exclusive=excl, w_unscored=min(w_un, 0.0))
        res.iterations = it + 1
        if new_groups == groups:
            break
        groups = new_groups
    res.pairs, res.pair_index, res.vecs, res.name_scores, res.log_r = pairs, pair_index, vecs, ns, log_r
    res.logit, res.p, res.model, res.calibrator, res.groups = L, p, model, cal, groups
    # intervals and decisions
    iv = model.intervals(vecs, log_r, cfg.interval_samples, cfg.seed)
    iv = [(a + t + sh, b + t + sh) for (a, b), t, sh in zip(iv, vt, shift)]
    shift = res.label_report.get("_shift_by_pair") if res.label_report else None
    if shift:
        iv = [(a + shift[k], b + shift[k]) for k, (a, b) in enumerate(iv)]
        res.label_report.pop("_shift_by_pair", None)
    f = cal if cal else sigmoid
    res.p_lo = [f(a) for a, _ in iv]
    res.p_hi = [f(b) for _, b in iv]
    dec = []
    for k in range(len(pairs)):
        pk, lo, hi = p[k], res.p_lo[k], res.p_hi[k]
        if (lo < res.tau <= hi) or abs(pk - res.tau) < cfg.abstain_margin:
            dec.append("abstain")
        else:
            dec.append("match" if pk >= res.tau else "non-match")
    res.decision = dec
    # contradictions
    scored = {pairs[k]: p[k] for k in range(len(pairs))}
    inside, split = contradictions(groups, scored)
    res.contradictions = {"inside_group": inside, "split_strong_links": split}
    # source dependence and population estimate
    res.dependence = source_dependence(records, groups) if cfg.use_dependence else {}
    srcs = sorted({r.source for r in records})
    smap = merge_dependent(srcs, res.dependence) if cfg.use_dependence else None
    res.population = chao(groups, records, smap)
    if smap:
        res.population["merged_sources"] = {s: t for s, t in smap.items() if s != t}
    res.population["linkage_adjusted"] = chao_sampled(groups, records, pairs, p, res.tau, smap)
    # missed links
    p_out = []
    for v, lr in zip(ovecs, out_log_r):
        x = model.log_odds(v, lr)
        p_out.append(cal(x) if cal else sigmoid(x))
    res.missed = missed_links(p, res.tau, p_out, out_total)
    # challenger
    gid = {}
    for g, mem in enumerate(groups):
        for i in mem:
            gid[i] = g
    best_out = {}
    for k, (a, b) in enumerate(pairs):
        if gid[a] != gid[b]:
            for x, y in ((a, b), (b, a)):
                if x not in best_out or L[k] > best_out[x][1]:
                    best_out[x] = (y, L[k])
    n_pop = cfg.n_pop
    if not n_pop:
        adj = res.population.get("linkage_adjusted") or {}
        n_pop = int(adj.get("mean") or res.population.get("estimate") or res.population.get("observed") or len(records))
    res.population["n_pop_used_by_challenger"] = n_pop
    ctx = {"records": records, "pair_index": pair_index, "vecs": vecs, "p": p, "logit": L, "model": model,
           "log_r": log_r, "freq": freq, "tau": res.tau, "n_pop": n_pop, "dep": res.dependence,
           "best_out": best_out, "contradictions_in": {(a, b) for a, b, _ in inside}}
    for g in groups:
        if len(g) > 1:
            res.group_verdict[tuple(g)] = challenge(g, ctx) if cfg.use_challenger else {"verdict": "accept", "objections": []}
    return res
