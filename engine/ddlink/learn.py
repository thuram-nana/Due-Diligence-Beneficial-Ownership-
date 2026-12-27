# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Learning from reviewers, with a guard against bad corrections.

1. Review queue: the pairs whose answer is least certain, ranked by
   closeness of p to the threshold, widened by the width of the 90% interval,
   with at most `per_pattern` pairs of the same comparison pattern so one
   reviewer session covers many kinds of evidence.

2. Guarded update. Labels are split once, by a hash of the pair, into a
   training part and a held-out part (20%; labels marked gold are always held
   out). A new model is trained on the training labels and compared with the
   current one on the held-out labels:
     - accepted only if held-out log loss does not rise by more than `tolerance`
       and no gold label is now answered wrongly;
     - otherwise rejected, and the current model is kept.
   Before training, a new label is quarantined (kept out and sent for a second
   review) when it contradicts the current model at p > 0.995 or p < 0.005 and
   the pair has hard evidence: an identifier that agrees or conflicts, or a
   full date of birth that agrees or conflicts. One reviewer's slip on such a
   pair cannot then pull the model.

Every update is logged with its numbers, and every model version is kept so
it can be rolled back.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field

from .calibrate import log_loss
from .compare import LEVELS
from .engine import Config, run


def review_queue(result, k: int = 20, labelled: set | None = None, per_pattern: int = 3,
                 mix: tuple = (0.7, 0.2, 0.1), seed: int = 5) -> list[dict]:
    """A mixed queue for one review session:

    review       (70%) the least certain pairs, at most per_pattern per comparison pattern;
    calibration  (20%) a random sample spread evenly over ten bands of p, for the
                 calibration map, which needs labels that were not picked for being hard;
    check        (10%) pairs the model is sure of (p > 0.99 or p < 0.01), to measure how
                 often reviewers themselves err.
    Each item says which kind it is, but a reviewer should not be told."""
    import random
    rng = random.Random(seed + len(labelled or ()))
    labelled = labelled or set()
    tau = result.tau
    rid = [r.id for r in result.records]

    def free(i):
        a, b = result.pairs[i]
        return (rid[a], rid[b]) not in labelled and (rid[b], rid[a]) not in labelled

    def item(i, kind, u=None):
        a, b = result.pairs[i]
        return {"a": rid[a], "b": rid[b], "p": round(result.p[i], 4), "purpose": kind,
                "uncertainty": None if u is None else round(u, 4),
                "a_name": result.records[a].name, "b_name": result.records[b].name,
                "levels": {f: LEVELS[f][result.vecs[i][f]] for f in result.model.fields}}

    n_rev, n_cal = int(round(k * mix[0])), int(round(k * mix[1]))
    n_chk = max(0, k - n_rev - n_cal)
    out, taken = [], set()
    scored = []
    for i in range(len(result.pairs)):
        if not free(i):
            continue
        p = result.p[i]
        width = result.p_hi[i] - result.p_lo[i]
        scored.append(((1 - abs(p - tau) / max(tau, 1 - tau)) * (1 + width), i))
    scored.sort(key=lambda t: (-t[0], t[1]))
    per = {}
    for u, i in scored:
        if len([o for o in out if o["purpose"] == "review"]) >= n_rev:
            break
        pat = tuple(result.vecs[i][f] for f in result.model.fields)
        if per.get(pat, 0) >= per_pattern:
            continue
        per[pat] = per.get(pat, 0) + 1
        out.append(item(i, "review", u))
        taken.add(i)
    bands = [[] for _ in range(10)]
    for i in range(len(result.pairs)):
        if i not in taken and free(i):
            bands[min(9, int(result.p[i] * 10))].append(i)
    bands = [b for b in bands if b]
    j = 0
    while n_cal > 0 and bands:
        b = bands[j % len(bands)]
        if b:
            i = b.pop(rng.randrange(len(b)))
            out.append(item(i, "calibration"))
            taken.add(i)
            n_cal -= 1
        bands = [x for x in bands if x]
        j += 1
    sure = [i for i in range(len(result.pairs)) if i not in taken and free(i)
            and (result.p[i] > 0.99 or result.p[i] < 0.01)]
    rng.shuffle(sure)
    hi = [i for i in sure if result.p[i] > 0.99][: (n_chk + 1) // 2]
    lo = [i for i in sure if result.p[i] < 0.01][: n_chk - len(hi)]
    out += [item(i, "check") for i in hi + lo]
    return out


def _held_out(a: str, b: str, frac: float = 0.2) -> bool:
    x, y = sorted((a, b))
    h = int(hashlib.sha256(f"{x}|{y}".encode()).hexdigest()[:8], 16)
    return (h % 1000) < frac * 1000


def _hard(v: dict) -> bool:
    return LEVELS["ids"][v["ids"]] in ("agree", "conflict") or LEVELS["dob"][v["dob"]] in ("exact", "conflict")


@dataclass
class Label:
    a: str
    b: str
    y: int
    purpose: str = "review"
    reviewer: str = ""
    gold: bool = False
    at: float = field(default_factory=time.time)


@dataclass
class Learner:
    records: list
    sources: list = field(default_factory=list)
    config: Config = field(default_factory=Config)
    labels: list = field(default_factory=list)
    quarantine: list = field(default_factory=list)
    versions: list = field(default_factory=list)
    log: list = field(default_factory=list)
    tolerance: float = 0.01
    result: object = None

    def _split(self, labels):
        train, hold = [], []
        for l in labels:
            (hold if (l.gold or _held_out(l.a, l.b)) else train).append(l)
        return train, hold

    def _score(self, result, hold):
        pos = {r.id: i for i, r in enumerate(result.records)}
        ps, ys, gold_wrong = [], [], 0
        for l in hold:
            i, j = pos.get(l.a), pos.get(l.b)
            if i is None or j is None:
                continue
            k = result.pair_index.get((min(i, j), max(i, j)))
            p = result.p[k] if k is not None else 0.0
            ps.append(p)
            ys.append(l.y)
            if l.gold and (p >= result.tau) != bool(l.y):
                gold_wrong += 1
        return (log_loss(ps, ys) if ys else None), gold_wrong, len(ys)

    def fit(self):
        train, _ = self._split(self.labels)
        self.result = run(self.records, self.sources, [(l.a, l.b, l.y, l.purpose) for l in train], self.config)
        self.versions.append({"labels": len(train), "model": self.result.model.to_dict()})
        return self.result

    def add(self, new_labels: list[Label]) -> dict:
        if self.result is None:
            self.fit()
        cur = self.result
        pos = {r.id: i for i, r in enumerate(self.records)}
        accepted, held = [], []
        for l in new_labels:
            i, j = pos.get(l.a), pos.get(l.b)
            k = cur.pair_index.get((min(i, j), max(i, j))) if i is not None and j is not None else None
            if k is not None:
                p = cur.p[k]
                if _hard(cur.vecs[k]) and ((l.y == 0 and p > 0.995) or (l.y == 1 and p < 0.005)):
                    held.append(l)
                    continue
            accepted.append(l)
        self.quarantine.extend(held)
        candidate = self.labels + accepted
        train, hold = self._split(candidate)
        new = run(self.records, self.sources, [(l.a, l.b, l.y, l.purpose) for l in train], self.config)
        old_ll, old_gw, n = self._score(cur, hold)
        new_ll, new_gw, _ = self._score(new, hold)
        ok = True
        reason = "accepted"
        if old_ll is not None and new_ll is not None and new_ll > old_ll + self.tolerance:
            ok, reason = False, f"held-out log loss rose from {old_ll:.4f} to {new_ll:.4f}"
        if new_gw > old_gw:
            ok, reason = False, f"{new_gw - old_gw} gold label(s) now answered wrongly"
        entry = {"at": time.time(), "offered": len(new_labels), "quarantined": len(held),
                 "train_labels": len(train), "held_out": n, "old_log_loss": old_ll, "new_log_loss": new_ll,
                 "decision": reason}
        self.log.append(entry)
        if ok:
            self.labels = candidate
            self.result = new
            self.versions.append({"labels": len(train), "model": new.model.to_dict()})
        return entry

    def rollback(self, version: int) -> None:
        from .fs import FSModel
        v = self.versions[version]
        self.result.model = FSModel.from_dict(v["model"])

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"labels": [l.__dict__ for l in self.labels], "quarantine": [l.__dict__ for l in self.quarantine],
                       "log": self.log, "versions": self.versions}, fh, indent=1)
