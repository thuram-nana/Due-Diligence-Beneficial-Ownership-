# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Command line for version 2.

  ddlink run records.csv [--sources sources.json] [--labels labels.csv] [--out result.json]
  ddlink queue records.csv [--labels labels.csv] [--k 20] [--out queue.csv]
  ddlink explain records.csv ID_A ID_B
  ddlink gaps records.csv --case ID --sources sources.json [--log searchlog.json] [--year 2021]
  ddlink large records.csv --out groups.csv [--once SOURCE] [--not-once SOURCE] [--all-once]
  ddlink demo

records.csv columns: id, source, name, dob, country, address, role, links ('; '-separated),
and any id_<type> columns (for example id_nid). labels.csv columns: a, b, label (1 same
person, 0 not), and optionally purpose (review, calibration or check).
Nothing is fetched: the tool reads only the files you pass.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys

from .engine import Config, run
from .learn import review_queue
from .missed import gaps
from .records import Source, load_records, load_sources
from .safety import safe_cell

_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _labels(path):
    if not path:
        return None
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return [(r["a"], r["b"], int(r["label"]), r.get("purpose") or "review") for r in csv.DictReader(fh)]


def _summary(res):
    groups = [g for g in res.groups if len(g) > 1]
    ver = {}
    for v in res.group_verdict.values():
        ver[v["verdict"]] = ver.get(v["verdict"], 0) + 1
    dec = {}
    for d in res.decision:
        dec[d] = dec.get(d, 0) + 1
    lines = [f"records: {len(res.records)}   scored pairs: {len(res.pairs)}   passes: {res.iterations}",
             f"people found: {len(res.groups)} ({len(groups)} with more than one record)",
             f"challenger verdicts: {ver}",
             f"pair decisions: {dec}",
             f"expected links missed: {res.missed['expected_missed_total']}",
             f"threshold used: {res.tau:.2f}",
             "sources listing each person once: " + (", ".join(
                 f"{k} ({v['how']})" for k, v in sorted(res.source_once.items()) if v["once"]) or "none known")]
    pop = res.population
    if pop.get("estimate") is not None:
        lines.append(f"people in the wider population (Chao): {pop['estimate']} "
                     f"(95% {pop['interval95'][0]} to {pop['interval95'][1]})")
    dep = [k for k, v in res.dependence.items() if v["p"] >= 0.5]
    if dep:
        lines.append("sources that probably copy each other: " + ", ".join(f"{a} and {b}" for a, b in dep))
    return "\n".join(_CTRL.sub("?", x) for x in lines)      # no terminal control codes from record text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ddlink", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("records")
    r.add_argument("--sources")
    r.add_argument("--labels")
    r.add_argument("--out")
    r.add_argument("--tau", type=float, default=None,
                   help="fixed linking threshold; by default the engine picks one from its own probabilities")
    r.add_argument("--strict-ids", action="store_true",
                   help="treat two different ID numbers of one type as proof of two people (the version 3 default)")
    r.add_argument("--id-typos", action="store_true", help="accepted for compatibility; this is now the default")
    r.add_argument("--once", action="append", default=[], metavar="SOURCE",
                   help="declare that SOURCE lists each person at most once (repeatable)")
    r.add_argument("--not-once", action="append", default=[], metavar="SOURCE",
                   help="declare that SOURCE may list one person more than once (repeatable)")
    r.add_argument("--n-pop", type=int)
    q = sub.add_parser("queue")
    q.add_argument("records")
    q.add_argument("--labels")
    q.add_argument("--k", type=int, default=20)
    q.add_argument("--out")
    e = sub.add_parser("explain")
    e.add_argument("records")
    e.add_argument("a")
    e.add_argument("b")
    e.add_argument("--labels")
    g = sub.add_parser("gaps")
    g.add_argument("records")
    g.add_argument("--case", required=True)
    g.add_argument("--sources", required=True)
    g.add_argument("--log")
    g.add_argument("--year", type=int)
    lg = sub.add_parser("large", help="millions of records: groups only (see ddlink/large.py)")
    lg.add_argument("records")
    lg.add_argument("--out", required=True, help="CSV of id, group")
    lg.add_argument("--once", action="append", default=[], metavar="SOURCE")
    lg.add_argument("--not-once", action="append", default=[], metavar="SOURCE")
    lg.add_argument("--all-once", action="store_true", help="every source lists each entity once")
    lg.add_argument("--workers", type=int, default=0)
    lg.add_argument("--max-block", type=int, default=50)
    sub.add_parser("demo")
    a = ap.parse_args(argv)

    if a.cmd == "large":
        return _large(a)

    if a.cmd == "demo":
        from bench.synth import generate
        from .records import records_from_rows
        rows, truth, sources, meta = generate("tiny", 4)
        res = run(records_from_rows(rows), [Source(**s) for s in sources], None, Config(interval_samples=50))
        print("invented demo data:", meta)
        print(_summary(res))
        return 0
    try:
        recs = load_records(a.records)
        if len(recs) < 2:
            raise ValueError("the file holds fewer than two records, so there is nothing to compare")
    except (OSError, ValueError) as e:            # json.JSONDecodeError is a ValueError
        print(f"ddlink: {_CTRL.sub('', str(e))}", file=sys.stderr)
        return 2
    tau = getattr(a, "tau", None)
    cfg = Config(tau=0.5 if tau is None else tau, auto_tau=tau is None, n_pop=getattr(a, "n_pop", None),
                 hard_id_conflict=getattr(a, "strict_ids", False))
    labels = _labels(getattr(a, "labels", None))
    srcs = load_sources(a.sources) if getattr(a, "sources", None) else []
    decl = {s: True for s in getattr(a, "once", [])} | {s: False for s in getattr(a, "not_once", [])}
    if decl:
        known = {s.id for s in srcs}
        srcs = srcs + [Source(s) for s in decl if s not in known]
        for s in srcs:
            if s.id in decl:
                s.one_per_person = decl[s.id]
    res = run(recs, srcs, labels, cfg)
    if a.cmd == "run":
        print(_summary(res))
        if a.out:
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(res.to_dict(), fh, indent=1, ensure_ascii=False)
            print("written:", a.out)
    elif a.cmd == "queue":
        items = review_queue(res, a.k, {(x[0], x[1]) for x in (labels or [])})
        cols = ["a", "b", "a_name", "b_name", "p", "purpose"]
        w = csv.DictWriter(open(a.out, "w", newline="", encoding="utf-8") if a.out else sys.stdout,
                           fieldnames=cols + ["label"], extrasaction="ignore")
        w.writeheader()
        for it in items:
            w.writerow({k: safe_cell(v) for k, v in {**it, "label": ""}.items()})
    elif a.cmd == "explain":
        pos = {r.id: i for i, r in enumerate(recs)}
        i, j = pos[a.a], pos[a.b]
        key = (min(i, j), max(i, j))
        if key not in res.pair_index:
            print("these two records were never compared: they share no blocking key")
            return 1
        print(json.dumps(res.explain(i, j), indent=1, ensure_ascii=False))
    elif a.cmd == "gaps":
        pos = {r.id: i for i, r in enumerate(recs)}
        log = json.load(open(a.log, encoding="utf-8")) if a.log else None
        print(json.dumps(gaps(pos[a.case], res, srcs, log, a.year), indent=1, ensure_ascii=False))
    return 0


def _large(a) -> int:
    from .large import LargeConfig, run_large
    from .records import iter_rows
    try:
        res = run_large(iter_rows(a.records), LargeConfig(
            one_per_source="all" if a.all_once else "learned", declared_once=tuple(a.once),
            declared_not_once=tuple(a.not_once), workers=a.workers, max_block=a.max_block))
    except (OSError, ValueError, ImportError) as e:
        print(f"ddlink: {_CTRL.sub('', str(e))}", file=sys.stderr)
        return 2
    if res.n < 2:
        print("ddlink: the file holds fewer than two records, so there is nothing to compare", file=sys.stderr)
        return 2
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "group"])
        for rid, g in zip(res.ids, res.group.tolist()):
            w.writerow([safe_cell(rid), g])
    sizes = __import__("collections").Counter(res.group.tolist())
    multi = sum(1 for v in sizes.values() if v > 1)
    print(f"{res.n:,} records, {res.pairs_scored:,} pairs compared, {len(sizes):,} groups "
          f"({multi:,} with more than one record); threshold {res.tau:.2f}")
    once = [f"{s} ({v['how']})" for s, v in res.source_once.items() if v["once"]]
    print("sources listing each entity once: " + (", ".join(once) if once else "none"))
    print("written:", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
