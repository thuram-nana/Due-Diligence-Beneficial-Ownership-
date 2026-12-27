# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Command line: namevariants {variants,match,screen,key}.

Examples (all names invented):
  namevariants variants "Dr Marie-Claire de Saint-Fictif" --max 30
  namevariants match "Mohamed Oualdrin" "MUHAMMAD WALDRIN" --explain
  namevariants screen "Zephirin Ekorralla" --file my_list.csv --column name --threshold 0.8
  namevariants key "Tchalvor Oualdrin"

screen reads only a file you supply (for example a sanctions list you
downloaded). The tool makes no network requests.
"""
from __future__ import annotations

import argparse
import csv
import re
import json
import sys

from .core import Options, generate_variants, match, phonetic_key, screen


def _opts(a) -> Options:
    return Options(max_variants=a.max, min_score=a.min_score, beam=a.beam,
                   punctuation=not a.no_punctuation, particles=not a.no_particles,
                   given_names=not a.no_given_names, spelling=not a.no_spelling,
                   spelling_edits=a.edits, order=not a.no_order,
                   max_perm_tokens=a.max_perm, initials=not a.no_initials, ocr=a.ocr)


_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _clean(s) -> str:
    """Text from a file shown in a terminal: control characters (which can move the
    cursor or recolour the screen) are replaced."""
    return _CTRL.sub("?", str(s))


def _read_names(path: str, column: str | None) -> list[str]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        if path.lower().endswith((".csv", ".tsv")):
            dialect = "excel-tab" if path.lower().endswith(".tsv") else "excel"
            rows = list(csv.reader(fh, dialect=dialect))
            if not rows:
                return []
            head = rows[0]
            if column is not None:
                if column in head:
                    i = head.index(column)
                    rows = rows[1:]
                elif column.isdigit():
                    i = int(column)
                else:
                    raise SystemExit(f"column {column!r} not found; header is {head}")
            else:
                i = 0
            return [r[i] for r in rows if len(r) > i]
        return [ln.strip() for ln in fh if ln.strip()]


def _print_match(r, explain: bool):
    print(f"{r.score:.4f}  {r.band:<9} {_clean(r.candidate)}")
    if explain:
        for k, v in r.components.items():
            print(f"    {k:<10} {v:.4f}")
        for p in r.pairs:
            print(f"    {_clean(p['query'])} <-> {_clean(p['candidate'])}  {p['score']:.4f}  {p['why']}")
        for n in r.notes:
            print(f"    note: {_clean(n)}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="namevariants", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("variants", help="list scored spellings of a name")
    v.add_argument("name")
    v.add_argument("--max", type=int, default=50)
    v.add_argument("--min-score", type=float, default=0.5)
    v.add_argument("--beam", type=int, default=400)
    v.add_argument("--edits", type=int, default=1, choices=[1, 2], help="spelling edits per variant")
    v.add_argument("--max-perm", type=int, default=4, help="permute word order up to this many words")
    v.add_argument("--ocr", action="store_true", help="add scan-misread variants")
    for f in ("punctuation", "particles", "given-names", "spelling", "order", "initials"):
        v.add_argument(f"--no-{f}", action="store_true")
    v.add_argument("--json", action="store_true")

    m = sub.add_parser("match", help="score two names and explain")
    m.add_argument("query")
    m.add_argument("candidate")
    m.add_argument("--explain", action="store_true")
    m.add_argument("--json", action="store_true")

    s = sub.add_parser("screen", help="rank names from a file you supply")
    s.add_argument("query")
    s.add_argument("--file", required=True, help=".csv, .tsv or one name per line")
    s.add_argument("--column", help="header name or 0-based index (csv/tsv)")
    s.add_argument("--threshold", type=float, default=0.7)
    s.add_argument("--limit", type=int, default=50)
    s.add_argument("--explain", action="store_true")
    s.add_argument("--json", action="store_true")

    k = sub.add_parser("key", help="sound-alike key for blocking")
    k.add_argument("name")

    a = ap.parse_args(argv)
    if a.cmd == "variants":
        res = generate_variants(a.name, _opts(a))
        if a.json:
            json.dump([x.as_dict() for x in res], sys.stdout, ensure_ascii=False, indent=1)
            print()
        else:
            for x in res:
                print(f"{x.score:.4f}  {_clean(x.text)}  [{'; '.join(x.rules)}]")
    elif a.cmd == "match":
        r = match(a.query, a.candidate)
        if a.json:
            json.dump(r.as_dict(), sys.stdout, ensure_ascii=False, indent=1)
            print()
        else:
            _print_match(r, a.explain)
    elif a.cmd == "screen":
        res = screen(a.query, _read_names(a.file, a.column), a.threshold, a.limit)
        if a.json:
            json.dump([r.as_dict() for r in res], sys.stdout, ensure_ascii=False, indent=1)
            print()
        else:
            if not res:
                print("no names at or above the threshold")
            for r in res:
                _print_match(r, a.explain)
    elif a.cmd == "key":
        print(phonetic_key(a.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
