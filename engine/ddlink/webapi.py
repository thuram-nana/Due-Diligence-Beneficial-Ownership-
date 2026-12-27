# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Glue for the web page: the page runs this same package in the browser
(Pyodide) and calls these functions with JSON in, JSON out."""
from __future__ import annotations

import csv
import io
import json

from .compare import LEVELS
from .engine import Config, run
from .learn import review_queue
from .missed import gaps
from .records import Source, check_ids, records_from_rows, rows_from_text
from .safety import MAX_RECORDS_WEB, MAX_TEXT_WEB

_STATE = {}


def _rows(csv_text: str) -> list[dict]:
    return rows_from_text(csv_text)


def analyse(csv_text: str, labels_json: str = "[]", tau: float = 0.0, n_pop: int = 0) -> str:
    """tau <= 0: the engine picks the threshold itself (version 3 default)."""
    if len(csv_text) > MAX_TEXT_WEB:
        return json.dumps({"error": f"The text is larger than this page accepts ({MAX_TEXT_WEB:,} characters). "
                                    "Use the command line for large files."})
    try:
        rows = _rows(csv_text)
    except csv.Error as e:
        return json.dumps({"error": f"The CSV could not be read: {e}"})
    if not rows:
        return json.dumps({"error": "No records found. The first line must name the columns (id, source, name, ...)."})
    if len(rows) > MAX_RECORDS_WEB:
        return json.dumps({"error": f"{len(rows):,} records is more than this page runs ({MAX_RECORDS_WEB:,}). "
                                    "Use the command line for large files."})
    if "name" not in rows[0]:
        return json.dumps({"error": "The CSV needs a column called name."})
    recs = records_from_rows(rows)
    try:
        check_ids(recs)
    except ValueError as e:
        return json.dumps({"error": "Each record needs its own id: " + str(e).split(": ", 1)[1] + "."})
    if len(recs) < 2:
        return json.dumps({"error": "There is only one record, so there is nothing to compare."})
    labels = [tuple(x) for x in json.loads(labels_json or "[]")]
    srcs = sorted({r.source for r in recs})
    res = run(recs, [Source(s) for s in srcs], labels or None,
              Config(tau=tau if tau > 0 else 0.5, auto_tau=tau <= 0, n_pop=n_pop or None,
                     interval_samples=60, outside_sample=3000))
    _STATE["res"] = res
    rid = [r.id for r in recs]
    order = {"reject": 0, "review": 1, "accept": 2}
    groups = []
    for g in res.groups:
        if len(g) < 2:
            continue
        v = res.group_verdict.get(tuple(g), {"verdict": "accept", "objections": []})
        best = 0.0
        for a in g:
            for b in g:
                k = res.pair_index.get((a, b))
                if a < b and k is not None:
                    best = max(best, res.p[k])
        groups.append({"records": [{"id": rid[i], "name": recs[i].name, "source": recs[i].source,
                                    "dob": recs[i].dob or "", "country": recs[i].country or ""} for i in g],
                       "verdict": v["verdict"], "objections": v["objections"], "best_p": round(best, 4)})
    groups.sort(key=lambda x: (order.get(x["verdict"], 3), -len(x["records"]), -x["best_p"]))
    dec = {}
    for d in res.decision:
        dec[d] = dec.get(d, 0) + 1
    ver = {}
    for g in groups:
        ver[g["verdict"]] = ver.get(g["verdict"], 0) + 1
    labelled = {(x[0], x[1]) for x in labels}
    queue = review_queue(res, 12, labelled)
    m = res.model
    out = {
        "records": len(recs), "pairs": len(res.pairs), "tau": round(res.tau, 3), "passes": res.iterations,
        "people": len(res.groups), "multi": len(groups), "verdicts": ver, "decisions": dec,
        "groups": groups[:80],
        "dependence": [{"sources": list(k), "p": round(v["p"], 4), "same_unusual": v.get("same_unusual", 0),
                        "different": v.get("different", 0)} for k, v in sorted(res.dependence.items())],
        "population": res.population, "missed": res.missed,
        "model": {"lambda": m.lam, "fields": {f: {"levels": LEVELS[f],
                                                  "weight": [round(m.field_bf(f, l), 3) for l in range(len(LEVELS[f]))]}
                                              for f in m.fields}},
        "labels": {k: v for k, v in res.label_report.items() if k != "patterns"},
        "queue": queue, "ids": rid,
    }
    return json.dumps(out)


def explain(a_id: str, b_id: str) -> str:
    res = _STATE.get("res")
    if res is None:
        return json.dumps({"error": "run the engine first"})
    pos = {r.id: i for i, r in enumerate(res.records)}
    if a_id not in pos or b_id not in pos:
        return json.dumps({"error": "unknown record"})
    i, j = pos[a_id], pos[b_id]
    if (min(i, j), max(i, j)) not in res.pair_index:
        return json.dumps({"error": "these two records were never compared: they share no blocking key"})
    return json.dumps(res.explain(i, j))


def gap_report(case_id: str, year: int = 0) -> str:
    res = _STATE.get("res")
    if res is None:
        return json.dumps({"error": "run the engine first"})
    pos = {r.id: i for i, r in enumerate(res.records)}
    if case_id not in pos:
        return json.dumps({"error": "unknown record"})
    srcs = [Source(s) for s in sorted({r.source for r in res.records})]
    return json.dumps(gaps(pos[case_id], res, srcs, None, year or None))
