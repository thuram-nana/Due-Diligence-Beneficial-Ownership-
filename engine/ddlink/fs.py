# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Fellegi-Sunter latent class model, fitted by EM, with Dirichlet priors,
optional reviewer labels, a frequency (TF) adjustment on the name field and
posterior intervals.

For a candidate pair with comparison vector g = (l_f) over fields f:

    log-odds(match | g) = logit(lambda) + sum_f [log m_f(l_f) - log u_f(l_f)] - T(pair)

where m_f(l) = P(level l | match), u_f(l) = P(level l | non-match), a field at
its "missing" level contributes 0, and T is the TF term on the name field:

    T = w * log( r(pair) / rbar_l )   for name levels exact, strong, fuzzy and initials, else 0

r(pair) is the name frequency (freq.py) and rbar_l is the mean r over
non-matching pairs at that level, so the adjustment re-weights within a level
without moving the level's average. EM maximises the posterior with
Dirichlet(alpha) priors on every m_f and u_f and Beta(1,1) on lambda.
Labelled pairs have their responsibility fixed to the label.

Intervals: the expected counts after the last E-step are Dirichlet posterior
counts. Drawing m, u and lambda from those posteriors S times gives S
log-odds per comparison pattern; their 5th and 95th percentiles bound the
pair's log-odds (the TF term is held at its point value). This measures
uncertainty from limited data only, not from a wrong model; the calibration
step and the benchmark measure the rest.
"""
from __future__ import annotations

import math
import random

from .compare import LEVELS

NAME_TF_LEVELS = (0, 1, 2, 3)
TF_CLIP = 6.0


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1 / (1 + math.exp(-x))
    e = math.exp(x)
    return e / (1 + e)


def logit(p: float) -> float:
    p = min(max(p, 1e-12), 1 - 1e-12)
    return math.log(p / (1 - p))


# starting values: P(level | match) leans to agreement levels
M_INIT = {
    "name": [0.5, 0.2, 0.15, 0.08, 0.04, 0.02, 0.01],
    "dob": [0.75, 0.08, 0.04, 0.08, 0.05],
    "country": [0.95, 0.05],
    "ids": [0.97, 0.03],
    "address": [0.6, 0.25, 0.15],
    "role": [0.8, 0.2],
    "links": [0.3, 0.4, 0.3],
    "source": [0.3, 0.7],
}


class FSModel:
    def __init__(self, fields=None, alpha: float = 1.0, tf_weight: float = 1.0, m_prior: float = 10.0):
        self.fields = list(fields or LEVELS)
        self.alpha = alpha
        self.m_prior = m_prior          # pseudo-counts spread as M_INIT: a weak, stated prior on m
        self.fixed_u = {}               # field -> counts from random pairs (held fixed during EM)
        self.min_anchor_pairs = 30      # anchor-confirmed pairs needed before they set a field's m
        self.anchor_counts = {}
        self.tf_weight = tf_weight
        self.lam = 0.02
        self.m = {f: list(M_INIT[f]) for f in self.fields}
        self.u = {f: [1 / len(M_INIT[f])] * len(M_INIT[f]) for f in self.fields}
        self.rbar = {l: 1.0 for l in NAME_TF_LEVELS}
        self.cm = None
        self.cu = None
        self.n_match = 0.0
        self.n_non = 0.0
        self.iterations = 0
        self.history = []

    # ------------------------------------------------------------ helpers
    def _miss(self, f):
        return len(LEVELS[f]) - 1 if LEVELS[f][-1] == "missing" else None

    def field_bf(self, f, l) -> float:
        if l == self._miss(f):
            return 0.0
        return math.log(self.m[f][l]) - math.log(self.u[f][l])

    def tf_term(self, name_level: int, log_r: float) -> float:
        if name_level not in NAME_TF_LEVELS or self.tf_weight == 0:
            return 0.0
        t = self.tf_weight * (log_r - math.log(self.rbar[name_level]))
        return max(-TF_CLIP, min(TF_CLIP, t))

    def pattern_base(self, pat: tuple, m=None, u=None, lam=None) -> float:
        m = m or self.m
        u = u or self.u
        lam = self.lam if lam is None else lam
        s = logit(lam)
        for f, l in zip(self.fields, pat):
            if l == self._miss(f):
                continue
            s += math.log(m[f][l]) - math.log(u[f][l])
        return s

    # ------------------------------------------------------------ fit
    def set_random_u(self, random_vecs: list[dict], skip=("name",)):
        """u from random record pairs, which are almost all non-matches. Blocking selects
        pairs on the name (and a few exact keys), so u for the name is left to EM inside
        the blocks, while every other field takes its chance-agreement rate from random pairs."""
        for f in self.fields:
            if f in skip:
                continue
            k = len(LEVELS[f])
            miss = self._miss(f)
            c = [0.0] * k
            for v in random_vecs:
                if v[f] != miss:
                    c[v[f]] += 1
            c = [x + self.alpha for x in c]
            if miss is not None:
                c[miss] = 1e-9
            self.fixed_u[f] = c
        return self

    def _m_prior(self, f):
        base = list(M_INIT[f])
        miss = self._miss(f)
        if miss is not None and len(base) < len(LEVELS[f]):
            base.append(0.0)
        s = sum(base)
        return [self.m_prior * x / s + self.alpha for x in base]

    def fit(self, vecs: list[dict], log_r: list[float], labels: dict | None = None,
            iters: int = 150, tol: float = 1e-6, weights: list[float] | None = None):
        """weights: one per pair (default 1). Pairs that blocking never scored can be
        represented by a random sample of them, each weighted by (unscored pairs /
        sample size), so EM sees the whole set of record pairs and lambda and u are
        population quantities, not quantities of the blocked subset."""
        labels = labels or {}
        weights = weights or [1.0] * len(vecs)
        pats = [tuple(v[f] for f in self.fields) for v in vecs]
        uniq = sorted(set(pats))
        pid = {p: i for i, p in enumerate(uniq)}
        pidx = [pid[p] for p in pats]
        nlev = [p[self.fields.index("name")] for p in pats] if "name" in self.fields else [None] * len(pats)
        # u starts at the empirical level frequencies (most candidate pairs are non-matches)
        for fi, f in enumerate(self.fields):
            k = len(LEVELS[f])
            c = [0.0] * k
            for p, w in zip(pats, weights):
                c[p[fi]] += w
            miss = self._miss(f)
            if miss is not None:
                c[miss] = 0
            if f in self.fixed_u:
                tot = sum(self.fixed_u[f])
                self.u[f] = [x / tot for x in self.fixed_u[f]]
            else:
                tot = sum(c) + self.alpha * k
                self.u[f] = [(x + self.alpha) / tot for x in c]
            self.m[f] = list(M_INIT[f]) + ([1e-3] if miss is not None and len(M_INIT[f]) < k else [])
            s = sum(self.m[f])
            self.m[f] = [x / s for x in self.m[f]]
        prev = None
        n = len(pats)
        for it in range(iters):
            base = [self.pattern_base(p) for p in uniq]
            gp = [0.0] * len(uniq)
            gn = [0.0] * len(uniq)
            tf_num = {l: 0.0 for l in NAME_TF_LEVELS}
            tf_den = {l: 0.0 for l in NAME_TF_LEVELS}
            for i in range(n):
                nl = nlev[i]
                if i in labels:
                    w = float(labels[i])
                else:
                    w = sigmoid(base[pidx[i]] - self.tf_term(nl, log_r[i]))
                wt = weights[i]
                gp[pidx[i]] += wt * w
                gn[pidx[i]] += wt * (1 - w)
                if nl in tf_num:
                    tf_num[nl] += wt * (1 - w) * math.exp(log_r[i])
                    tf_den[nl] += wt * (1 - w)
            self._m_step(uniq, gp, gn, tf_num, tf_den)
            cur = [self.lam] + [x for f in self.fields for x in self.m[f] + self.u[f]]
            self.iterations = it + 1
            if prev is not None and max(abs(a - b) for a, b in zip(cur, prev)) < tol:
                break
            prev = cur
        self._fix_orientation()
        return self

    def _m_step(self, uniq, gp, gn, tf_num, tf_den):
        a = self.alpha
        sg, sn = sum(gp), sum(gn)
        self.n_match, self.n_non = sg, sn
        self.lam = (sg + 1) / (sg + sn + 2)
        self.cm, self.cu = {}, {}
        for fi, f in enumerate(self.fields):
            k = len(LEVELS[f])
            miss = self._miss(f)
            cm, cu = [0.0] * k, [0.0] * k
            for p, wp, wn in zip(uniq, gp, gn):
                l = p[fi]
                if l == miss:
                    continue
                cm[l] += wp
                cu[l] += wn
            self.cm[f] = [x + pr for x, pr in zip(cm, self._m_prior(f))]
            self.cu[f] = list(self.fixed_u[f]) if f in self.fixed_u else [x + a for x in cu]
            if miss is not None:
                self.cm[f][miss] = self.cu[f][miss] = 1e-9   # "missing" carries no evidence
            tm, tu = sum(self.cm[f]), sum(self.cu[f])
            self.m[f] = [x / tm for x in self.cm[f]]
            self.u[f] = [x / tu for x in self.cu[f]]
        # TF reference: mean name frequency of non-matching pairs at each agreeing name level
        for l in NAME_TF_LEVELS:
            self.rbar[l] = max(tf_num[l] / tf_den[l], 1e-12) if tf_den[l] > 1e-9 else 1.0

    def _fix_orientation(self):
        """If EM swapped the classes, an exact name agreement would count against a
        match. Swap back."""
        if "name" in self.fields and self.field_bf("name", 0) < 0:
            self.m, self.u = self.u, self.m
            self.cm, self.cu = self.cu, self.cm
            self.lam = 1 - self.lam

    # ------------------------------------------------------------ staged training
    def _em(self, pats, log_r, weights, labels, active, learn_m, learn_u, iters=150, tol=1e-6):
        """EM over the given patterns with only `active` fields in the likelihood;
        m is updated for fields in learn_m, u for fields in learn_u, lambda always."""
        fi = {f: self.fields.index(f) for f in active}
        uniq = sorted(set(pats))
        pid = {p: i for i, p in enumerate(uniq)}
        pidx = [pid[p] for p in pats]
        nameidx = self.fields.index("name") if "name" in active else None
        prev = None
        n = len(pats)
        # Pairs that share the pattern, name level, name-frequency term, label and weight
        # contribute the same amount, so each such group is computed once and counted.
        groups = {}
        for i in range(n):
            key = (pidx[i], pats[i][nameidx] if nameidx is not None else None, log_r[i],
                   labels[i] if i in labels else None, weights[i])
            groups[key] = groups.get(key, 0) + 1
        keys = list(groups)
        pidx = [k[0] for k in keys]
        nls = [k[1] for k in keys]
        log_r = [k[2] for k in keys]
        labw = [k[3] for k in keys]
        weights = [k[4] * c for k, c in groups.items()]
        n = len(keys)
        rexp = [math.exp(x) for x in log_r]
        tfw = self.tf_weight
        exp = math.exp
        for it in range(iters):
            base = []
            for p in uniq:
                x = logit(self.lam)
                for f in active:
                    l = p[fi[f]]
                    if l != self._miss(f):
                        x += math.log(self.m[f][l]) - math.log(self.u[f][l])
                base.append(x)
            gp = [0.0] * len(uniq)
            gn = [0.0] * len(uniq)
            tf_num = {l: 0.0 for l in NAME_TF_LEVELS}
            tf_den = {l: 0.0 for l in NAME_TF_LEVELS}
            # inlined sigmoid and tf_term: the same arithmetic, without the call overhead
            lrb = {l: math.log(self.rbar[l]) for l in NAME_TF_LEVELS} if tfw != 0 else {}
            for i in range(n):
                nl = nls[i]
                lv = labw[i]
                k = pidx[i]
                if lv is not None:
                    w = float(lv)
                else:
                    x = base[k]
                    if nl in lrb:
                        t = tfw * (log_r[i] - lrb[nl])
                        x = x - max(-TF_CLIP, min(TF_CLIP, t))
                    if x >= 0:
                        w = 1 / (1 + exp(-x))
                    else:
                        e = exp(x)
                        w = e / (1 + e)
                wt = weights[i]
                gp[k] += wt * w
                gn[k] += wt * (1 - w)
                if nl in tf_num:
                    tf_num[nl] += wt * (1 - w) * rexp[i]
                    tf_den[nl] += wt * (1 - w)
            sg, sn = sum(gp), sum(gn)
            self.lam = (sg + 1) / (sg + sn + 2)
            self.n_match, self.n_non = sg, sn
            for f in active:
                k = len(LEVELS[f])
                miss = self._miss(f)
                cm, cu = [0.0] * k, [0.0] * k
                for p, wp, wn in zip(uniq, gp, gn):
                    l = p[fi[f]]
                    if l == miss:
                        continue
                    cm[l] += wp
                    cu[l] += wn
                if f in learn_m:
                    self.cm[f] = [x + pr for x, pr in zip(cm, self._m_prior(f))]
                    if miss is not None:
                        self.cm[f][miss] = 1e-9
                    t = sum(self.cm[f])
                    self.m[f] = [x / t for x in self.cm[f]]
                if f in learn_u:
                    self.cu[f] = [x + self.alpha for x in cu]
                    if miss is not None:
                        self.cu[f][miss] = 1e-9
                    t = sum(self.cu[f])
                    self.u[f] = [x / t for x in self.cu[f]]
            if nameidx is not None:
                for l in NAME_TF_LEVELS:
                    self.rbar[l] = max(tf_num[l] / tf_den[l], 1e-12) if tf_den[l] > 1e-9 else self.rbar[l]
            cur = [self.lam] + [x for f in active for x in self.m[f] + self.u[f]]
            if prev is not None and max(abs(a - b) for a, b in zip(cur, prev)) < tol:
                return it + 1
            prev = cur
        return iters

    def train(self, vecs, log_r, kinds, rvecs, rlog_r, w_out, labels=None):
        """Staged training, in the order Splink recommends:

        1. u for every field from random pairs (almost all non-matches).
        2. m for the non-name fields by EM on the name-blocked pairs, with the name
           left out of the likelihood (it chose those pairs, so it cannot also judge them).
        3. m for the name by EM on pairs blocked on a date of birth or an identifier,
           with those two fields left out. If there are too few such pairs, the
           stated prior on the name's m is kept.
        2b. m for each non-name field once more, counted on pairs that an agreeing
           identifier, or an agreeing full date of birth with a close name, already
           confirms, when there are at least 30 such pairs with that field present.
        4. lambda and u for the name by EM over all pairs (blocked pairs plus the
           weighted random sample), with every m held fixed.
        Labelled pairs keep their label in every stage."""
        labels = labels or {}
        self.cm, self.cu = {}, {}
        # 1. u from random pairs
        for f in self.fields:
            k = len(LEVELS[f])
            miss = self._miss(f)
            c = [0.0] * k
            for v in rvecs:
                if v[f] != miss:
                    c[v[f]] += 1
            c = [x + self.alpha for x in c]
            if miss is not None:
                c[miss] = 1e-9
            self.cu[f] = c
            t = sum(c)
            self.u[f] = [x / t for x in c]
            self.cm[f] = self._m_prior(f)
            t = sum(self.cm[f])
            self.m[f] = [x / t for x in self.cm[f]]
        pats = [tuple(v[f] for f in self.fields) for v in vecs]
        others = [f for f in self.fields if f != "name"]
        # 2. m for the other fields, inside name blocks
        name_idx = [k for k in range(len(pats)) if kinds[k] & {"t", "n"}]
        if name_idx:
            self.lam = 0.02
            sub_lab = {j: labels[k] for j, k in enumerate(name_idx) if k in labels}
            self._em([pats[k] for k in name_idx], [log_r[k] for k in name_idx], [1.0] * len(name_idx),
                     sub_lab, others, set(others), set())
        # 2b. m for each non-name field again, from pairs that other strong evidence
        #     already confirms (an identifier that agrees, or a full date of birth that
        #     agrees together with a close name). EM inside name blocks mixes in people
        #     who share a name, which makes disagreement look common among true matches.
        self.anchor_counts = {}
        for f in others:
            fi = self.fields.index(f)
            miss = self._miss(f)
            c = [0.0] * len(LEVELS[f])
            n = 0
            for k, pt in enumerate(pats):
                if pt[fi] == miss:
                    continue
                v = vecs[k]
                anchored = (f != "ids" and LEVELS["ids"][v["ids"]] == "agree") or \
                           (f != "dob" and LEVELS["dob"][v["dob"]] == "exact" and v["name"] in (0, 1, 2))
                if k in labels:
                    anchored = bool(labels[k])
                if anchored:
                    c[pt[fi]] += 1
                    n += 1
            self.anchor_counts[f] = n
            if n >= self.min_anchor_pairs:
                self.cm[f] = [x + pr for x, pr in zip(c, self._m_prior(f))]
                if miss is not None:
                    self.cm[f][miss] = 1e-9
                t = sum(self.cm[f])
                self.m[f] = [x / t for x in self.cm[f]]
        # 3. m for the name, inside date-of-birth / identifier blocks
        anchor_idx = [k for k in range(len(pats)) if kinds[k] & {"dob", "id"}]
        self.stage3_pairs = len(anchor_idx)
        if len(anchor_idx) >= 30:
            act = ["name"] + [f for f in others if f not in ("dob", "ids")]
            self.lam = 0.1
            sub_lab = {j: labels[k] for j, k in enumerate(anchor_idx) if k in labels}
            saved_u, saved_tf = list(self.u["name"]), self.tf_weight
            self.tf_weight = 0.0
            # inside these blocks names are compared against chance agreement from random pairs
            self._em([pats[k] for k in anchor_idx], [0.0] * len(anchor_idx), [1.0] * len(anchor_idx),
                     sub_lab, act, {"name"}, set())
            self.u["name"], self.tf_weight = saved_u, saved_tf
        # 4. lambda and the name's u over all pairs, m fixed
        rpats = [tuple(v[f] for f in self.fields) for v in rvecs]
        allp = pats + rpats
        alllr = list(log_r) + list(rlog_r)
        allw = [1.0] * len(pats) + [w_out] * len(rpats)
        self.lam = 0.001
        self.iterations = self._em(allp, alllr, allw, labels, self.fields, set(), {"name"})
        self._fix_orientation()
        return self

    # ------------------------------------------------------------ predict
    def log_odds_many(self, vecs: list[dict], log_r: list[float]) -> list[float]:
        """log_odds for many pairs, computing each distinct pattern's base once."""
        cache = {}
        out = []
        for v, lr in zip(vecs, log_r):
            pat = tuple(v[f] for f in self.fields)
            b = cache.get(pat)
            if b is None:
                b = cache[pat] = self.pattern_base(pat)
            out.append(b - self.tf_term(v.get("name"), lr))
        return out

    def log_odds(self, vec: dict, log_r: float) -> float:
        pat = tuple(vec[f] for f in self.fields)
        return self.pattern_base(pat) - self.tf_term(vec.get("name"), log_r)

    def contributions(self, vec: dict, log_r: float) -> dict:
        out = {"prior": logit(self.lam)}
        for f in self.fields:
            out[f] = self.field_bf(f, vec[f])
        out["name_frequency"] = -self.tf_term(vec.get("name"), log_r)
        return out

    def intervals(self, vecs: list[dict], log_r: list[float], samples: int = 200, seed: int = 11,
                  q: tuple = (0.05, 0.95)) -> list[tuple[float, float]]:
        """5th/95th percentile log-odds per pair from the Dirichlet posteriors."""
        rng = random.Random(seed)
        pats = [tuple(v[f] for f in self.fields) for v in vecs]
        uniq = sorted(set(pats))
        draws = {p: [] for p in uniq}

        def dirichlet(c):
            xs = [rng.gammavariate(max(x, 1e-6), 1.0) for x in c]
            s = sum(xs)
            return [x / s for x in xs]

        for _ in range(samples):
            m = {f: dirichlet(self.cm[f]) for f in self.fields}
            u = {f: dirichlet(self.cu[f]) for f in self.fields}
            a, b = rng.gammavariate(self.n_match + 1, 1.0), rng.gammavariate(self.n_non + 1, 1.0)
            lam = a / (a + b)
            for p in uniq:
                draws[p].append(self.pattern_base(p, m, u, lam))
        qs = {}
        for p, xs in draws.items():
            xs.sort()
            lo = xs[int(q[0] * (len(xs) - 1))]
            hi = xs[int(q[1] * (len(xs) - 1))]
            qs[p] = (lo, hi)
        out = []
        for v, p, lr in zip(vecs, pats, log_r):
            t = self.tf_term(v.get("name"), lr)
            out.append((qs[p][0] - t, qs[p][1] - t))
        return out

    # ------------------------------------------------------------ save
    def to_dict(self) -> dict:
        return {"fields": self.fields, "alpha": self.alpha, "tf_weight": self.tf_weight, "m_prior": self.m_prior,
                "fixed_u": self.fixed_u, "lambda": self.lam,
                "m": self.m, "u": self.u, "rbar": {str(k): v for k, v in self.rbar.items()},
                "counts_m": self.cm, "counts_u": self.cu, "n_match": self.n_match, "n_non": self.n_non,
                "iterations": self.iterations}

    @classmethod
    def from_dict(cls, d: dict) -> "FSModel":
        x = cls(d["fields"], d["alpha"], d["tf_weight"], d.get("m_prior", 10.0))
        x.fixed_u = d.get("fixed_u", {})
        x.lam, x.m, x.u = d["lambda"], d["m"], d["u"]
        x.rbar = {int(k): v for k, v in d["rbar"].items()}
        x.cm, x.cu, x.n_match, x.n_non = d["counts_m"], d["counts_u"], d["n_match"], d["n_non"]
        x.iterations = d.get("iterations", 0)
        return x
