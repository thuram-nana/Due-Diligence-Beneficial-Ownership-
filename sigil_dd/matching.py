# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Run the matching engine on an investigation's records and keep the whole explanation.

The engine is used as it is. This module prepares its input, calls `ddlink.run`, and
writes down, for every pair worth showing, each step from the starting odds to the final
probability. The steps add up exactly: a test checks the sum for every stored match.

People are compared with people and companies with companies, in two separate runs."""
from __future__ import annotations

import hashlib
import json
import os
import time
from functools import lru_cache

from .scripts import exact_only
from .util import AppError, canonical, sha256

MAX_RECORDS = 20_000            # of one kind in one run; page.py sets less, because a phone has less memory
SHOW_FROM = 0.05                # pairs the engine rejected are kept down to this probability
MAX_MATCHES = 20_000            # per kind
KINDS = ("person", "entity")
FIELDS = ("name", "dob", "country", "ids", "address", "role", "links", "source")


# --------------------------------------------------------------------- settings

DEFAULTS = {"kinds": ["person", "entity"], "threshold": None, "different_ids_exclude": False}


def check_settings(s: dict | None) -> dict:
    s = {**DEFAULTS, **{k: v for k, v in (s or {}).items() if k in DEFAULTS}}
    if not isinstance(s["kinds"], list) or not s["kinds"] or any(k not in KINDS for k in s["kinds"]):
        raise AppError("settings_bad")
    s["kinds"] = [k for k in KINDS if k in s["kinds"]]
    if s["threshold"] is not None:
        t = s["threshold"]
        if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0.05 <= t <= 0.99:
            raise AppError("settings_threshold")
        s["threshold"] = round(float(t), 3)
    s["different_ids_exclude"] = bool(s["different_ids_exclude"])
    return s


@lru_cache(maxsize=1)
def engine_identity() -> dict:
    """Which engine ran: its version and one fingerprint over every file of its code."""
    import ddlink
    import namevariants
    h = hashlib.sha256()
    files = 0
    for pkg in (ddlink, namevariants):
        root = os.path.dirname(os.path.abspath(pkg.__file__))
        for name in sorted(os.listdir(root)):
            if name.endswith((".py", ".json")):
                with open(os.path.join(root, name), "rb") as fh:
                    body = fh.read().replace(b"\r\n", b"\n")
                h.update(f"{pkg.__name__}/{name}\n{len(body)}\n".encode() + body)
                files += 1
    return {"name": "ddlink", "version": ddlink.__version__, "files": files, "code_sha256": h.hexdigest()}


# ------------------------------------------------------------------------ input

def engine_rows(records: list) -> list:
    """The engine's input for one kind of record. `records`: dicts with id, source, name, fields."""
    rows = []
    for r in records:
        f = r["fields"]
        c = f.get("country") or {}
        rows.append({"id": r["id"], "source": r["source"], "name": r["name"], "dob": f.get("dob"),
                     "country": (c.get("code") or c.get("text") or None), "address": f.get("address"), "role": f.get("role"),
                     "ids": {i["type"]: i["value"] for i in f.get("ids") or []}, "links": list(dict.fromkeys(f.get("links") or []))})
    return rows


def prepare(case, settings: dict, use: list) -> dict:
    """Everything a run needs, read from the case file: plain data that can go to another process.
    `use`: [{"id", "name", "file_sha256", "content_hash", "once": {"person", "entity"}}]"""
    if not use:
        raise AppError("no_sources")
    out = {"settings": settings, "kinds": {}, "sources": use}
    ids = {s["id"] for s in use}
    for kind in settings["kinds"]:
        recs = [{"id": r["id"], "source": r["source_id"], "name": r["name"], "fields": json.loads(r["fields"])} for r in
                case.all("SELECT * FROM records WHERE kind=? ORDER BY source_id, n", kind) if r["source_id"] in ids and r["name"]]
        if len(recs) > MAX_RECORDS:
            raise AppError("too_many_records" if MAX_RECORDS >= 20_000 else "too_many_records_page", max=MAX_RECORDS, n=len(recs))
        out["kinds"][kind] = engine_rows(recs)
    if all(len(v) < 2 for v in out["kinds"].values()):
        raise AppError("too_few_records")
    out["input_hash"] = sha256(canonical(out))
    return out


# -------------------------------------------------------------------------- run

def _r(x, n=6):
    x = round(float(x), n)
    return 0.0 if x == 0 else x


def run_kind(kind: str, rows: list, once: dict, settings: dict, workers: int = 0) -> dict:
    from ddlink import Config, Source, records_from_rows, run
    from ddlink.compare import LEVELS, level_name, name_explanation
    from ddlink.engine import one_to_one_odds, value_tf_terms
    from ddlink.fs import logit, sigmoid
    if len(rows) < 2:
        return {"summary": {"records": len(rows), "pairs": 0, "shown": 0}, "matches": []}
    recs = records_from_rows(rows)
    cfg = Config(auto_tau=settings["threshold"] is None, tau=settings["threshold"] or 0.5,
                 hard_id_conflict=settings["different_ids_exclude"], workers=workers)
    flag = {"yes": True, "no": False}
    srcs = [Source(s, one_per_person=flag.get(once.get(s))) for s in sorted({r.source for r in recs})]
    res = run(recs, srcs, None, cfg)
    if not res.pairs:
        return {"summary": {"records": len(rows), "pairs": 0, "shown": 0, "threshold": _r(res.tau, 4), "config": _config(cfg)}, "matches": []}
    rarity = value_tf_terms(recs, res.pairs, res.vecs)
    # the engine's own rule for sources that list each one only once, worked out again so it can be shown
    before = [x + y for x, y in zip(res.model.log_odds_many(res.vecs, res.log_r), rarity)]
    p0 = [sigmoid(x) for x in before]
    p1 = one_to_one_odds(recs, res.pairs, p0, res.source_once)

    def _lo(x):
        return logit(min(max(x, 1e-12), 1 - 1e-12))
    only = [_lo(y) - _lo(x) for x, y in zip(p0, p1)]
    group_of = {i: g for g, mem in enumerate(res.groups) if len(mem) > 1 for i in mem}
    keep = [k for k in range(len(res.pairs)) if res.decision[k] != "non-match" or res.p[k] >= SHOW_FROM]
    keep.sort(key=lambda k: (-_r(res.p[k]), recs[res.pairs[k][0]].id, recs[res.pairs[k][1]].id))
    cut = max(0, len(keep) - MAX_MATCHES)
    matches = []
    for k in keep[:MAX_MATCHES]:
        a, b = res.pairs[k]
        v = res.vecs[k]
        c = res.model.contributions(v, res.log_r[k])
        steps = [["start", None, _r(c["prior"])]]
        for f in FIELDS:
            steps.append([f, level_name(f, v[f]), _r(c[f])])
        steps.append(["name_rarity", None, _r(c["name_frequency"])])
        steps.append(["value_rarity", None, _r(rarity[k])])
        total = _r(res.logit[k])
        steps.append(["one_only", None, _r(only[k])])
        rest = total - sum(s[2] for s in steps)
        if abs(rest) > 1e-4:                    # never seen; shown rather than hidden if it ever happens
            steps.append(["other", None, _r(rest)])
        same = group_of.get(a) is not None and group_of.get(a) == group_of.get(b)
        objections = []
        if same:
            g = tuple(res.groups[group_of[a]])
            pair = {recs[a].id, recs[b].id}
            for o in (res.group_verdict.get(g) or {}).get("objections", []):
                who = set(o.get("records", []))
                if not who or who <= pair or (o["kind"] == "close_alternative" and o["records"][0] in pair):
                    objections.append({x: y for x, y in o.items() if x != "detail"})
        view = {"match": "strong", "abstain": "unclear", "non-match": "weak"}[res.decision[k]]
        matches.append({
            "kind": kind, "a": recs[a].id, "b": recs[b].id, "p": _r(res.p[k]), "view": view,
            "detail": {"range": [_r(res.p_lo[k], 4), _r(res.p_hi[k], 4)], "total": total, "steps": steps, "grouped": same,
                       "words": [[x, y, why, _r(s, 4)] for x, y, why, s in name_explanation(recs[a], recs[b])],
                       "name_score": _r(res.name_scores[k], 4), "objections": objections,
                       "read": [_read(recs[a]), _read(recs[b])]}})
    views = {}
    for m in matches:
        views[m["view"]] = views.get(m["view"], 0) + 1
    summary = {
        "records": len(rows), "pairs": len(res.pairs), "shown": len(matches), "left_out": cut, "views": views,
        "threshold": _r(res.tau, 4), "threshold_start": _r(logit(res.tau)), "config": _config(cfg),
        "once": {s: {"answer": once.get(s), "used": x["once"], "how": x["how"], "checks": x["checks"], "repeats": x["duplicates_seen"],
                     **({"same_day_by_chance": x["same_day_by_chance"]} if "same_day_by_chance" in x else {})}
                 for s, x in sorted(res.source_once.items())},
        "missed": {"likely": res.missed.get("expected_missed_total")},
        "levels": {f: LEVELS[f] for f in FIELDS},
        "weights": {f: [_r(res.model.field_bf(f, i), 4) for i in range(len(LEVELS[f]))] for f in FIELDS},
    }
    return {"summary": summary, "matches": matches}


def _config(cfg) -> dict:
    d = cfg.as_dict()
    d.pop("workers", None)                 # changes the time, never the result
    return d


def _read(r) -> dict:
    """How the engine read a record, for showing beside the original."""
    return {"name": r.name_latin, "dob": [x for x in r.dob_parts], "country": r.country, "ids": r.ids, "script": r.script}


def execute(job: dict, workers: int = 0) -> dict:
    """Run a prepared job. Pure: the same job gives the same result."""
    t0 = time.time()
    summary, matches = {"kinds": {}}, []
    for kind, rows in job["kinds"].items():
        once = {s["id"]: s["once"].get(kind) for s in job["sources"]}
        got = run_kind(kind, rows, once, job["settings"], workers)
        summary["kinds"][kind] = got["summary"]
        own = {r["id"] for r in rows if exact_only(r["name"])}
        for m in got["matches"]:                       # one name in Latin letters, the other in a script the engine does not spell out
            if (m["a"] in own) != (m["b"] in own):
                m["detail"]["objections"].append({"kind": "script", "field": "name"})
        matches += got["matches"]
    summary["seconds"] = round(time.time() - t0, 1)
    return {"summary": summary, "matches": matches, "engine": engine_identity()}
