# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Who holds what, as the sources declare it, joined only by the reviewers' decisions.

Two things are kept apart. Records become one point on the map only through a supported
match. Who owns whom comes only from relationships a source declares. A match that nobody
has settled is drawn as a dashed link and joins nothing.

Multiplying shares along a chain is arithmetic on what sources declare. It is shown with
every step, and it is not a finding that someone is a beneficial owner."""
from __future__ import annotations

import json
import re
from datetime import date

from . import casework, matching
from .mapping import iso_date
from .util import AppError, valid_date

POSITIONS = {"boardMember", "boardChair", "seniorManagingOfficial", "nominee", "nominator"}      # a role, not a holding
MAX_NODES, MAX_PATHS, MAX_DEPTH = 160, 2000, 12


def _share(i: dict) -> tuple | None:
    """(low, high) of one interest's share."""
    s = i.get("share") or {}
    if "exact" in s:
        return s["exact"], s["exact"]
    lo, hi = s.get("minimum", s.get("exclusiveMinimum")), s.get("maximum", s.get("exclusiveMaximum"))
    return None if lo is None and hi is None else (lo if lo is not None else 0.0, hi if hi is not None else 100.0)


def _state(i: dict, r: dict, day: str) -> str:
    """now | ended | later | undated, for one interest on one day."""
    if r["status"] == "closed" and (r.get("stated") or "") <= day:
        return "ended"
    if i.get("endDate") and i["endDate"][:10] < day:
        return "ended"
    if i.get("startDate") and i["startDate"][:10] > day:
        return "later"
    return "now" if i.get("startDate") else "undated"


class Graph:
    def __init__(self, case, day: str | None = None):
        if day and not valid_date(day):
            raise AppError("date_bad", 422)
        self.case, self.day = case, day or date.today().isoformat()
        self.sources = {s["id"]: s for s in casework.sources(case) if not s["set_aside"]}
        self.dec = casework.decisions(case)
        self.who = casework.Identity(self.dec)
        self.records = {}
        for r in case.all("SELECT id, source_id, kind, name, locator, fields FROM records ORDER BY source_id, n"):
            if r["source_id"] in self.sources:
                self.records[r["id"]] = {"id": r["id"], "source": r["source_id"], "kind": r["kind"], "name": r["name"],
                                         "where": json.loads(r["locator"])[:1], "fields": json.loads(r["fields"])}
        self.nodes: dict = {}
        for rid, r in self.records.items():
            self.nodes.setdefault(self.who.find(rid), []).append(r)
        self.nodes = {k: self._node(k, v) for k, v in self.nodes.items()}
        self.edges = self._edges()
        self.owners, self.holds = {}, {}
        for e in self.edges.values():
            self.owners.setdefault(e["subject"], []).append(e)
            self.holds.setdefault(e["party"], []).append(e)

    # ------------------------------------------------------------- points
    def _node(self, key, recs):
        def rank(r):
            kind = self.sources[r["source"]]["about"]["kind"]
            return (kind not in ("register", "ownership"), -sum(bool(v) for v in r["fields"].values()), casework._order(r["id"]))
        recs = sorted(recs, key=rank)
        best = recs[0]
        dates = [d for d in (r["fields"].get("dob") for r in recs) if d]
        full = next((iso_date(d) for d in dates if iso_date(d)), None)
        lists = [s for s in dict.fromkeys(r["source"] for r in recs) if self.sources[s]["about"]["kind"] == "list"]
        return {"id": key, "kind": best["kind"], "name": best["name"], "names": list(dict.fromkeys(r["name"] for r in recs if r["name"])),
                "date": full or (dates[0] if dates else None), "country": next((r["fields"]["country"] for r in recs if r["fields"].get("country")), None),
                "records": [{k: r[k] for k in ("id", "source", "name", "where")} | {"role": r["fields"].get("role")} for r in sorted(recs, key=lambda r: casework._order(r["id"]))],
                "sources": sorted({r["source"] for r in recs}, key=lambda s: int(s[1:])), "lists": lists,
                "roles": list(dict.fromkeys(r["fields"]["role"] for r in recs if r["source"] in lists and r["fields"].get("role")))}

    # -------------------------------------------------------------- links
    def _edges(self):
        out = {}
        for r in self.case.all("SELECT * FROM relations ORDER BY source_id, n"):
            if r["source_id"] not in self.sources:
                continue
            d = json.loads(r["detail"])
            if r["subject"] not in self.records:
                continue
            subject = self.who.find(r["subject"])
            if r["party"] in self.records:
                party = self.who.find(r["party"])
            else:
                party = "?" + r["id"]
                self.nodes[party] = {"id": party, "kind": "unknown", "name": "", "names": [], "date": None, "country": None, "records": [], "lists": [], "roles": [],
                                     "sources": [r["source_id"]], "unknown": d.get("party_unknown") or {"reason": "unknown", "description": None}}
            claim = {"id": r["id"], "source": r["source_id"], "where": json.loads(r["locator"]), "words": d.get("words") or {}, "directness": d["directness"],
                     "subject": r["subject"], "party": r["party"], "stated": d.get("stated"),
                     "interests": [{**i, "state": _state(i, d, self.day), "position": i["type"] in POSITIONS} for i in d["interests"]]}
            key = (subject, party)
            out.setdefault(key, {"id": f"{subject}>{party}", "subject": subject, "party": party, "claims": []})["claims"].append(claim)
        for e in out.values():
            live = [(c, i) for c in e["claims"] for i in c["interests"] if i["state"] in ("now", "undated")]
            own = [(c, i) for c, i in live if not i["position"]]
            e["live"] = bool(live)
            e["kind"] = "own" if own else "position" if live or all(i["position"] for c in e["claims"] for i in c["interests"]) else "own"
            e["declared_owner"] = any(i.get("beneficialOwnershipOrControl") is True for _, i in live)
            e["indirect"] = bool(own) and all(c["directness"] == "indirect" for c, _ in own)
            e["share"], e["disagree"] = self._combine(own)
        return out

    @staticmethod
    def _combine(own):
        """One range from everything declared. Inside one source, several parcels may add up or
        repeat each other, so the range runs from the largest to the sum. Across sources, from
        the lowest to the highest, and the difference is pointed out."""
        per: dict = {}
        for c, i in own:
            if i["type"] in ("shareholding", "votingRights") and c["directness"] != "indirect":
                s = _share(i)
                if s:
                    per.setdefault(c["source"], {}).setdefault(i["type"], []).append(s)
        ranges = []
        for kinds in per.values():
            v = kinds.get("shareholding") or kinds["votingRights"]
            ranges.append((max(x[0] for x in v), min(100.0, sum(x[1] for x in v))))
        if not ranges:
            return None, False
        return [min(r[0] for r in ranges), max(r[1] for r in ranges)], max(r[0] for r in ranges) > min(r[1] for r in ranges) + 0.01

    def up(self, k, positions=False):
        return [e for e in self.owners.get(k, []) if e["live"] and e["party"] != k and (positions or e["kind"] == "own")]

    def down(self, k, positions=False):
        return [e for e in self.holds.get(k, []) if e["live"] and (positions or e["kind"] == "own")]

    # ------------------------------------------------------------- chains
    def chain(self, start: str) -> dict:
        """Every way up from one company to the last owners a source names, with the shares multiplied."""
        ends: dict = {}
        state = {"paths": 0, "circle": [], "cut": False}

        def walk(k, path, seen):
            if state["paths"] >= MAX_PATHS or len(path) >= MAX_DEPTH:
                state["cut"] = True
                return
            above = [e for e in self.up(k) if not e["indirect"]]
            if not above:
                if path:
                    state["paths"] += 1
                    known = all(e["share"] for e in path)
                    lo = hi = 100.0
                    for e in path if known else []:
                        lo, hi = lo * e["share"][0] / 100, hi * e["share"][1] / 100
                    ends.setdefault(k, []).append({"steps": [{"edge": e["id"], "party": e["party"], "share": e["share"]} for e in path],
                                                   "low": lo if known else None, "high": hi if known else None})
                return
            for e in above:
                if e["party"] in seen:
                    ring = [start if not path else path[0]["subject"], *[x["party"] for x in path]]
                    ring = ring[ring.index(e["party"]):] if e["party"] in ring else ring
                    if set(ring) not in [set(x) for x in state["circle"]]:
                        state["circle"].append(ring)
                    continue
                walk(e["party"], [*path, e], seen | {e["party"]})
        walk(start, [], {start})
        out = []
        for k, paths in ends.items():
            known = [p for p in paths if p["low"] is not None]
            out.append({"node": k, "paths": paths, "low": round(sum(p["low"] for p in known), 4) if known else None,
                        "high": round(min(100.0, sum(p["high"] for p in known)), 4) if known else None, "complete": len(known) == len(paths)})
        out.sort(key=lambda x: (-(x["high"] or 0), x["node"]))
        return {"start": start, "ends": out, "circles": state["circle"], "cut": state["cut"]}

    def reach(self, k, positions) -> dict:
        """Everyone above k: {node: "own" | "position"}; a position counts only next to a company on the way."""
        got, queue = {}, [k]
        seen = {k}
        for x in queue:
            for e in self.up(x, positions):
                if e["party"] not in got or (got[e["party"]] == "position" and e["kind"] == "own"):
                    got[e["party"]] = e["kind"]
                if e["party"] not in seen and e["kind"] == "own":
                    seen.add(e["party"])
                    queue.append(e["party"])
        got.pop(k, None)
        return got

    # ---------------------------------------------------- unsettled matches
    def open_matches(self) -> list:
        """Matches with strong or unclear evidence that nobody has settled, one for each two points."""
        run = casework.run_row(self.case)
        out, seen = [], set()
        for m in self.case.all("SELECT id, a, b, p, view FROM matches WHERE run_id=? AND view<>'weak' ORDER BY p DESC, n", run["id"]) if run else []:
            if m["a"] not in self.records or m["b"] not in self.records:
                continue
            k, f = self.who.key(m["a"], m["b"]), self.who.follows(m["a"], m["b"])
            d = self.dec.get((m["a"], m["b"]))
            if k in seen or k[0] == k[1] or f == "rejected" or (d and d["verdict"] == "rejected"):
                continue
            seen.add(k)
            out.append({"id": m["id"], "a": k[0], "b": k[1], "p": m["p"], "view": m["view"], "standing": "inconclusive" if f == "inconclusive" else "candidate"})
        return out


# ----------------------------------------------------------------------- the view

def start_points(g: Graph) -> list:
    """Where the map opens: the bidders of a tender if there is one, else the companies with most owners."""
    tender = [k for k, n in g.nodes.items() if n["kind"] == "entity" and any(g.sources[s]["about"]["kind"] == "tender" for s in n["sources"])]
    if tender:
        return sorted(tender, key=casework._order)[:8]
    ranked = sorted((k for k, n in g.nodes.items() if n["kind"] == "entity" and g.owners.get(k)), key=lambda k: (-len(g.reach(k, False)), casework._order(k)))
    return ranked[:3]


def view(case, focus: list | None = None, day: str | None = None, positions: bool = False, width: int | None = None) -> dict:
    g = Graph(case, day)
    if focus:
        focus = [f if f in g.nodes else g.who.find(f) for f in focus]
        focus = list(dict.fromkeys(f for f in focus if f in g.nodes))[:12]
        if not focus:
            raise AppError("not_found", 404)
    else:
        focus = start_points(g)
    shown, cut = list(focus), False
    inside = set(shown)
    edges: dict = {}
    for step, start in ((g.up, focus), (g.down, focus)):
        queue, seen = list(start), set(start)
        for x in queue:
            for e in step(x, positions):
                y = e["party"] if step == g.up else e["subject"]
                if y not in inside and len(inside) >= MAX_NODES:
                    cut = True
                    continue
                edges[e["id"]] = e
                if y not in inside:
                    inside.add(y)
                    shown.append(y)
                if y not in seen and e["kind"] == "own":
                    seen.add(y)
                    queue.append(y)
    maybe = []
    for m in g.open_matches():
        if m["a"] in inside or m["b"] in inside:
            both = m["a"] in inside and m["b"] in inside
            if both or len([x for x in maybe if not x["both"]]) < 40:
                maybe.append({**m, "both": both})
    ghosts = [k for m in maybe for k in (m["a"], m["b"]) if k not in inside]
    ghosts = list(dict.fromkeys(ghosts))
    reach = {f: g.reach(f, positions) for f in focus}
    common = []
    for k in dict.fromkeys(x for f in focus for x in reach[f]):
        to = [f for f in focus if k in reach[f]]
        if len(to) > 1 and g.nodes[k]["kind"] != "unknown":
            common.append({"node": k, "focus": to, "ways": [reach[f][k] for f in to]})
    order = {"person": 0, "entity": 1}
    common.sort(key=lambda c: (order[g.nodes[c["node"]]["kind"]], -len(c["focus"]), casework._order(c["node"])))
    keep = [*shown, *ghosts]
    nodes = {k: {**g.nodes[k], "focus": k in focus, "ghost": k in ghosts, "more_up": sum(e["id"] not in edges for e in g.up(k, positions)),
                 "more_down": sum(e["id"] not in edges for e in g.down(k, positions))} for k in keep}
    for k in keep:
        for r in nodes[k]["records"]:
            r["source_name"] = g.sources[r["source"]]["about"]["name"]
    out = {"day": g.day, "positions": positions, "focus": focus, "cut": cut, "nodes": nodes, "edges": list(edges.values()), "maybe": maybe,
           "common": common, "chains": [g.chain(f) for f in focus if g.nodes[f]["kind"] == "entity"]}
    for c in out["chains"]:                       # a chain may pass through points the picture left out
        for e in c["ends"]:
            for k in [e["node"], *[s["party"] for p in e["paths"] for s in p["steps"]]]:
                if k not in nodes:
                    out.setdefault("others", {})[k] = {x: g.nodes[k][x] for x in ("id", "kind", "name")}
    if (width or PAGE) >= 640:
        out["picture"] = layout(out, width or PAGE)
    else:                                         # a phone: the largest boxes with which everything stands inside the width
        for box, gap in ((152, 18), (126, 14), (102, 10)):
            out["picture"] = layout(out, width, box, gap)
            if out["picture"]["w"] <= width:
                break
    return out


def points(case, text: str = "", start: int = 0, count: int = 50) -> dict:
    """People and companies to choose a starting point from."""
    g = Graph(case)
    q = " ".join(text.lower().split())
    from namevariants import normalize
    qn = normalize(q)
    items = [n for n in g.nodes.values() if n["kind"] != "unknown" and
             (not q or any(q in x.lower() or (qn and qn in normalize(x)) for x in n["names"]) or any(q == r["id"].lower() for r in n["records"]))]
    items.sort(key=lambda n: (n["name"].lower(), n["id"]))
    return {"total": len(items), "items": [{**{k: n[k] for k in ("id", "kind", "name", "date", "country", "sources")}, "records": len(n["records"]),
                                            "owners": len(g.up(n["id"])), "holds": len(g.down(n["id"]))} for n in items[start:start + min(count, 200)]]}


# ------------------------------------------------------------------------ picture

PAGE = 980                                       # parts that are not linked stand beside each other up to this width
W, GAP, ROW = 208, 30, 96                        # width of a box, space between boxes, space between rows
LINE = 17


def _wrap(name: str, width: int = 26, lines: int = 3) -> list:
    out, line = [], ""
    for w in name.split():
        while len(w) > width:
            if line:
                out.append(line)
                line = ""
            at = w.rfind("-", 1, width) + 1          # at its own hyphen where it has one
            out.append(w[:at] if at else w[:width - 1] + "-")
            w = w[at or width - 1:]
        if line and len(line) + 1 + len(w) > width:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    if line:
        out.append(line)
    if len(out) > lines:
        out = [*out[:lines - 1], out[lines - 1][:width - 1] + "…"]
    return out or [""]


def layout(v: dict, page: float = PAGE, box: int = W, gap: int = GAP) -> dict:
    """Places for boxes and lines: owners above, holdings below. The screen and the report draw
    the same picture. Parts with no line between them are laid out on their own, then set in rows."""
    part = {k: k for k in v["nodes"]}

    def find(k):
        while part[k] != k:
            k = part[k]
        return k
    for a, b in [(e["subject"], e["party"]) for e in v["edges"]] + [(m["a"], m["b"]) for m in v["maybe"]]:
        part[find(a)] = find(b)
    groups: dict = {}
    for k in [*v["focus"], *v["nodes"]]:
        g = groups.setdefault(find(k), [])
        if k not in g:
            g.append(k)
    done = []
    for ks in groups.values():
        inside = set(ks)
        done.append(_part({"nodes": {k: v["nodes"][k] for k in v["nodes"] if k in inside}, "focus": [f for f in v["focus"] if f in inside],
                           "edges": [e for e in v["edges"] if e["subject"] in inside], "maybe": [m for m in v["maybe"] if m["a"] in inside]}, box, gap))
    out = {"w": 0.0, "h": 0.0, "boxes": [], "lines": [], "dashes": []}
    left, widest = done, max((p["w"] for p in done), default=0)
    while left:                                    # a row: the next part, then every later one that still fits
        x, tall, rest = 0.0, max(p["h"] for p in left[:1]), []
        for p in left:
            if x and (x + p["w"] > max(page, widest) or p["h"] > tall * 1.6):
                rest.append(p)
                continue
            for b in p["boxes"]:
                out["boxes"].append({**b, "x": round(b["x"] + x, 1), "y": round(b["y"] + out["h"], 1)})
            for l in p["lines"]:
                out["lines"].append({**l, "d": _move(l["d"], x, out["h"]), "head": [round(l["head"][0] + x, 1), round(l["head"][1] + out["h"], 1), l["head"][2]],
                                     "label": [round(l["label"][0] + x, 1), round(l["label"][1] + out["h"], 1)]})
            out["dashes"] += [{**l, "d": _move(l["d"], x, out["h"])} for l in p["dashes"]]
            x += p["w"] - (30 if box > 200 else 0)
            tall = max(tall, p["h"])
        out["w"] = max(out["w"], round(x + (30 if box > 200 else 0), 1))
        out["h"] = round(out["h"] + tall + (34 if rest else 0), 1)
        left = rest
    return out


def _move(d: str, dx: float, dy: float) -> str:
    """Shift a path. Every path here is written in absolute pairs."""
    n = iter(range(10 ** 6))
    return re.sub(r"-?\d+\.?\d*", lambda m: f"{float(m.group()) + (dy if next(n) % 2 else dx):.1f}", d)


def _part(v: dict, W: int, GAP: int) -> dict:          # noqa: N803
    nodes, edges = v["nodes"], v["edges"]
    main = [k for k in nodes if not nodes[k]["ghost"]]
    up: dict = {k: [] for k in main}
    down: dict = {k: [] for k in main}
    for e in edges:
        up[e["subject"]].append(e["party"])
        down[e["party"]].append(e["subject"])
    # rows: the longest way from the starting points, leaving out lines that close a circle
    row, back = {}, set()

    def place(start, nxt, sign):
        color: dict = {}

        def visit(k, depth):
            if color.get(k) == 1:
                return
            if sign * row.get(k, sign * -1) < depth or k not in row:
                row[k] = sign * depth
            elif k in color:
                return
            color[k] = 1
            for y in sorted(set(nxt[k]), key=str):
                if color.get(y) == 1:
                    back.add((k, y) if sign < 0 else (y, k))
                elif not (y in v["focus"] and y != k):
                    if len(color) < 5000:
                        visit(y, depth + 1)
                elif sign * row.get(y, 0) < depth + 1 and y in v["focus"]:
                    continue
            color[k] = 2
        for s in start:
            visit(s, 0)
    for f in v["focus"]:
        row[f] = 0
    place(v["focus"], up, -1)
    held = {k: r for k, r in row.items()}
    place([f for f in v["focus"]], {k: [y for y in down[k] if held.get(y, 0) >= 0 or y not in held] for k in main}, 1)
    for k in main:
        row.setdefault(k, 0)
    # a starting point that owns another starting point stands above it
    for _ in range(len(v["focus"])):
        for e in edges:
            if e["subject"] in v["focus"] and e["party"] in v["focus"] and (e["subject"], e["party"]) not in back and row[e["party"]] >= row[e["subject"]]:
                if row[e["party"]] - 1 >= -len(v["focus"]):
                    row[e["party"]] = row[e["subject"]] - 1
    for m in v["maybe"]:                           # unsettled matches stand beside the point they may join
        for a, b in ((m["a"], m["b"]), (m["b"], m["a"])):
            if a in row and b not in row and nodes[b]["ghost"]:
                row[b] = row[a]
    for k in nodes:
        row.setdefault(k, 0)
    # a line that passes a row on its way gets a place of its own there, so it never runs behind a box
    bends: dict = {}
    near: dict = {k: [] for k in nodes}
    for n, e in enumerate(edges):
        s, p = e["subject"], e["party"]
        way = [p]
        for r in range(row[p] + 1, row[s]):
            k = f"~{n}~{r}"
            row[k], near[k] = r, []
            way.append(k)
        way.append(s)
        bends[e["id"]] = way
        for x, y in zip(way, way[1:]):
            near[x].append(y)
            near[y].append(x)
    items = [*nodes, *(k for k in row if k[0] == "~")]
    rows: dict = {}
    for k in items:
        rows.setdefault(row[k], []).append(k)
    beside: dict = {k: [] for k in items}
    for m in v["maybe"]:
        beside[m["a"]].append(m["b"])
        beside[m["b"]].append(m["a"])
    pos = {k: float(i) for r in rows.values() for i, k in enumerate(r)}

    def rank(k):
        return casework._order(k) if k[0] not in "?~" else (0, False, 0, k)
    for turn in range(12):                         # order inside a row: near what a box is linked to
        for r in sorted(rows, reverse=bool(turn % 2)):
            def pull(k):
                n = [pos[x] for x in near[k] if row[x] != r] or [pos[x] + 0.3 for x in beside[k] if not nodes[x]["ghost"]] or [pos[k]]
                return sum(n) / len(n)
            rows[r].sort(key=lambda k: (pull(k), rank(k)))
            for i, k in enumerate(rows[r]):
                pos[k] = i - (len(rows[r]) - 1) / 2
    size = {}
    for k in items:
        if k[0] == "~":
            size[k] = ([], 0)
            continue
        n = nodes[k]
        lines = _wrap(n["name"], W // 8, 3 if W > 200 else 4) if n["kind"] != "unknown" else []
        size[k] = (lines, 20 + LINE * max(1, len(lines)) + 17 * (1 + bool(n["lists"])))

    def apart(a, b):
        wa, wb = (22 if k[0] == "~" else W for k in (a, b))
        return (wa + wb) / 2 + (GAP if "~" not in (a[0], b[0]) else 16)
    x: dict = {}
    for r in rows.values():
        at_ = 0.0
        for i, k in enumerate(r):
            at_ += apart(r[i - 1], k) if i else 0
            x[k] = at_
        for k in r:
            x[k] -= at_ / 2
    for turn in range(40):                         # then slide each box towards its links without overlap
        for r in sorted(rows, reverse=bool(turn % 2)):
            ks = rows[r]
            want = []
            for k in ks:
                there = [x[y] for y in near[k] if row[y] != r]
                want.append(sum(there) / len(there) if there else x[k])
            left = []
            for i, w in enumerate(want):
                left.append(w if not i else max(w, left[-1] + apart(ks[i - 1], ks[i])))
            right = [0.0] * len(ks)
            for i in range(len(ks) - 1, -1, -1):
                right[i] = want[i] if i == len(ks) - 1 else min(want[i], right[i + 1] - apart(ks[i], ks[i + 1]))
            for k, a, b in zip(ks, left, right):
                x[k] = (a + b) / 2

    def shut(k):                                   # is there a box to the right in the same row?
        return any(k2[0] != "~" and x[k2] > x[k] for k2 in rows[row[k]])
    y, top, span = {}, 24.0 if any(row[e["party"]] >= row[e["subject"]] and (shut(e["subject"]) or e["party"] == e["subject"]) for e in edges) else 0.0, {}
    for r in sorted(rows):
        h = max(size[k][1] for k in rows[r])
        for k in rows[r]:
            y[k] = top + (h - size[k][1]) / 2
        span[r] = (top + 14, top + h + 14)
        top += h + ROW
    x0 = min((x[k] - (11 if k[0] == "~" else W / 2) for k in items), default=0)
    margin = 40 if W > 200 else 14
    boxes = [{"id": k, "x": round(x[k] - W / 2 - x0 + margin, 1), "y": round(y[k] + 14, 1), "w": W, "h": size[k][1], "lines": size[k][0]} for k in nodes]
    at = {b["id"]: b for b in boxes}
    middle = {k: x[k] - x0 + margin for k in items}
    ports: dict = {}
    lines = []
    for e in edges:                                # lines leave a box spread along its edge, in the order of where they go
        way = bends[e["id"]]
        if row[way[0]] < row[way[-1]]:
            ports.setdefault((way[0], "bottom"), []).append((way[1], e["id"]))
            ports.setdefault((way[-1], "top"), []).append((way[-2], e["id"]))
    for others in ports.values():
        others.sort(key=lambda o: (middle[o[0]], o[1]))

    def px(k, side, other):
        o = ports[(k, side)]
        n = len(o)
        return middle[k] + (o.index(other) - (n - 1) / 2) * min(34, (W - 40) / max(1, n - 1) if n > 1 else 0)
    width = max([b["x"] + W for b in boxes] + [middle[k] + 40 for k in items if k[0] == "~"], default=0)
    for e in edges:
        s, p, way = at[e["subject"]], at[e["party"]], bends[e["id"]]
        if row[e["party"]] < row[e["subject"]]:
            x1, y1, x2, y2 = px(way[0], "bottom", (way[1], e["id"])), p["y"] + p["h"], px(way[-1], "top", (way[-2], e["id"])), s["y"]
            d, cx, cy, label = f"M{x1:.1f} {y1:.1f}", x1, y1, None
            for k in way[1:]:
                last = k == way[-1]
                nx, ny = (x2, y2 - 7) if last else (middle[k], span[row[k]][0])
                mid = (cy + ny) / 2
                d += f"C{cx:.1f} {mid:.1f} {nx:.1f} {mid:.1f} {nx:.1f} {ny:.1f}"
                label = label or [round((cx + nx) / 2, 1), round((cy + (y2 if last else ny)) / 2, 1)]
                cx, cy = nx, ny
                if not last:
                    cy = span[row[k]][1]
                    d += f"L{cx:.1f} {cy:.1f}"
            head = [round(x2, 1), round(y2, 1), 0]
        elif e["party"] == e["subject"]:           # a loop over the corner of its own box
            x1, y2, out_ = s["x"] + W * 0.78, s["y"] + s["h"] * 0.24, s["x"] + W + min(22, GAP - 3)
            d = f"M{x1:.1f} {s['y']:.1f}C{x1:.1f} {s['y'] - 24:.1f} {out_:.1f} {s['y'] - 24:.1f} {out_:.1f} {s['y']:.1f}C{out_:.1f} {y2:.1f} {out_:.1f} {y2:.1f} {s['x'] + W + 7:.1f} {y2:.1f}"
            head, label = [round(s["x"] + W, 1), round(y2, 1), 90], [round((x1 + out_) / 2, 1), round(s["y"] - 18, 1)]
            width = max(width, out_ + 6)
        else:                                      # the line that closes a circle runs round the side
            side = max(b["x"] + W for b in boxes if row[e["subject"]] <= row[b["id"]] <= row[e["party"]]) + 30
            y1 = p["y"] + p["h"] / 2
            if shut(e["party"]):
                y1, x1 = p["y"] + p["h"] + 18, p["x"] + W * 0.75
                d = f"M{x1:.1f} {p['y'] + p['h']:.1f}C{x1:.1f} {y1:.1f} {x1:.1f} {y1:.1f} {x1 + 18:.1f} {y1:.1f}"
            else:
                d = f"M{p['x'] + p['w']:.1f} {y1:.1f}"
            top_, x2 = shut(e["subject"]), s["x"] + W * 0.75
            y2 = s["y"] - 18 if top_ else s["y"] + s["h"] / 2
            d += f"L{side - 18:.1f} {y1:.1f}C{side:.1f} {y1:.1f} {side:.1f} {y1:.1f} {side:.1f} {y1 - 18:.1f}L{side:.1f} {y2 + 18:.1f}C{side:.1f} {y2:.1f} {side:.1f} {y2:.1f} {side - 18:.1f} {y2:.1f}"
            if top_:
                d += f"L{x2 + 14:.1f} {y2:.1f}C{x2:.1f} {y2:.1f} {x2:.1f} {y2:.1f} {x2:.1f} {s['y'] - 7:.1f}"
                head = [round(x2, 1), round(s["y"], 1), 0]
            else:
                d += f"L{s['x'] + s['w'] + 7:.1f} {y2:.1f}"
                head = [round(s["x"] + s["w"], 1), round(y2, 1), 90]
            label = [round(side, 1), round((y1 + y2) / 2, 1)]
            width = max(width, side + 34)
        lines.append({"id": e["id"], "d": d, "head": head, "label": label})
    dashes, arcs = [], [30.0]
    for m in v["maybe"]:
        a, b = sorted((at[m["a"]], at[m["b"]]), key=lambda t: t["x"])
        if abs(a["y"] + a["h"] / 2 - b["y"] - b["h"] / 2) < 60 and a["x"] + W <= b["x"]:
            x1, y1, x2, y2 = a["x"] + W, a["y"] + a["h"] / 2, b["x"], b["y"] + b["h"] / 2
            bow = 0 if x2 - x1 <= GAP + 2 else -(a["h"] / 2 + 16)
            if bow:
                arcs.append(min(a["y"], b["y"]))
            d = f"M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" if not bow else \
                f"M{a['x'] + W / 2 + 30:.1f} {a['y']:.1f}C{a['x'] + W / 2 + 60:.1f} {a['y'] - 34:.1f} {b['x'] + W / 2 - 60:.1f} {b['y'] - 34:.1f} {b['x'] + W / 2 - 30:.1f} {b['y']:.1f}"
        else:
            hi, lo = (a, b) if a["y"] < b["y"] else (b, a)
            d = f"M{hi['x'] + W / 2:.1f} {hi['y'] + hi['h']:.1f}L{lo['x'] + W / 2:.1f} {lo['y']:.1f}"
        dashes.append({"id": m["id"], "d": d})
    drop = round(30.0 - min(arcs), 1)                     # an arc over the top row needs room above it
    if drop > 0:
        boxes = [{**b, "y": round(b["y"] + drop, 1)} for b in boxes]
        lines = [{**l, "d": _move(l["d"], 0, drop), "head": [l["head"][0], round(l["head"][1] + drop, 1), l["head"][2]],
                  "label": [l["label"][0], round(l["label"][1] + drop, 1)]} for l in lines]
        dashes = [{**l, "d": _move(l["d"], 0, drop)} for l in dashes]
    height = max((b["y"] + b["h"] for b in boxes), default=0) + 14
    return {"w": round(width + margin, 1), "h": round(height, 1), "boxes": boxes, "lines": lines, "dashes": dashes}


# ------------------------------------------------------------------------- checks

def checks(case, day: str | None = None) -> dict:
    """What does not fit together. Each finding names the records or relationships it rests on."""
    g = Graph(case, day)
    out: dict = {}

    def found(code, level, **item):
        out.setdefault(code, {"code": code, "level": level, "items": []})["items"].append(item)

    def names(*ks):
        return [{"id": k, "name": g.nodes[k]["name"] or "?", "kind": g.nodes[k]["kind"]} for k in ks]

    # shares above 100%, source by source, because two sources may repeat each other
    for k, owners in g.owners.items():
        per: dict = {}
        for e in owners:
            for c in e["claims"]:
                for i in c["interests"]:
                    if i["state"] in ("now", "undated") and i["type"] == "shareholding" and c["directness"] != "indirect" and _share(i):
                        per.setdefault(c["source"], {})[(c["id"], json.dumps(i, sort_keys=True))] = (_share(i)[0], c, e["party"])
        for s, claims in per.items():
            total = sum(v[0] for v in claims.values())
            if total > 100.5:
                found("shares_over", "problem", nodes=names(k), source=s, total=round(total, 2),
                      claims=[{"id": c["id"], "where": c["where"], "party": names(p)[0], "share": x} for x, c, p in claims.values()])
    # a company above itself: most often two different ones were joined, so the decisions that joined them are named
    for e in g.edges.values():
        if e["party"] == e["subject"]:
            ways = [g.who.path(c["party"], c["subject"]) for c in e["claims"] if c["party"] != c["subject"]]
            found("owns_self", "problem", nodes=names(e["subject"]), claims=[{"id": c["id"], "source": c["source"], "where": c["where"]} for c in e["claims"]],
                  because=[{"a": x, "b": y, "match": g.dec[(x, y)]["match_id"]} for x, y in (ways[0] if ways else [])])
    # circles
    seen = set()
    for k in g.nodes:
        if g.nodes[k]["kind"] == "entity" and g.owners.get(k):
            for ring in g.chain(k)["circles"]:
                if frozenset(ring) not in seen:
                    seen.add(frozenset(ring))
                    found("circle", "problem", nodes=names(*ring))
    # nobody declared above a company the investigation starts from; for the others only a count
    tender = {k for k, n in g.nodes.items() if any(g.sources[s]["about"]["kind"] == "tender" for s in n["sources"])}
    for k, n in g.nodes.items():
        if n["kind"] != "entity" or g.up(k):
            continue
        if k in tender or g.down(k):
            found("no_owner", "problem" if k in tender else "note", nodes=names(k))
    for e in g.edges.values():
        for c in e["claims"]:
            at = {"id": c["id"], "source": c["source"], "where": c["where"]}
            if e["party"][0] == "?":
                found("owner_unknown", "note", nodes=names(e["subject"]), claims=[at], reason=g.nodes[e["party"]]["unknown"])
            for i in c["interests"]:
                if i.get("startDate") and i.get("endDate") and i["endDate"] < i["startDate"]:
                    found("dates_reversed", "problem", nodes=names(e["party"], e["subject"]), claims=[at], start=i["startDate"], end=i["endDate"])
                if i.get("beneficialOwnershipOrControl") is True and g.nodes[e["party"]]["kind"] == "entity":
                    found("company_as_owner", "problem", nodes=names(e["party"], e["subject"]), claims=[at])
        if e["disagree"]:
            found("sources_disagree", "problem", nodes=names(e["party"], e["subject"]), low=e["share"][0], high=e["share"][1],
                  claims=[{"id": c["id"], "source": c["source"], "where": c["where"], "share": next((_share(i) for i in c["interests"] if _share(i)), None)} for c in e["claims"]])
    # one person or company, by the reviewers' decisions, with details that disagree
    for k, members in g.who.groups().items():
        recs = [g.records[m] for m in members if m in g.records]
        for field in ("number", "date"):
            vals: dict = {}
            for r in recs:
                if field == "number":
                    from ddlink.records import norm_id
                    for i in r["fields"].get("ids") or []:
                        vals.setdefault(i["type"], {}).setdefault(norm_id(i["value"]), []).append((r["id"], i["value"]))
                elif iso_date(r["fields"].get("dob")):
                    vals.setdefault("date", {}).setdefault(iso_date(r["fields"]["dob"]), []).append((r["id"], r["fields"]["dob"]))
            for t, by in vals.items():
                if len(by) > 1:
                    found("group_" + field, "problem", nodes=names(g.who.find(recs[0]["id"])), type=t, values=[{"value": v[0][1], "records": [x[0] for x in v][:6]} for v in by.values()])
    dec = g.dec
    for a, b in g.who.clashes():
        found("decisions_clash", "problem", records=[a, b], match=dec[(a, b)]["match_id"], names=[g.records[x]["name"] for x in (a, b) if x in g.records],
              because=[{"a": x, "b": y, "match": dec[(x, y)]["match_id"]} for x, y in g.who.path(a, b)])
    run = casework.run_row(case)
    m = casework.matches(case, None, {"count": 1})
    if run is None or not m["current"]:
        found("run_missing" if run is None else "run_old", "problem")
    if m["counts"].get("to_review"):
        found("to_review", "note", n=m["counts"]["to_review"])
    for s in g.sources.values():
        for kind in matching.KINDS:
            if s["about"].get("once_" + kind) == "unknown" and s["stats"]["kinds"][kind] > 20:
                found("once_unknown", "note", source=s["id"], kind=kind)
        ck = s["stats"].get("check")
        if ck and ck["errors"]:
            found("standard", "problem", source=s["id"], n=ck["errors"])
        repeated = next((x[1]["n"] for x in s["stats"]["notes"] if x[0] == "note_repeated_row"), 0)
        if repeated:
            found("rows_repeated", "note", source=s["id"], n=repeated)
    order = ["decisions_clash", "owns_self", "run_missing", "run_old", "circle", "shares_over", "sources_disagree", "company_as_owner", "dates_reversed", "group_number", "group_date",
             "standard", "no_owner", "owner_unknown", "rows_repeated", "once_unknown", "to_review"]
    groups = sorted(out.values(), key=lambda x: (order.index(x["code"]),))
    for x in groups:
        x["items"].sort(key=lambda i: i.get("level", 0))
        x["n"] = len(x["items"])
    return {"day": g.day, "problems": sum(x["n"] for x in groups if x["level"] == "problem"), "notes": sum(x["n"] for x in groups if x["level"] == "note"),
            "groups": groups, "looked": {"companies": sum(n["kind"] == "entity" for n in g.nodes.values()), "people": sum(n["kind"] == "person" for n in g.nodes.values()),
                                         "links": sum(len(e["claims"]) for e in g.edges.values())}}
