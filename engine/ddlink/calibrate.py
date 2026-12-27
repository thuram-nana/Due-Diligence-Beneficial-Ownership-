# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Isotonic calibration (pool adjacent violators) and scoring metrics.

Fellegi-Sunter posteriors assume the fields are independent given match
status. They rarely are, so raw posteriors tend to be over-confident (Xu et
al., Annals of Applied Statistics 2019, model the dependence directly). With
reviewer labels we instead learn a monotone map from model log-odds to the
observed match rate. Monotone means the ranking never changes; only the
probabilities move to what the labels support.
"""
from __future__ import annotations

import bisect
import math


class Isotonic:
    def __init__(self):
        self.xs: list[float] = []
        self.ys: list[float] = []
        self.n = 0

    def fit(self, x: list[float], y: list[int], prior: float = 1.0) -> "Isotonic":
        """x: log-odds, y: 0/1 labels. A pseudo-count of `prior` pulls each block
        toward 0.5 so a block of three labels cannot claim certainty."""
        pts = sorted(zip(x, y))
        blocks = []  # [sum_y, count, min_x, max_x]
        for xi, yi in pts:
            blocks.append([yi, 1, xi, xi])
            while len(blocks) > 1 and _mean(blocks[-2], prior) >= _mean(blocks[-1], prior):
                b = blocks.pop()
                a = blocks[-1]
                a[0] += b[0]; a[1] += b[1]; a[3] = b[3]
        self.xs = [(b[2] + b[3]) / 2 for b in blocks]
        self.ys = [_mean(b, prior) for b in blocks]
        self.n = len(pts)
        return self

    def __call__(self, x: float) -> float:
        if not self.xs:
            return 1 / (1 + math.exp(-x))
        i = bisect.bisect_left(self.xs, x)
        if i <= 0:
            return self.ys[0]
        if i >= len(self.xs):
            return self.ys[-1]
        x0, x1, y0, y1 = self.xs[i - 1], self.xs[i], self.ys[i - 1], self.ys[i]
        return y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x1 > x0 else y1

    def to_dict(self):
        return {"xs": self.xs, "ys": self.ys, "n": self.n}

    @classmethod
    def from_dict(cls, d):
        c = cls()
        c.xs, c.ys, c.n = d["xs"], d["ys"], d.get("n", 0)
        return c


def _mean(b, prior):
    return (b[0] + 0.5 * prior) / (b[1] + prior)


def brier(p: list[float], y: list[int]) -> float:
    return sum((a - b) ** 2 for a, b in zip(p, y)) / max(1, len(y))


def log_loss(p: list[float], y: list[int]) -> float:
    eps = 1e-6
    return -sum(b * math.log(max(a, eps)) + (1 - b) * math.log(max(1 - a, eps)) for a, b in zip(p, y)) / max(1, len(y))


def ece(p: list[float], y: list[int], bins: int = 10) -> float:
    """Expected calibration error with equal-width bins."""
    tot = len(y)
    if not tot:
        return 0.0
    err = 0.0
    for k in range(bins):
        lo, hi = k / bins, (k + 1) / bins
        idx = [i for i, a in enumerate(p) if (lo <= a < hi) or (k == bins - 1 and a == 1.0)]
        if idx:
            conf = sum(p[i] for i in idx) / len(idx)
            acc = sum(y[i] for i in idx) / len(idx)
            err += len(idx) / tot * abs(conf - acc)
    return err
