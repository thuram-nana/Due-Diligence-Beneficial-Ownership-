# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Large mode: the same model on millions of records, in bounded memory.

The standard engine (engine.run) keeps every candidate pair as a Python object, about 0.9 KB
each, and compares every pair with the full explained name match. Both limits show at about
50,000 companies on a 15 GB machine. Large mode keeps the model and changes how the work is
done:

1. Records are packed into flat arrays (text in one byte string per field with offsets), so
   eight million records take about 1.5 GB instead of about 10 GB.
2. Search keys are hashed to 64-bit numbers and sorted; a group of records that share a key is
   a block. A block larger than `max_block` (default 50, the standard engine allows 400) is split
   by year for the coarse name keys and dropped for the fine ones, as in the standard engine.
   The typo keys ("d", one letter deleted) and scan-repair keys ("o") are not used: on 35,908
   Companies House records they added 0.02% of the true matches for 2% more pairs.
3. Each pair is compared once: in the block with the smallest number among the blocks the two
   records share. Pairs are compared in parallel worker processes and stored as 15 bytes each
   (two record numbers, the comparison pattern, the key kinds, the name rarity) in files on
   disk, never all in memory at once.
4. The name level comes from fastname.name_level_fast(), which returns the same level as the
   standard engine about three times faster; the explained whole-name score is not computed.
5. The model is trained by the same staged EM (fs.FSModel.train) on a uniform random sample of
   the pairs (by default 2 million), with the random outside pairs weighted to match.
6. Every pair is scored from a table of the patterns' weights; the one-record-per-source rule,
   the threshold and the unscored-pair weight are computed as in the standard engine, with arrays.
7. Records are grouped by the same correlation clustering, run separately on each connected
   piece of the graph of pairs above the threshold. Two pieces share no positive pair, so the
   clustering never joins them; doing them one by one gives the same groups as doing all at once.

Not in large mode: the passes over linked entities, reviewer labels and calibration, the
per-pair intervals and abstain decisions, the challenger, source dependence and population
estimates. Use the standard engine for those on smaller data.

Needs numpy (pip install numpy, or the `large` extra).
"""
from __future__ import annotations

import hashlib
import math
import os
import shutil
import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field

try:
    import numpy as np
except ImportError as e:                 # pragma: no cover
    raise ImportError("large mode needs numpy: pip install numpy") from e

from .blocking import _name_block_keys
from .cluster import correlation_cluster
from .compare import LEVELS, _keyset, ocr_repair
from .engine import ONCE_ALPHA, close_share, poisson_tail
from .fastname import level_from_repaired
from .fs import FSModel, logit, sigmoid
from .records import norm_text_tokens, records_from_rows

FIELDS = tuple(LEVELS)
SIZES = [len(LEVELS[f]) for f in FIELDS]
MULT = [1]
for s_ in SIZES[:-1]:
    MULT.append(MULT[-1] * s_)
N_CODES = MULT[-1] * SIZES[-1]
if N_CODES >= 65536:                     # the pattern code is stored in 16 bits
    raise RuntimeError("too many comparison levels for large mode")
KIND_BITS = {"t": 1, "n": 2, "dob": 4, "id": 8}       # the kinds training needs (names, anchors)
KEEP_KINDS = {"t", "p", "tt", "n", "id", "dob"}
COARSE = {"t", "p"}
KIND_OF = {"t": "t", "p": "t", "tt": "t", "ty": "t", "py": "t", "n": "n", "id": "id", "dob": "dob"}
PAIR_DT = np.dtype([("a", "<i4"), ("b", "<i4"), ("code", "<u2"), ("kind", "u1"), ("logr", "<f4")])
NAME_LVL = {LEVELS["name"][i]: i for i in range(len(LEVELS["name"]))}


@dataclass
class LargeConfig:
    max_block: int = 50
    one_per_source: str = "learned"      # off | learned | all
    declared_once: tuple = ()            # sources declared to list each record's entity once
    declared_not_once: tuple = ()
    workers: int = 0                     # 0: one per core, up to 8
    train_sample: int = 2_000_000
    outside_sample: int = 5000
    min_source_checks: int = 10
    tf_weight: float = 1.0
    alpha: float = 1.0
    m_prior: float = 10.0
    value_tf: bool = True
    seed: int = 7
    workdir: str | None = None           # where the pair files go (a temporary folder by default)
    keep_pairs: bool = False             # keep the pair files after the run
    progress: bool = False


@dataclass
class LargeResult:
    n: int
    ids: list
    group: "np.ndarray"                  # group number per record
    tau: float
    pairs_scored: int
    source_once: dict
    timings: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    model: object = None

    @property
    def groups(self) -> list[list[int]]:
        order = np.argsort(self.group, kind="stable")
        g = self.group[order]
        cuts = np.flatnonzero(np.diff(g)) + 1
        return [sorted(x.tolist()) for x in np.split(order, cuts)]


# ------------------------------------------------------------------ packed records

class _Text:
    """Many strings in one bytes object with offsets."""

    def __init__(self, items: list[str]):
        enc = [(s or "").encode("utf-8") for s in items]
        self.off = np.zeros(len(enc) + 1, dtype=np.int64)
        np.cumsum([len(x) for x in enc], out=self.off[1:])
        self.buf = b"".join(enc)

    def __getitem__(self, i: int) -> str:
        return self.buf[self.off[i]:self.off[i + 1]].decode("utf-8")

    def __len__(self):
        return len(self.off) - 1


class _Rec:
    """What the comparison functions read from a record."""
    __slots__ = ("name_latin", "source", "dob_parts", "country", "ids", "address", "role")


class Packed:
    """Prepared records in flat arrays."""

    def __init__(self, rows_iter, chunk: int = 50_000, workers: int = 1):
        names, addrs, roles, idss, rid = [], [], [], [], []
        y, m, d, src, ctry = [], [], [], [], []
        src_code, ctry_code = {}, {}
        for part in _map(_prep_chunk, _chunks(_with_ids(rows_iter), chunk), workers):
            for (i_, s, nl, dp, c, ids, ad, ro) in part:
                rid.append(i_)
                names.append(nl)
                addrs.append(ad or "")
                roles.append(ro or "")
                idss.append(ids)
                y.append(-1 if dp[0] is None else dp[0])
                m.append(-1 if dp[1] is None else dp[1])
                d.append(-1 if dp[2] is None else dp[2])
                src.append(src_code.setdefault(s, len(src_code)))
                ctry.append(-1 if not c else ctry_code.setdefault(c, len(ctry_code)))
        self.n = len(rid)
        self.ids = rid
        self.name = _Text(names)
        self.address = _Text(addrs)
        self.role = _Text(roles)
        self.idstr = _Text(idss)
        self.year = np.array(y, dtype=np.int16)
        self.month = np.array(m, dtype=np.int8)
        self.day = np.array(d, dtype=np.int8)
        self.src = np.array(src, dtype=np.int32)
        self.country = np.array(ctry, dtype=np.int32)
        self.sources = sorted(src_code, key=src_code.get)
        self.countries = sorted(ctry_code, key=ctry_code.get)

    def rec(self, i: int) -> _Rec:
        r = _Rec()
        r.name_latin = self.name[i]
        r.source = int(self.src[i])
        yy, mm, dd = int(self.year[i]), int(self.month[i]), int(self.day[i])
        r.dob_parts = (None if yy < 0 else yy, None if mm < 0 else mm, None if dd < 0 else dd)
        c = int(self.country[i])
        r.country = None if c < 0 else c
        s = self.idstr[i]
        r.ids = dict(kv.split("=", 1) for kv in s.split("\x1f")) if s else {}
        a, ro = self.address[i], self.role[i]
        r.address, r.role = a or None, ro or None
        return r


def _with_ids(rows):
    """Give a record without an id the number of its row, as records_from_rows does."""
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise ValueError(f"record {i + 1} is not a set of named fields")
        if not r.get("id"):
            r = dict(r, id=f"r{i}")
        yield r


def _chunks(it, n):
    buf = []
    for x in it:
        buf.append(x)
        if len(buf) >= n:
            yield buf
            buf = []
    if buf:
        yield buf


def _prep_chunk(rows):
    out = []
    for r in records_from_rows(rows):
        ids = "\x1f".join(f"{k}={v}" for k, v in sorted(r.ids.items()))
        out.append((r.id, r.source, r.name_latin, r.dob_parts, r.country, ids, r.address, r.role))
    return out


def _default_workers():
    from .engine import _default_workers as d
    return d()


def _map(fn, items, workers):
    if workers > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(workers) as pool:
            for x in pool.imap(fn, items):
                yield x
    else:
        for x in items:
            yield fn(x)


# ------------------------------------------------------------------ blocking

_P: Packed | None = None          # the packed records, shared with forked workers


def _h(key: tuple) -> int:
    return int.from_bytes(hashlib.blake2b(repr(key).encode("utf-8"), digest_size=8).digest(), "little", signed=True)


def _keys_chunk(rng):
    lo, hi = rng
    P = _P
    hs, rs, ks, ys = [], [], [], []
    kcode = {"t": 0, "p": 1, "tt": 2, "n": 3, "id": 4, "dob": 5}
    for i in range(lo, hi):
        name = P.name[i]
        keys = [k for k in _name_block_keys(name) if k[0] in KEEP_KINDS]
        s = P.idstr[i]
        if s:
            keys += [("id",) + tuple(kv.split("=", 1)) for kv in s.split("\x1f")]
        y, m, d = int(P.year[i]), int(P.month[i]), int(P.day[i])
        if y >= 0 and m >= 0 and d >= 0:
            keys.append(("dob", y, m, d))
        for k in set(keys):
            hs.append(_h(k))
            rs.append(i)
            ks.append(kcode[k[0]])
            ys.append(y)
    return (np.array(hs, dtype=np.int64), np.array(rs, dtype=np.int32),
            np.array(ks, dtype=np.uint8), np.array(ys, dtype=np.int16))


KCODE_NAME = ["t", "p", "tt", "n", "id", "dob"]


def build_blocks(P: Packed, max_block: int, workers: int):
    """Effective blocks: (offsets into members, members, kind bits per block, per-record CSR of
    block numbers, block numbers in record order, counts). All with arrays, no per-key Python objects."""
    global _P
    _P = P
    step = 20_000
    _freeze()
    parts = list(_map(_keys_chunk, [(i, min(P.n, i + step)) for i in range(0, P.n, step)], workers))
    h = np.concatenate([p[0] for p in parts])
    r = np.concatenate([p[1] for p in parts])
    k = np.concatenate([p[2] for p in parts])
    y = np.concatenate([p[3] for p in parts])
    del parts
    order = np.lexsort((r, y, h))
    h = h[order]
    r = r[order]
    k = k[order]
    y = y[order]
    del order
    m = len(h)
    # runs of one key
    kb = np.flatnonzero(h[1:] != h[:-1]) + 1
    k_start = np.concatenate([[0], kb]).astype(np.int64)
    k_end = np.concatenate([kb, [m]]).astype(np.int64)
    k_size = k_end - k_start
    k_kind = k[k_start]                               # 0 t, 1 p, 2 tt, 3 n, 4 id, 5 dob
    coarse = (k_kind == 0) | (k_kind == 1)
    small = (k_size >= 2) & (k_size <= max_block)
    over = k_size > max_block
    # runs of one key and one year, inside oversized coarse keys
    hyb = np.flatnonzero((h[1:] != h[:-1]) | (y[1:] != y[:-1])) + 1
    y_start = np.concatenate([[0], hyb]).astype(np.int64)
    y_end = np.concatenate([hyb, [m]]).astype(np.int64)
    del hyb, kb, h
    y_size = y_end - y_start
    parent_run = np.searchsorted(k_start, y_start, side="right") - 1
    pick_y = over[parent_run] & coarse[parent_run] & (y_size >= 2) & (y_size <= max_block) & (y[y_start] >= 0)
    starts = np.concatenate([k_start[small], y_start[pick_y]])
    ends = np.concatenate([k_end[small], y_end[pick_y]])
    kinds_code = np.concatenate([k_kind[small], k_kind[parent_run[pick_y]]])
    oversized = int(over.sum())
    key_rows = int(len(k_start))
    del k_start, k_end, k_size, y_start, y_end, y_size, parent_run, k, y
    lens = ends - starts
    off = np.zeros(len(lens) + 1, dtype=np.int64)
    np.cumsum(lens, out=off[1:])
    # members: r[starts[b]:ends[b]] for every block b, concatenated
    idx = np.arange(off[-1], dtype=np.int64) - np.repeat(off[:-1] - starts, lens)
    mem = r[idx].astype(np.int32)
    del idx, r
    KB = np.array([1, 1, 1, 2, 8, 4], dtype=np.uint8)   # t, p, tt -> names; n; id; dob
    kinds = KB[kinds_code]
    # per record: its blocks, sorted (CSR)
    bid = np.repeat(np.arange(len(lens), dtype=np.int32), lens)
    o = np.argsort(mem, kind="stable")
    rec_sorted, bid_sorted = mem[o], bid[o]
    roff = np.zeros(P.n + 1, dtype=np.int64)
    np.cumsum(np.bincount(rec_sorted, minlength=P.n), out=roff[1:])
    del o, bid, rec_sorted
    info = {"key_rows": key_rows, "blocks": int(len(lens)), "oversized_keys": oversized,
            "pairs_in_blocks_with_repeats": int((lens * (lens - 1) // 2).sum())}
    return off, mem, kinds, roff, bid_sorted, info


def _freeze():
    """Before forking workers: collect garbage and freeze what is left, so the workers' garbage
    collector never writes to the parent's objects and the shared memory stays shared."""
    import gc
    gc.collect()
    if hasattr(gc, "freeze"):
        gc.freeze()


# ------------------------------------------------------------------ name frequency, in parallel

def _freq_keys_chunk(rng):
    """Hashed name keys of records lo..hi: every key occurrence (for the product), whether it is
    the first time the record has that key (for the counts), and the whole-name key."""
    from .freq import name_keys
    lo, hi = rng
    th, tr, tf, fh, has = [], [], [], [], []
    for i in range(lo, hi):
        ks = name_keys(_P.name[i])
        seen = set()
        for t in ks:
            th.append(_h(("k", t)))
            tr.append(i)
            tf.append(t not in seen)
            seen.add(t)
        fh.append(_h(("f", " ".join(sorted(ks)))))
        has.append(bool(ks))
    return (np.array(th, dtype=np.int64), np.array(tr, dtype=np.int32), np.array(tf, dtype=bool),
            np.array(fh, dtype=np.int64), np.array(has, dtype=bool))


def name_log_freq(P: Packed, workers: int, alpha: float = 0.5) -> "np.ndarray":
    """log f(name) per record, as freq.NameFrequency computes it (each record counted once,
    add-half smoothing, the larger of the whole-name and the word-by-word frequency), with the
    keys hashed and counted with arrays, so no worker holds a copy of the counts."""
    global _P
    _P = P
    step = 50_000
    ranges = [(i, min(P.n, i + step)) for i in range(0, P.n, step)]
    _freeze()
    parts = list(_map(_freq_keys_chunk, ranges, workers))
    th = np.concatenate([p[0] for p in parts])
    tr = np.concatenate([p[1] for p in parts])
    tf = np.concatenate([p[2] for p in parts])
    fh = np.concatenate([p[3] for p in parts])
    has = np.concatenate([p[4] for p in parts])
    del parts
    R = max(1, P.n)
    uniq, cnt = np.unique(th[tf], return_counts=True)
    Vt = max(1, len(uniq))
    pos = np.searchsorted(uniq, th)
    found = (pos < len(uniq)) & (uniq[np.minimum(pos, len(uniq) - 1)] == th)
    c = np.where(found, cnt[np.minimum(pos, len(uniq) - 1)], 0).astype(np.float64)
    lp = np.bincount(tr, weights=np.log((c + alpha) / (R + alpha * Vt)), minlength=P.n)
    fu, fi, fc = np.unique(fh, return_inverse=True, return_counts=True)
    Vf = max(1, len(fu))
    lf = np.log((fc[fi] + alpha) / (R + alpha * Vf))
    out = np.minimum(0.0, np.maximum(lf, lp))
    out[~has] = 0.0
    return out.astype(np.float32)


# ------------------------------------------------------------------ comparing

_FULL_DOB = {LEVELS["dob"].index(x) for x in ("exact", "swap", "near", "conflict")}


def _code(levels) -> int:
    return sum(l * m for l, m in zip(levels, MULT))


def decode(code: int) -> dict:
    return {f: (code // m) % s for f, m, s in zip(FIELDS, MULT, SIZES)}


_LR = None        # log name frequency per record (float32)


_BLOCKS = None     # (off, mem, kinds, roff, bids), shared with forked workers, never sent to them


def _cmp_blocks(rng):
    from .compare import address_level, country_level, dob_level, ids_level, role_level
    lo, hi, out_path = rng
    off, mem, kinds, roff, bids = _BLOCKS
    P, LR = _P, _LR
    rows = []
    cache = {}
    for b in range(lo, hi):
        members = mem[off[b]:off[b + 1]].tolist()
        members.sort()
        recs = []
        for i in members:
            r = cache.get(i)
            if r is None:
                r = P.rec(i)
                ra = ocr_repair(r.name_latin)
                r = (r, ra, _keyset(ra), frozenset(bids[roff[i]:roff[i + 1]].tolist()))
                cache[i] = r
            recs.append(r)
        for x in range(len(members)):
            ra_, rna, ka, ba = recs[x]
            a = members[x]
            for yv in range(x + 1, len(members)):
                rb_, rnb, kb, bb = recs[yv]
                shared = ba & bb
                if min(shared) != b:
                    continue
                kd = 0
                for s in shared:
                    kd |= int(kinds[s])
                nl = level_from_repaired(rna, rnb, ka, kb)
                lv = (nl, dob_level(ra_, rb_), country_level(ra_, rb_), ids_level(ra_, rb_),
                      address_level(ra_, rb_), role_level(ra_, rb_), 3, 0 if ra_.source == rb_.source else 1)
                bm = members[yv]
                rows.append((a, bm, _code(lv), kd, max(LR[a], LR[bm])))
        if len(cache) > 50_000:
            cache.clear()
    arr = np.array(rows, dtype=PAIR_DT) if rows else np.zeros(0, dtype=PAIR_DT)
    np.save(out_path, arr)
    return out_path, len(arr)


# ------------------------------------------------------------------ the run

def run_large(rows, config: LargeConfig | None = None) -> LargeResult:
    """rows: an iterable of dicts as for records_from_rows (id, source, name, dob, country,
    address, role, id_<type>). Returns the group of every record."""
    cfg = config or LargeConfig()
    made: list[str] = []
    try:
        return _run_large(rows, cfg, made)
    finally:
        # the pair files hold record numbers and scores, never names; remove them even when
        # the run fails, unless the caller asked to keep them or chose the folder
        if not cfg.keep_pairs:
            for w in made:
                shutil.rmtree(w, ignore_errors=True)
        _release()


def _release():
    global _P, _LR, _BLOCKS
    _P = _LR = _BLOCKS = None


def _run_large(rows, cfg: LargeConfig, made: list) -> LargeResult:
    global _P, _LR, _BLOCKS
    workers = cfg.workers if cfg.workers > 0 else _default_workers()
    T = {}
    t0 = time.time()

    def lap(name):
        T[name] = round(time.time() - t0 - sum(T.values()), 1)
        if cfg.progress:
            print(f"  {name}: {T[name]} s", flush=True)

    P = Packed(rows, workers=workers)
    _P = P
    n = P.n
    lap("prepare")
    if n < 2:
        return LargeResult(n, P.ids, np.arange(n, dtype=np.int32), 0.5, 0, {}, T)
    LR = name_log_freq(P, workers)
    _LR = LR
    lap("name frequency")
    off, mem, kinds, roff, bids, binfo = build_blocks(P, cfg.max_block, workers)
    lap("blocking")
    work = cfg.workdir or tempfile.mkdtemp(prefix="ddlink_large_")
    if not cfg.workdir:
        made.append(work)
    os.makedirs(work, exist_ok=True)
    nb = len(off) - 1
    # chunks of blocks with about the same number of pairs
    lens = np.diff(off)
    w = lens * (lens - 1) // 2
    cw = np.cumsum(w)
    target = max(1, int(cw[-1] // (workers * 40))) if nb else 1
    cuts = [0] + sorted(set(np.searchsorted(cw, np.arange(target, cw[-1], target)).tolist())) + [nb]
    _BLOCKS = (off, mem, kinds, roff, bids)
    jobs = [(cuts[i], cuts[i + 1], os.path.join(work, f"pairs_{i:05d}.npy"))
            for i in range(len(cuts) - 1) if cuts[i + 1] > cuts[i]]
    _freeze()
    shards = []
    done = 0
    for path, cnt in _map(_cmp_blocks, jobs, workers):
        shards.append((path, cnt))
        done += cnt
    total = sum(c for _, c in shards)
    lap("comparing")
    # outside pairs: random pairs that share no block
    rng = np.random.default_rng(cfg.seed)
    out_pairs = []
    tries = 0
    bset = lambda i: set(bids[roff[i]:roff[i + 1]].tolist())
    while len(out_pairs) < cfg.outside_sample and tries < 20 * cfg.outside_sample:
        a, b = (int(v) for v in rng.integers(0, n, 2))
        tries += 1
        if a == b:
            continue
        a, b = min(a, b), max(a, b)
        if not (bset(a) & bset(b)):
            out_pairs.append((a, b))
    from .compare import address_level, country_level, dob_level, ids_level, role_level
    from .fastname import name_level_fast
    ocodes, olr = [], []
    for a, b in out_pairs:
        ra_, rb_ = P.rec(a), P.rec(b)
        lv = (name_level_fast(ra_.name_latin, rb_.name_latin), dob_level(ra_, rb_), country_level(ra_, rb_),
              ids_level(ra_, rb_), address_level(ra_, rb_), role_level(ra_, rb_), 3, 0 if ra_.source == rb_.source else 1)
        ocodes.append(_code(lv))
        olr.append(max(LR[a], LR[b]))
    out_total = n * (n - 1) // 2 - total
    lap("outside sample")
    # training on a uniform sample
    k = min(cfg.train_sample, total)
    frac = k / total if total else 1.0
    take = []
    for path, cnt in shards:
        if not cnt:
            continue
        arr = np.load(path, mmap_mode="r")
        m_ = rng.random(cnt) < frac
        take.append(np.array(arr[m_]))
    samp = np.concatenate(take) if take else np.zeros(0, dtype=PAIR_DT)
    shared_vec = {}
    vec_of = lambda c: shared_vec.setdefault(int(c), decode(int(c)))
    KF = {1: "t", 2: "n", 4: "dob", 8: "id"}
    kind_sets = {}

    def kinds_of(kd):
        s = kind_sets.get(kd)
        if s is None:
            s = kind_sets[kd] = frozenset(v for bit, v in KF.items() if kd & bit)
        return s
    vecs = [vec_of(c) for c in samp["code"].tolist()]
    model = FSModel(FIELDS, cfg.alpha, cfg.tf_weight, cfg.m_prior)
    ovecs = [vec_of(c) for c in ocodes]
    w_out = (out_total / len(ovecs)) * (len(samp) / total) if ovecs and total else 0.0
    model.train(vecs, samp["logr"].astype(float).tolist(), [kinds_of(x) for x in samp["kind"].tolist()],
                ovecs, olr, w_out)
    del vecs, samp
    lap("training")
    # tables
    base = np.zeros(N_CODES, dtype=np.float64)
    for c in range(N_CODES):
        v = decode(c)
        base[c] = model.pattern_base(tuple(v[f] for f in FIELDS))
    from .fs import NAME_TF_LEVELS, TF_CLIP
    log_rbar = np.full(len(LEVELS["name"]), np.nan)
    for lvl in NAME_TF_LEVELS:
        log_rbar[lvl] = math.log(model.rbar[lvl])
    # value rarity for country and role
    ctab = None
    if cfg.value_tf:
        cnt = np.bincount(P.country[P.country >= 0], minlength=max(1, len(P.countries))).astype(np.float64)
        tot = cnt.sum()
        if tot:
            s2 = ((cnt / tot) ** 2).sum()
            ctab = (cnt, tot, math.log(s2))
        role_codes = {}
        rcode = np.full(n, -1, dtype=np.int32)
        for i in range(n):
            ro = P.role[i]
            if ro:
                t = " ".join(sorted(norm_text_tokens(ro)))
                rcode[i] = role_codes.setdefault(t, len(role_codes))
        rcnt = np.bincount(rcode[rcode >= 0], minlength=max(1, len(role_codes))).astype(np.float64)
        rtot = rcnt.sum()
        rtab = (rcnt, rtot, math.log(((rcnt / rtot) ** 2).sum())) if rtot else None
    C_AGREE = LEVELS["country"].index("agree")
    R_AGREE = LEVELS["role"].index("agree")

    def logodds(arr):
        code = arr["code"].astype(np.int64)
        L = base[code]
        nl = code % SIZES[0]
        lr = arr["logr"].astype(np.float64)
        tf = cfg.tf_weight * (lr - log_rbar[nl])
        tf = np.where(np.isnan(tf), 0.0, np.clip(tf, -TF_CLIP, TF_CLIP)) if cfg.tf_weight else 0.0
        L = L - tf
        if ctab is not None:
            ag = ((code // MULT[2]) % SIZES[2]) == C_AGREE
            if ag.any():
                ca, cb = P.country[arr["a"][ag]], P.country[arr["b"][ag]]
                fv = np.maximum(ctab[0][ca], ctab[0][cb]) / ctab[1]
                L[ag] += ctab[2] - np.log(fv)
        if cfg.value_tf and rtab is not None:
            ag = ((code // MULT[5]) % SIZES[5]) == R_AGREE
            if ag.any():
                ra_, rb_ = rcode[arr["a"][ag]], rcode[arr["b"][ag]]
                fv = np.maximum(rtab[0][np.maximum(ra_, 0)], rtab[0][np.maximum(rb_, 0)]) / rtab[1]
                L[ag] += rtab[2] - np.log(fv)
        return L

    # one record per source: learned from same-source pairs with an identifier or a full date
    S = len(P.sources)
    checks, by_id, by_date = np.zeros(S), np.zeros(S), np.zeros(S)
    full_dob = (P.year >= 0) & (P.month >= 0) & (P.day >= 0)
    IDM, IDA, IDC = LEVELS["ids"].index("missing"), LEVELS["ids"].index("agree"), LEVELS["ids"].index("conflict")
    DEX = LEVELS["dob"].index("exact")
    for path, cnt in shards:
        if not cnt:
            continue
        arr = np.load(path, mmap_mode="r")
        code = arr["code"].astype(np.int64)
        same = P.src[arr["a"]] == P.src[arr["b"]]
        nl = code % SIZES[0]
        ids_l = (code // MULT[3]) % SIZES[3]
        dob_l = (code // MULT[1]) % SIZES[1]
        bf = full_dob[arr["a"]] & full_dob[arr["b"]]
        chk = same & (nl <= 2) & ((ids_l != IDM) | (bf & np.isin(dob_l, list(_FULL_DOB))))
        ida = chk & (ids_l == IDA)
        dated = chk & ~ida & bf & (ids_l != IDC)
        s_ = P.src[arr["a"]]
        checks += np.bincount(s_[chk], minlength=S)
        by_id += np.bincount(s_[ida], minlength=S)
        by_date += np.bincount(s_[dated & (dob_l == DEX)], minlength=S)
    once = {}
    for si, s in enumerate(P.sources):
        nd, dup, lam = int(by_date[si]), int(by_id[si]), None
        declared = s in cfg.declared_once or s in cfg.declared_not_once or cfg.one_per_source == "all"
        if nd and not dup and not declared:
            idx = np.flatnonzero((P.src == si) & full_dob)
            key = P.year[idx].astype(np.int64) * 512 + P.month[idx].astype(np.int64) * 32 + P.day[idx]
            c = np.unique(key, return_counts=True)[1].astype(np.int64)
            same_day = int((c * (c - 1) // 2).sum())
            lam = same_day * close_share(len(idx), lambda i: P.rec(int(idx[i])), 200_000, str(s)) if same_day else 0.0
            if poisson_tail(nd, lam) < ONCE_ALPHA:
                dup += nd
        info = {"checks": int(checks[si]), "duplicates_seen": int(by_id[si]) + nd}
        if lam is not None:
            info["same_day_by_chance"] = round(lam, 1)
        if s in cfg.declared_once or cfg.one_per_source == "all":
            once[s] = {"once": True, "how": "declared", **info}
        elif s in cfg.declared_not_once:
            once[s] = {"once": False, "how": "declared", **info}
        elif dup:
            once[s] = {"once": False, "how": "learned", **info}
        elif checks[si] >= cfg.min_source_checks:
            once[s] = {"once": True, "how": "learned", **info}
        else:
            once[s] = {"once": None, "how": "too little evidence", **info}
    once_on = np.array([bool(once[s]["once"]) for s in P.sources]) if cfg.one_per_source != "off" else np.zeros(S, bool)
    # competing candidates (engine.one_to_one_odds), with arrays
    side = np.zeros(n * S, dtype=np.float64) if once_on.any() else None
    if side is not None:
        for path, cnt in shards:
            if not cnt:
                continue
            arr = np.load(path, mmap_mode="r")
            L = logodds(arr)
            p = 1 / (1 + np.exp(-L))
            o = np.where(p < 1 - 1e-12, p / np.maximum(1 - p, 1e-300), 1e12)
            sa, sb = P.src[arr["a"]], P.src[arr["b"]]
            cross = sa != sb
            ia = cross & once_on[sb]
            ib = cross & once_on[sa]
            np.add.at(side, arr["a"][ia].astype(np.int64) * S + sb[ia], o[ia])
            np.add.at(side, arr["b"][ib].astype(np.int64) * S + sa[ib], o[ib])

    def final_p(arr):
        L = logodds(arr)
        p = 1 / (1 + np.exp(-L))
        if side is None:
            return p
        o = np.where(p < 1 - 1e-12, p / np.maximum(1 - p, 1e-300), 1e12)
        sa, sb = P.src[arr["a"]], P.src[arr["b"]]
        cross = sa != sb
        ra = np.where(cross & once_on[sb], side[arr["a"].astype(np.int64) * S + sb], 0.0)
        rb = np.where(cross & once_on[sa], side[arr["b"].astype(np.int64) * S + sa], 0.0)
        d = 1.0 + np.where(ra > 0, ra - o, 0.0) + np.where(rb > 0, rb - o, 0.0) + o
        p2 = np.minimum(p, o / d)
        return np.where((ra > 0) | (rb > 0), p2, p)

    # threshold: expected F1, on a grid of 0.01 as in the standard engine
    edges = np.round(np.arange(0.20, 0.801, 0.01), 2)
    cnt_ge = np.zeros(len(edges))
    sum_ge = np.zeros(len(edges))
    total_p = 0.0
    for path, cnt in shards:
        if not cnt:
            continue
        p = final_p(np.load(path, mmap_mode="r"))
        total_p += float(p.sum())
        ps = np.sort(p)
        cs = np.concatenate([[0.0], np.cumsum(ps[::-1])])
        for ei, t in enumerate(edges):
            j = len(ps) - np.searchsorted(ps, t, side="left")
            cnt_ge[ei] += j
            sum_ge[ei] += cs[j]
    f = 2 * sum_ge / np.maximum(cnt_ge + total_p, 1e-300)
    best = -1.0
    tau = 0.5
    for ei in range(len(edges) - 1, -1, -1):          # same search order as expected_f1_threshold
        if f[ei] > best:
            best, tau = float(f[ei]), float(edges[ei])
    lap("scoring")
    # unscored pairs' weight
    w_un = 0.0
    if ovecs:
        oc = np.array(ocodes, dtype=np.int64)
        oarr = np.zeros(len(oc), dtype=PAIR_DT)
        oarr["a"] = [a for a, _ in out_pairs]
        oarr["b"] = [b for _, b in out_pairs]
        oarr["code"], oarr["logr"] = oc, olr
        p_un = float((1 / (1 + np.exp(-logodds(oarr)))).mean())
        p_un = min(max(p_un, 1e-12), 0.5)
        w_un = logit(p_un) - logit(tau)
    # connected pieces of the pairs above the threshold
    parent = np.arange(n, dtype=np.int64)

    def find_all(x):
        while True:
            px = parent[x]
            ppx = parent[px]
            if np.array_equal(px, ppx):
                return px
            parent[x] = ppx
            x = x
    pos_a, pos_b = [], []
    for path, cnt in shards:
        if not cnt:
            continue
        arr = np.load(path, mmap_mode="r")
        p = final_p(arr)
        lw = np.log(np.clip(p, 1e-300, 1)) - np.log1p(-np.clip(p, 0, 1 - 1e-16)) - logit(tau)
        sel = lw > 1e-9
        pos_a.append(np.array(arr["a"][sel]))
        pos_b.append(np.array(arr["b"][sel]))
    pa = np.concatenate(pos_a) if pos_a else np.zeros(0, np.int32)
    pb = np.concatenate(pos_b) if pos_b else np.zeros(0, np.int32)
    comp = _components(n, pa, pb)
    csize = np.bincount(comp, minlength=n)
    lap("pieces")
    # all pairs inside pieces of two or more records
    inside = []
    for path, cnt in shards:
        if not cnt:
            continue
        arr = np.load(path, mmap_mode="r")
        ca = comp[arr["a"]]
        sel = (ca == comp[arr["b"]]) & (csize[ca] > 1)
        if sel.any():
            sub = np.array(arr[sel])
            out = np.zeros(len(sub), dtype=[("c", "<i8"), ("a", "<i4"), ("b", "<i4"), ("p", "<f8")])
            out["c"], out["a"], out["b"] = comp[sub["a"]], sub["a"], sub["b"]
            out["p"] = final_p(sub)
            inside.append(out)
    ins = np.concatenate(inside) if inside else np.zeros(0, dtype=[("c", "<i8"), ("a", "<i4"), ("b", "<i4"), ("p", "<f8")])
    ins = ins[np.argsort(ins["c"], kind="stable")]
    group = np.arange(n, dtype=np.int64)
    if cfg.one_per_source == "off":
        excl_src = None
    else:
        excl_src = [s if once[s]["once"] else None for s in P.sources]
    cuts_ = np.flatnonzero(np.diff(ins["c"])) + 1
    biggest = 0
    for chunk in np.split(ins, cuts_) if len(ins) else []:
        nodes = np.unique(np.concatenate([chunk["a"], chunk["b"]]))
        biggest = max(biggest, len(nodes))
        loc = {int(v): j for j, v in enumerate(nodes.tolist())}
        scored = {(loc[int(a)], loc[int(b)]): float(p) for a, b, p in zip(chunk["a"], chunk["b"], chunk["p"])}
        excl = [excl_src[int(P.src[v])] for v in nodes] if excl_src else None
        gs = correlation_cluster(len(nodes), scored, tau, set(), exclusive=excl, w_unscored=min(w_un, 0.0))
        for g in gs:
            gid = int(nodes[g[0]])
            for j in g:
                group[nodes[j]] = gid
    lap("grouping")
    if not cfg.keep_pairs and not cfg.workdir:
        shutil.rmtree(work, ignore_errors=True)
    # renumber groups 0..G-1
    _, gnum = np.unique(group, return_inverse=True)
    stats = dict(binfo, pairs_scored=int(total), positive_pairs=int(len(pa)), largest_piece=int(biggest),
                 train_sample=int(k), outside_sample=len(out_pairs), workers=workers,
                 unscored_p=(sigmoid(w_un + logit(tau)) if w_un else None))
    _P = None
    _LR = None
    _BLOCKS = None
    return LargeResult(n, P.ids, gnum.astype(np.int32), tau, int(total), once, T, stats, model)


def _components(n, a, b):
    """Connected components (union-find with path halving, vectorised)."""
    parent = np.arange(n, dtype=np.int64)
    a = a.astype(np.int64)
    b = b.astype(np.int64)
    while len(a):
        ra, rb = parent[a], parent[b]
        while True:                      # find roots
            na, nb = parent[ra], parent[rb]
            if np.array_equal(na, ra) and np.array_equal(nb, rb):
                break
            ra, rb = na, nb
        diff = ra != rb
        if not diff.any():
            break
        hi, lo = np.maximum(ra[diff], rb[diff]), np.minimum(ra[diff], rb[diff])
        parent[hi] = lo                  # some writes collide; the loop repeats until all agree
        a, b = a[diff], b[diff]
    # flatten
    while True:
        pp = parent[parent]
        if np.array_equal(pp, parent):
            return parent
        parent = pp
