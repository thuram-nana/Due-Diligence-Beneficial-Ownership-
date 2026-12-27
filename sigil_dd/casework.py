# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""What people do in an investigation: open it, add and describe sources, run the matching,
review matches. Every function that changes something writes one history entry."""
from __future__ import annotations

import json
from functools import lru_cache

from . import __version__, bods, mapping, matching, readers, scripts
from .store import CaseFile, result_hash, source_hash
from .util import AppError, canonical, now, sha256, text, valid_date

SOURCE_KINDS = ("register", "ownership", "list", "gazette", "tender", "media", "leak", "other")
ANSWERS = ("yes", "no", "unknown")
VERDICTS = ("supported", "rejected", "inconclusive", "candidate")       # candidate = taken back to review


def actor(name) -> str:
    s = text(name, 80).replace("\n", " ")
    if len(s) < 2:
        raise AppError("reviewer_needed", 422)
    return s


# --------------------------------------------------------------- the investigation

def _case(data: dict, old: dict | None = None) -> dict:
    out = dict(old or {})
    for k, n in (("title", 200), ("question", 2000), ("basis", 2000), ("reference", 100)):
        if k in data or k not in out:
            out[k] = text(data.get(k), n)
    if not out["title"]:
        raise AppError("title_needed", 422)
    return out


def open_case(path: str, who: str, data: dict, demo: bool = False) -> CaseFile:
    who = actor(who)
    info = _case(data)
    case = CaseFile.create(path)
    with case.change() as c:
        at = now()
        full = {**info, "opened": at, "opened_by": who, "invented": bool(demo)}
        c.meta("case", full)
        c.log(who, "case_opened", {"case": full}, at)
    return case


def edit_case(case: CaseFile, who: str, data: dict) -> dict:
    who, old = actor(who), case.meta("case")
    new = _case(data, old)
    if new != old:
        with case.change() as c:
            c.meta("case", new)
            c.log(who, "case_edited", {"case": new, "before": {k: old[k] for k in old if old[k] != new[k]}})
    return new


# ------------------------------------------------------------------------- sources

def look(name: str, data: bytes, sheet: str | None = None) -> dict:
    """First look at a file: what it is, its columns, a suggested mapping."""
    fmt = readers.sniff(name, data)
    if fmt == "bods":
        items = readers.read_json(data)
        got = bods.read(items, "S0")
        return {"format": "bods", "check": _short_check(got["check"]), **_preview(got)}
    t = readers.read_table(fmt, data, {"sheet": sheet})
    return {"format": fmt, "columns": t.columns, "sample": t.rows[:8], "rows": len(t.rows), "reading": t.reading,
            "suggested": mapping.suggest(t.columns, t.rows), "notes": t.notes}


def _short_check(check: dict) -> dict:
    groups: dict = {}
    for p in check["problems"]:
        g = groups.setdefault((p["level"], p["code"]), {"level": p["level"], "code": p["code"], "n": 0, "first": []})
        g["n"] += 1
        if len(g["first"]) < 5:
            g["first"].append({k: p[k] for k in ("n", "statement", "at", "detail")})
    order = {"error": 0, "warning": 1}
    return {**{k: check[k] for k in ("version", "statements", "errors", "warnings")},
            "groups": sorted(groups.values(), key=lambda g: (order[g["level"]], -g["n"]))}


def _preview(got: dict) -> dict:
    kinds = {"person": 0, "entity": 0}
    for r in got["records"]:
        kinds[r["kind"]] += 1
    return {"kinds": kinds, "relations": len(got["relations"]), "notes": got["notes"],
            "first": [{"id": r["id"], "kind": r["kind"], "name": r["name"], "fields": r["fields"], "where": r["where"][0]}
                      for r in got["records"][:8]]}


def read_source(fmt: str, data: bytes, reading: dict, how: dict, source_id: str) -> dict:
    """The one road from a stored file to records. Import and every later check use it."""
    if fmt == "bods":
        got = bods.read(readers.read_json(data), source_id)
    else:
        t = readers.read_table(fmt, data, reading)
        got = {**mapping.apply(t, mapping.check(how, t.columns), source_id), "statements": []}
    n = sum(scripts.exact_only(r["name"]) for r in got["records"])
    if n:
        got["notes"] = [*got["notes"], ["note_script", {"n": n}]]
    return got


def preview(name: str, data: bytes, reading: dict, how: dict) -> dict:
    return _preview(read_source(readers.sniff(name, data), data, reading, how, "S0"))


def _about(data: dict, kinds: dict, old: dict | None = None) -> dict:
    out = dict(old or {"set_aside": False, "set_aside_reason": ""})
    for k, n in (("name", 120), ("origin", 500), ("note", 2000)):
        if k in data or k not in out:
            out[k] = text(data.get(k), n)
    if not out["name"]:
        raise AppError("source_name_needed", 422)
    if "kind" in data or "kind" not in out:
        out["kind"] = data.get("kind") if data.get("kind") in SOURCE_KINDS else "other"
    if "retrieved" in data or "retrieved" not in out:
        out["retrieved"] = data.get("retrieved") or None
        if out["retrieved"] and not valid_date(out["retrieved"]):
            raise AppError("date_bad", 422)
    for kind in matching.KINDS:
        k = "once_" + kind
        if k in data or k not in out:
            v = data.get(k)
            if kinds.get(kind, 0) > 1 and v not in ANSWERS:
                raise AppError("once_needed", 422, kind=kind)
            out[k] = v if v in ANSWERS else None
    if "set_aside" in data:
        out["set_aside"] = bool(data["set_aside"])
        out["set_aside_reason"] = text(data.get("set_aside_reason"), 500)
        if out["set_aside"] and not out["set_aside_reason"]:
            raise AppError("reason_needed", 422)
    return out


def add_source(case: CaseFile, who: str, name: str, data: bytes, reading: dict | None, how: dict | None, about: dict) -> dict:
    who = actor(who)
    fmt = readers.sniff(name, data)
    reading = {k: v for k, v in (reading or {}).items() if k == "sheet" and isinstance(v, str)}
    n = (case.value("SELECT MAX(n) FROM sources") or 0) + 1
    sid = f"S{n}"
    if fmt != "bods":
        t = readers.read_table(fmt, data, reading)
        how = mapping.check(how or mapping.suggest(t.columns, t.rows), t.columns)
        reading = {k: v for k, v in t.reading.items() if k != "sheets"}
    else:
        how = {}
    got = read_source(fmt, data, reading, how, sid)
    kinds = _preview(got)["kinds"]
    info = _about(about, kinds)
    sha = sha256(data)
    known = case.one("SELECT id FROM sources WHERE file_sha=?", sha)
    if known and fmt != "xlsx":
        raise AppError("source_already_there", 409, source=known["id"])
    file_name = text(name.replace("\\", "/").split("/")[-1], 200) or "file"
    stats = {"kinds": kinds, "relations": len(got["relations"]), "statements": len(got["statements"]), "notes": got["notes"],
             **({"check": _short_check(got["check"])} if fmt == "bods" else {})}
    with case.change() as c:
        at = now()
        if not c.run("SELECT 1 FROM files WHERE sha256=?", sha).fetchone():
            c.run("INSERT INTO files VALUES(?,?,?,?)", sha, file_name, len(data), data)
        rows = [(r["id"], sid, i, r["kind"], r["name"], canonical(r["where"]), canonical(r["fields"]), canonical(r["raw"]))
                for i, r in enumerate(got["records"], 1)]
        rel = [(r["id"], sid, i, r["subject"], r["party"], canonical(r["where"]),
                canonical({k: v for k, v in r.items() if k not in ("id", "subject", "party", "where")}))
               for i, r in enumerate(got["relations"], 1)]
        st = [(sid, s["n"], s["statement_id"], s["record_key"], s["record_type"], int(s["current"]), canonical(s["content"]))
              for s in got["statements"]]
        # the source row goes in first because the others refer to it; its fingerprint is computed the same way source_hash() does
        content = sha256(canonical([[[r[0], r[3], r[4], r[5], r[6], r[7]] for r in rows],
                                    [[r[0], r[3], r[4], r[5], r[6]] for r in rel], [s[6] for s in st]]))
        stats["content_hash"] = content
        c.run("INSERT INTO sources VALUES(?,?,?,?,?,?,?,?,?,?)", sid, n, sha, file_name, fmt, canonical(reading), canonical(how), at, who,
              canonical(stats))
        c.many("INSERT INTO records VALUES(?,?,?,?,?,?,?,?)", rows)
        c.many("INSERT INTO relations VALUES(?,?,?,?,?,?,?)", rel)
        c.many("INSERT INTO statements VALUES(?,?,?,?,?,?,?)", st)
        c.log(who, "source_added", {"source": sid, "file": file_name, "file_sha256": sha, "size": len(data), "format": fmt,
                                    "reading": reading, "mapping": how, "records": kinds, "relations": len(rel), "content_hash": content, "stats_hash": sha256(canonical(stats))}, at)
        seq, _ = c.log(who, "source_described", {"source": sid, "about": info}, at)
        c.run("INSERT INTO source_about VALUES(?,?,?)", seq, sid, canonical(info))
    if source_hash(case, sid) != content:
        raise AppError("internal", 500)
    return source(case, sid)


def describe_source(case: CaseFile, who: str, sid: str, data: dict) -> dict:
    who, s = actor(who), source(case, sid)
    new = _about(data, s["stats"]["kinds"], s["about"])
    if new != s["about"]:
        with case.change() as c:
            seq, _ = c.log(who, "source_described", {"source": sid, "about": new})
            c.run("INSERT INTO source_about VALUES(?,?,?)", seq, sid, canonical(new))
    return source(case, sid)


def _source_row(case, r) -> dict:
    about = json.loads(case.value("SELECT about FROM source_about WHERE source_id=? ORDER BY seq DESC LIMIT 1", r["id"]))
    stats = json.loads(r["stats"])
    return {"id": r["id"], "file_name": r["file_name"], "file_sha": r["file_sha"], "size": case.value("SELECT size FROM files WHERE sha256=?", r["file_sha"]),
            "format": r["format"], "reading": json.loads(r["reading"]), "mapping": json.loads(r["mapping"]), "at": r["at"], "actor": r["actor"],
            "stats": stats, "content_hash": stats["content_hash"], "about": about, "set_aside": about["set_aside"]}


def sources(case: CaseFile) -> list:
    return [_source_row(case, r) for r in case.all("SELECT * FROM sources ORDER BY n")]


def source(case: CaseFile, sid: str) -> dict:
    r = case.one("SELECT * FROM sources WHERE id=?", sid)
    if not r:
        raise AppError("not_found", 404)
    return _source_row(case, r)


def record(case: CaseFile, rid: str) -> dict:
    r = case.one("SELECT * FROM records WHERE id=?", rid)
    if not r:
        raise AppError("not_found", 404)
    return {"id": r["id"], "source": r["source_id"], "kind": r["kind"], "name": r["name"], "where": json.loads(r["locator"]),
            "fields": json.loads(r["fields"]), "raw": json.loads(r["raw"])}


# ---------------------------------------------------------------------------- runs

def _specs(case: CaseFile) -> list:
    return [{"id": s["id"], "name": s["about"]["name"], "file_sha256": s["file_sha"], "content_hash": s["content_hash"],
             "once": {"person": s["about"].get("once_person"), "entity": s["about"].get("once_entity")}}
            for s in sources(case) if not s["set_aside"]]


def job(case: CaseFile, settings: dict | None) -> dict:
    return matching.prepare(case, matching.check_settings(settings), _specs(case))


def save_run(case: CaseFile, who: str, job_: dict, result: dict) -> str:
    who = actor(who)
    n = (case.value("SELECT MAX(n) FROM runs") or 0) + 1
    rid = f"R{n}"
    rows = [(f"{rid}-M{i}", rid, i, m["kind"], m["a"], m["b"], m["p"], m["view"], canonical(m["detail"]))
            for i, m in enumerate(result["matches"], 1)]
    rh = result_hash(result["summary"], [[r[3], r[4], r[5], r[7], r[8]] for r in rows])
    shown = {k: v["shown"] for k, v in result["summary"]["kinds"].items()}
    with case.change() as c:
        at = now()
        c.run("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?)", rid, n, at, who, canonical(job_["settings"]), canonical(result["engine"]),
              canonical(job_["sources"]), job_["input_hash"], rh, canonical(result["summary"]))
        c.many("INSERT INTO matches VALUES(?,?,?,?,?,?,?,?,?)", rows)
        c.log(who, "run", {"run": rid, "settings": job_["settings"], "engine": result["engine"], "sources": job_["sources"],
                           "input_hash": job_["input_hash"], "result_hash": rh, "matches": shown}, at)
    return rid


def run_row(case: CaseFile, rid: str | None = None) -> dict | None:
    r = case.one("SELECT * FROM runs WHERE id=?", rid) if rid else case.one("SELECT * FROM runs ORDER BY n DESC LIMIT 1")
    if not r:
        if rid:
            raise AppError("not_found", 404)
        return None
    return {"id": r["id"], "at": r["at"], "actor": r["actor"], "settings": json.loads(r["settings"]), "engine": json.loads(r["engine"]),
            "sources": json.loads(r["inputs"]), "input_hash": r["input_hash"], "result_hash": r["result_hash"], "summary": json.loads(r["summary"])}


def runs(case: CaseFile) -> list:
    return [run_row(case, r["id"]) for r in case.all("SELECT id FROM runs ORDER BY n DESC")]


def run_is_current(case: CaseFile, run: dict) -> bool:
    """False when sources or their descriptions changed after the run."""
    return canonical(run["sources"]) == canonical(_specs(case))


def repeat_job(case: CaseFile, rid: str) -> dict:
    r = run_row(case, rid)
    j = matching.prepare(case, r["settings"], r["sources"])
    if j["input_hash"] != r["input_hash"]:
        # the first previews handed names in other scripts to engine 5 in another form, so its runs on them cannot be repeated
        old = r["engine"]["version"].startswith("5.") and any(scripts.exact_only(x["name"]) for rows in j["kinds"].values() for x in rows)
        raise AppError("repeat_old_engine" if old else "repeat_inputs_differ", 409)
    return j


def compare_repeat(case: CaseFile, who: str, rid: str, result: dict) -> dict:
    r = run_row(case, rid)
    rows = [[m["kind"], m["a"], m["b"], m["view"], canonical(m["detail"])] for m in result["matches"]]
    same = result_hash(result["summary"], rows) == r["result_hash"]
    out = {"run": rid, "same": same, "same_engine": result["engine"]["code_sha256"] == r["engine"]["code_sha256"]}
    with case.change() as c:
        c.log(actor(who), "run_repeated", {**out, "engine": result["engine"]})
    return out


# -------------------------------------------------------------------------- review

def decisions(case: CaseFile) -> dict:
    """{(a, b): latest decision} over the whole investigation."""
    out = {}
    for r in case.all("SELECT * FROM decisions ORDER BY seq"):
        out[(r["a"], r["b"])] = dict(r)
    return out


class Identity:
    """Which records are one and the same, by the reviewers' supported matches only, and what
    follows from that for pairs nobody decided directly."""

    def __init__(self, dec: dict):
        self.parent: dict = {}
        self.dec = dec
        self.links: dict = {}
        for (a, b), d in dec.items():
            if d["verdict"] == "supported":
                self.join(a, b)
                self.links.setdefault(a, []).append(b)
                self.links.setdefault(b, []).append(a)
        self.between: dict = {}                 # two groups a reviewer kept apart, or could not settle
        for (a, b), d in dec.items():
            if d["verdict"] in ("rejected", "inconclusive"):
                k = self.key(a, b)
                if k[0] != k[1] and self.between.get(k, ("",))[0] != "rejected":
                    self.between[k] = (d["verdict"], a, b)

    def join(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            lo, hi = sorted((ra, rb), key=_order)
            self.parent[hi] = lo

    def find(self, x: str) -> str:
        while self.parent.get(x, x) != x:
            x = self.parent[x]
        return x

    def key(self, a: str, b: str) -> tuple:
        return tuple(sorted((self.find(a), self.find(b))))

    def same(self, a, b) -> bool:
        return self.find(a) == self.find(b)

    def follows(self, a: str, b: str) -> str | None:
        """The verdict an undecided pair already has through other decisions: X is Y and Y is Z, so X
        is Z; X is Y and Y is not Z, so X is not Z."""
        if self.same(a, b):
            return "supported"
        got = self.between.get(self.key(a, b))
        return got[0] if got else None

    def path(self, a: str, b: str) -> list:
        """The supported decisions that lead from one record to the other."""
        back, queue = {a: None}, [a]
        for x in queue:
            if x == b:
                break
            for y in self.links.get(x, []):
                if y not in back:
                    back[y] = x
                    queue.append(y)
        out, x = [], b
        while back.get(x) is not None:
            out.append((back[x], x))
            x = back[x]
        return [(p, q) if (p, q) in self.dec else (q, p) for p, q in reversed(out)]

    def because(self, a: str, b: str) -> list:
        """The decisions `follows` rests on, in order."""
        v = self.follows(a, b)
        if v == "supported":
            return self.path(a, b)
        if v is None:
            return []
        _, x, y = self.between[self.key(a, b)]
        if not self.same(a, x):
            a, b = b, a
        return [*self.path(a, x), (x, y), *self.path(y, b)]

    def groups(self) -> dict:
        out: dict = {}
        for (a, b), d in self.dec.items():
            if d["verdict"] == "supported":
                for x in (a, b):
                    out.setdefault(self.find(x), set()).add(x)
        return {k: sorted(v, key=_order) for k, v in sorted(out.items(), key=lambda t: _order(t[0]))}

    def clashes(self) -> list:
        """Pairs rejected by a reviewer whose records other supported matches join."""
        return [(a, b) for (a, b), d in self.dec.items() if d["verdict"] == "rejected" and self.same(a, b)]


def _order(rid: str):
    s, _, r = rid.partition("-")
    num = "".join(c for c in r if c.isdigit())
    return int(s[1:] or 0), r[:1] == "C", int(num or 0), rid


def _brief(case, rid: str) -> dict:
    r = record(case, rid)
    f = r["fields"]
    return {"id": r["id"], "source": r["source"], "kind": r["kind"], "name": r["name"], "dob": f.get("dob"), "country": f.get("country")}


def standings(case: CaseFile, run: dict, cols: str = "id, kind, a, b, p, view, run_id") -> tuple:
    """Where each match of a run stands: the one place that says so, for every screen, count and file.
    A match is `decided` by a reviewer; or it follows from other decisions (`follow`); or it asks the
    same question as a match above it that still waits, and is settled with it (`behind`); or it is
    `weak`, which nobody has to decide; or else it is `open`: it waits for a decision of its own.
    With the latest run come the matches decided on an earlier run that it no longer finds.
    Returns the rows, the decisions and what they join."""
    dec = decisions(case)
    who = Identity(dec)
    rows = [dict(m) for m in case.all(f"SELECT {cols} FROM matches WHERE run_id=? ORDER BY p DESC, n", run["id"])]
    if run["id"] == run_row(case)["id"]:
        here = {(m["a"], m["b"]) for m in rows}
        rows += [dict(case.one(f"SELECT {cols} FROM matches WHERE id=?", d["match_id"])) for k, d in dec.items() if k not in here and d["verdict"] != "candidate"]
    clash, lead = set(who.clashes()), {}
    for m in sorted(rows, key=lambda m: m["view"] == "weak"):         # the strongest first, and never a weak one before another
        pair = (m["a"], m["b"])
        m["verdict"] = dec[pair]["verdict"] if pair in dec else "candidate"
        m["clash"] = pair in clash
        m["follows"] = m["behind"] = None
        if m["verdict"] != "candidate":
            m["state"] = "decided"
        elif follows := who.follows(*pair):
            m["state"], m["follows"] = "follow", follows
        elif (first := lead.setdefault(who.key(*pair), m["id"])) != m["id"]:
            m["state"], m["behind"] = "behind", first
        else:
            m["state"] = "weak" if m["view"] == "weak" else "open"
    return rows, dec, who


def matches(case: CaseFile, run_id: str | None = None, want: dict | None = None) -> dict:
    """The matches of a run with their current standing. want: view, verdict, kind, source, text, start, count.
    `counts` is about the whole run. `facets` says, for each choice of a filter, how many matches it would list beside the other filters."""
    want = want or {}
    run = run_row(case, run_id)
    if not run:
        return {"run": None, "total": 0, "items": [], "counts": {}, "facets": {}}
    rows = standings(case, run)[0]
    q = " ".join(str(want.get("text") or "").lower().split())
    names = {r["id"]: (r["name"], r["source_id"]) for r in case.all("SELECT id, name, source_id FROM records")}

    def empty():
        return {"verdict": dict.fromkeys(VERDICTS, 0), "view": {"strong": 0, "unclear": 0, "weak": 0}, "kind": {"person": 0, "entity": 0}}
    counts, facets, items = {**empty(), "to_review": 0, "follow": 0}, empty(), []
    for r in rows:
        own = r["state"] not in ("follow", "behind")            # decided, or waiting for a decision of its own
        if own:
            counts["verdict"][r["verdict"]] += 1
        else:
            counts["follow"] += 1
        counts["view"][r["view"]] += 1
        counts["kind"][r["kind"]] += 1
        counts["to_review"] += r["state"] == "open"
        (na, sa), (nb, sb) = names[r["a"]], names[r["b"]]
        if want.get("source") and want["source"] not in (sa, sb):
            continue
        if q and q not in f"{na} {nb} {r['a']} {r['b']} {r['id']}".lower():
            continue
        fits = {"verdict": not want.get("verdict") or (own and r["verdict"] == want["verdict"]),
                "view": not want.get("view") or r["view"] in str(want["view"]).split(","),
                "kind": not want.get("kind") or r["kind"] == want["kind"]}
        for k in facets:
            if all(v for f, v in fits.items() if f != k) and (own or k != "verdict"):
                facets[k][r[k]] += 1
        if all(fits.values()):
            items.append({k: r[k] for k in ("id", "kind", "a", "b", "p", "view", "verdict", "follows", "behind", "clash")})
    start, count = max(0, int(want.get("start") or 0)), min(200, max(1, int(want.get("count") or 50)))
    page = items[start:start + count]
    for m in page:
        m["records"] = [_brief(case, m["a"]), _brief(case, m["b"])]
    return {"run": run["id"], "current": run_is_current(case, run), "total": len(items), "start": start, "items": page,
            "order": [m["id"] for m in items[:5000]], "counts": counts, "facets": facets}


def match(case: CaseFile, mid: str) -> dict:
    """One match with everything behind it."""
    m = case.one("SELECT * FROM matches WHERE id=?", mid)
    if not m:
        raise AppError("not_found", 404)
    run = run_row(case, m["run_id"])
    kind = run["summary"]["kinds"][m["kind"]]
    dec = decisions(case)
    who = Identity(dec)
    now_ = dec.get((m["a"], m["b"]))
    recs = [record(case, m["a"]), record(case, m["b"])]
    srcs = {s["id"]: s for s in (source(case, x["source"]) for x in recs)}
    d = json.loads(m["detail"])
    return {
        "id": m["id"], "kind": m["kind"], "p": m["p"], "view": m["view"], "verdict": now_["verdict"] if now_ else "candidate",
        "follows": None if now_ and now_["verdict"] != "candidate" else who.follows(m["a"], m["b"]),
        "behind": next((x["behind"] for x in standings(case, run)[0] if x["id"] == mid), None),
        "because": [] if now_ and now_["verdict"] != "candidate" else [
            {**{k: dec[p][k] for k in ("a", "b", "verdict", "reason", "actor", "at", "match_id", "seq")}} for p in who.because(m["a"], m["b"])],
        "clash": (m["a"], m["b"]) in who.clashes(),
        "records": recs, "sources": srcs, "detail": d,
        "run": {k: run[k] for k in ("id", "at", "actor", "settings", "engine", "input_hash", "result_hash")},
        "threshold": kind["threshold"], "config": kind["config"], "once": {s: kind["once"].get(s) for s in srcs},
        "decisions": decisions_on(case, m["a"], m["b"]),
    }


def decisions_on(case: CaseFile, a: str, b: str) -> list:
    """Every decision on one pair, newest first, with the rule when it was made together with others."""
    out = []
    for r in case.all("SELECT * FROM decisions WHERE a=? AND b=? ORDER BY seq DESC", a, b):
        data = json.loads(case.value("SELECT data FROM events WHERE seq=?", r["seq"]))
        out.append({**dict(r), "together": data.get("together")})
    return out


def decide(case: CaseFile, who: str, mid: str, verdict: str, reason: str, seen: int | None = None) -> dict:
    who, reason = actor(who), text(reason, 3000)
    if verdict not in VERDICTS:
        raise AppError("verdict_bad", 422)
    if len(reason) < 3:
        raise AppError("reason_needed", 422)
    m = case.one("SELECT * FROM matches WHERE id=?", mid)
    if not m:
        raise AppError("not_found", 404)
    with case.change() as c:
        last = c.run("SELECT seq, verdict FROM decisions WHERE a=? AND b=? ORDER BY seq DESC LIMIT 1", m["a"], m["b"]).fetchone()
        prev = last["seq"] if last else None
        if (seen or None) != prev:
            raise AppError("decision_changed", 409)
        if verdict == "candidate" and (not last or last["verdict"] == "candidate"):
            raise AppError("verdict_bad", 422)
        seq, at = c.log(who, "decision", {"a": m["a"], "b": m["b"], "verdict": verdict, "reason": reason, "run": m["run_id"],
                                          "match": mid, "replaces": prev})
        c.run("INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?)", seq, m["a"], m["b"], verdict, reason, who, at, m["run_id"], mid, prev)
    return match(case, mid)


# Matches plain enough to decide in one go. The person still sees the list, takes out what
# they doubt and gives the reason; each match gets a decision of its own in the history.
RULES = {
    "same_number": lambda lv: lv["ids"] == "agree" and lv["name"] in ("exact", "strong") and lv["dob"] != "conflict" and lv["country"] != "disagree",
    "same_details": lambda lv: lv["name"] in ("exact", "strong") and lv["dob"] == "exact" and lv["ids"] != "conflict" and lv["country"] != "disagree",
}


def together(case: CaseFile, run_id: str | None = None) -> dict:
    """Undecided matches with strong evidence that share a number and a name, or a name and a full
    date. Only as many as are needed: a match that follows from the others is left out, and so is
    one that would join two records a reviewer has kept apart."""
    run = run_row(case, run_id)
    out = []
    if not run:
        return {"run": None, "groups": out}
    dec = decisions(case)
    names = {r["id"]: r["name"] for r in case.all("SELECT id, name FROM records")}
    full = {r["id"] for r in case.all("SELECT id, fields FROM records") if mapping.iso_date(json.loads(r["fields"]).get("dob"))}
    rows = case.all("SELECT id, kind, a, b, p, detail FROM matches WHERE run_id=? AND view='strong' ORDER BY p DESC, n", run["id"])
    who = Identity(dec)
    apart = [k for k, d in dec.items() if d["verdict"] == "rejected"]
    for rule, fits in RULES.items():
        for kind in matching.KINDS:
            items = []
            for r in rows:
                pair = (r["a"], r["b"])
                if r["kind"] != kind or (pair in dec and dec[pair]["verdict"] != "candidate") or who.same(*pair):
                    continue
                if not fits({x[0]: x[1] for x in json.loads(r["detail"])["steps"]}) or (rule == "same_details" and not full.issuperset(pair)):
                    continue
                if who.follows(*pair):                  # a reviewer kept these two groups apart, or left them open
                    continue
                before = dict(who.parent)
                who.join(*pair)
                if any(who.same(*k) for k in apart):
                    who.parent = before
                    continue
                items.append({"id": r["id"], "p": r["p"], "a": {"id": r["a"], "name": names[r["a"]]}, "b": {"id": r["b"], "name": names[r["b"]]}})
            if len(items) > 1:
                out.append({"rule": rule, "kind": kind, "items": items})
    return {"run": run["id"], "groups": out}


def decide_together(case: CaseFile, who: str, rule: str, kind: str, ids: list, reason: str) -> int:
    who, reason = actor(who), text(reason, 3000)
    if len(reason) < 3:
        raise AppError("reason_needed", 422)
    offered = {x["id"]: x for g in together(case)["groups"] if g["rule"] == rule and g["kind"] == kind for x in g["items"]}
    if not isinstance(ids, list) or not ids:
        raise AppError("request_bad")
    if not set(ids) <= set(offered):
        raise AppError("decision_changed", 409)         # something was decided meanwhile
    ids = sorted(set(ids), key=lambda i: list(offered).index(i))
    run = run_row(case)["id"]
    with case.change() as c:
        at = now()
        for mid in ids:
            a, b = offered[mid]["a"]["id"], offered[mid]["b"]["id"]
            last = c.run("SELECT seq FROM decisions WHERE a=? AND b=? ORDER BY seq DESC LIMIT 1", a, b).fetchone()
            prev = last["seq"] if last else None
            seq, _ = c.log(who, "decision", {"a": a, "b": b, "verdict": "supported", "reason": reason, "run": run, "match": mid,
                                             "replaces": prev, "together": {"rule": rule, "n": len(ids)}}, at)
            c.run("INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?)", seq, a, b, "supported", reason, who, at, run, mid, prev)
    return len(ids)


# ------------------------------------------------------------------- checking a match

@lru_cache(maxsize=4)
def _reread(path, sid, sha, case_ref):
    case = case_ref()
    s = source(case, sid)
    data = case.value("SELECT content FROM files WHERE sha256=?", sha)
    got = read_source(s["format"], data, s["reading"], s["mapping"], sid)
    return sha256(data), {r["id"]: r for r in got["records"]}


def check_match(case: CaseFile, mid: str) -> dict:
    """Follow a match back to its files: is each file unchanged, and does reading it again
    give the same record? Is the arithmetic right, and is every decision in the history?"""
    import math
    import weakref
    m = match(case, mid)
    steps = []
    for r in m["records"]:
        s = m["sources"][r["source"]]
        sha, again = _reread(case.path, s["id"], s["file_sha"], weakref.ref(case))
        steps.append({"what": "file", "ok": sha == s["file_sha"], "record": r["id"], "file": s["file_name"], "sha256": s["file_sha"]})
        x = again.get(r["id"])
        ok = bool(x) and canonical([x["name"], x["kind"], x["fields"], x["raw"], x["where"]]) == canonical([r["name"], r["kind"], r["fields"], r["raw"], r["where"]])
        steps.append({"what": "row", "ok": ok, "record": r["id"], "where": r["where"][0]})
    total = sum(x[2] for x in m["detail"]["steps"])
    p = 1 / (1 + math.exp(-total))
    steps.append({"what": "sum", "ok": abs(p - m["p"]) < 1e-5, "p": m["p"]})
    v = case.verify()
    steps.append({"what": "history", "ok": v["ok"], "entries": v["entries"], "head": v["head"]})
    return {"ok": all(s["ok"] for s in steps), "steps": steps}


def evidence_of(case: CaseFile, mid: str) -> dict:
    """One match with its records, settings and decisions, and the result of following it back to its files."""
    m, head = match(case, mid), case.head()
    return {"what": "sigil-due-diligence/match-evidence", "format": 1, "app": __version__, "made": now(), "case": case.meta("case"),
            "history": head, "note": "The estimate is not proof of identity. The decision is about identity only, not about ownership.",
            "match": m, "check": check_match(case, mid)}


def exported(case: CaseFile, who: str, what: str, body: bytes, **more) -> None:
    """Every file that leaves the investigation is written in its history, with the file's fingerprint."""
    with case.change() as c:
        c.log(actor(who), "exported", {"what": what, "sha256": sha256(body), "size": len(body), **more})


def history(case: CaseFile, start: int = 0, count: int = 100) -> dict:
    rows = case.all("SELECT * FROM events ORDER BY seq DESC LIMIT ? OFFSET ?", min(500, count), max(0, start))
    return {"total": case.head()["entries"], "items": [{**{k: r[k] for k in ("seq", "at", "actor", "type", "prev", "hash")},
                                                        "data": json.loads(r["data"])} for r in rows]}


def records(case: CaseFile, want: dict) -> dict:
    where, args = ["1=1"], []
    for k, col in (("source", "source_id"), ("kind", "kind")):
        if want.get(k):
            where.append(f"{col}=?")
            args.append(want[k])
    if want.get("text"):
        where.append("instr(lower(name || ' ' || id || ' ' || fields), ?) > 0")
        args.append(" ".join(str(want["text"]).lower().split())[:100])
    try:
        start, count = max(0, int(want.get("start") or 0)), min(200, max(1, int(want.get("count") or 50)))
    except ValueError:
        raise AppError("request_bad") from None
    sql = " AND ".join(where)
    total = case.value(f"SELECT COUNT(*) FROM records WHERE {sql}", *args)
    rows = case.all(f"SELECT id FROM records WHERE {sql} ORDER BY source_id, n LIMIT ? OFFSET ?", *args, count, start)
    return {"total": total, "start": start, "items": [{k: v for k, v in record(case, r["id"]).items() if k != "raw"} for r in rows]}
