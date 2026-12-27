# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Everything the browser can ask for. One table of routes, used by the local server and by
the page that runs the same code inside the browser."""
from __future__ import annotations

import errno
import json
import re
import sqlite3
from dataclasses import dataclass, field

from . import __version__, casework, example, exports, matching, ownership, readers, report
from .util import AppError
from .workspace import Workspace

JSON = "application/json; charset=utf-8"


@dataclass
class Request:
    method: str
    path: str
    query: dict = field(default_factory=dict)
    body: bytes = b""
    actor: str = ""

    def json(self) -> dict:
        if not self.body:
            return {}
        try:
            v = json.loads(self.body)
        except (ValueError, RecursionError):
            raise AppError("request_bad") from None
        if not isinstance(v, dict):
            raise AppError("request_bad")
        return v


@dataclass
class Response:
    status: int
    body: bytes
    type: str = JSON
    file_name: str | None = None


ROUTES: list = []


def route(method: str, path: str, says: str):
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", path) + "$")

    def add(fn):
        ROUTES.append({"method": method, "path": path, "rx": rx, "fn": fn, "says": says})
        return fn
    return add


class Api:
    def __init__(self, workspace: Workspace, mode: str = "server"):
        self.ws, self.mode = workspace, mode

    def handle(self, rq: Request) -> Response:
        try:
            allowed = False
            for r in ROUTES:
                m = r["rx"].match(rq.path)
                if m:
                    allowed = True
                    if r["method"] == rq.method:
                        self._keep_guide(rq, m.groupdict().get("c"))
                        out = r["fn"](self, rq, **m.groupdict())
                        return out if isinstance(out, Response) else Response(200, _dump(out))
            raise AppError("not_allowed" if allowed else "not_found", 405 if allowed else 404)
        except AppError as e:
            return Response(e.status, _dump({"error": e.code, "params": e.params}))
        except (sqlite3.OperationalError, OSError) as e:            # the change was rolled back: nothing half-written stays
            code = "disk_full" if "full" in str(e) or getattr(e, "errno", None) in (errno.ENOSPC, errno.EDQUOT) else "case_locked" if "locked" in str(e) else None
            if not code:
                raise
            return Response(507 if code == "disk_full" else 409, _dump({"error": code, "params": {}}))


    def _keep_guide(self, rq: Request, cid: str | None) -> None:
        """The guide shows an investigation of its own. It is there to be read: nothing in it can be changed or handed over."""
        if cid in self.ws.aside and (rq.method != "GET" and "/uploads/" not in rq.path or re.search(r"/(file|export/\w+|evidence)$", rq.path)):
            raise AppError("guide_only", 409)


def _dump(v) -> bytes:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _name(rq: Request) -> str:
    return (rq.query.get("name") or "file")[:200]


# --------------------------------------------------------------------------- app

@route("GET", "/api/app", "Version, engine and limits")
def app_info(api, rq):
    return {"version": __version__, "engine": matching.engine_identity(), "mode": api.mode,
            "limits": {"file_mb": readers.MAX_FILE // 1_000_000, "rows": readers.MAX_ROWS, "records": matching.MAX_RECORDS}}


@route("GET", "/api/openapi.json", "This list, as an OpenAPI document")
def openapi(api, rq):
    paths: dict = {}
    for r in ROUTES:
        params = [{"name": p, "in": "path", "required": True, "schema": {"type": "string"}} for p in re.findall(r"\{(\w+)\}", r["path"])]
        paths.setdefault(r["path"], {})[r["method"].lower()] = {"summary": r["says"], "parameters": params, "responses": {"200": {"description": "OK"}}}
    return {"openapi": "3.1.0", "info": {"title": "SIGIL Due Diligence", "version": __version__}, "paths": paths}


# ------------------------------------------------------------------- investigations

@route("GET", "/api/cases", "All investigations")
def cases(api, rq):
    return {"cases": api.ws.list()}


@route("POST", "/api/guide", "The guide's own invented investigation, and the places in it that the guide opens")
def guide(api, rq):
    g = example.guide(api.ws, rq.json().get("lang") or "en")
    return {**g, "row": api.ws.row(g["id"])}


@route("POST", "/api/guide/sample", "An invented file, read as if someone had just chosen it")
def guide_sample(api, rq):
    g, data = example.guide(api.ws, rq.json().get("lang") or "en"), example.open_file(example.SAMPLE)
    return {"upload": api.ws.hold(g["id"], example.SAMPLE, data), "name": example.SAMPLE, "size": len(data), **casework.look(example.SAMPLE, data)}


@route("POST", "/api/cases", "Open an investigation")
def new_case(api, rq):
    return {"id": api.ws.create(rq.actor, rq.json())}


@route("POST", "/api/cases/example", "Open the invented example, with its sources added and the matching run")
def example_case(api, rq):
    return {"id": example.make(api.ws, example.MAKER, rq.json().get("lang") or "en")}


@route("POST", "/api/cases/bring-in", "Add an investigation file made elsewhere")
def bring_in(api, rq):
    return {"id": api.ws.bring_in(rq.body)}


@route("GET", "/api/cases/{c}", "One investigation: its sources, latest run and what needs attention")
def overview(api, rq, c):
    case = api.ws.case(c)
    src, run = casework.sources(case), casework.run_row(case)
    m = casework.matches(case, None, {"count": 1})
    engine = matching.engine_identity()
    return {"id": c, "case": case.meta("case"), "guide": c in api.ws.aside, "sources": src,
            "run": None if not run else {**{k: v for k, v in run.items() if k != "sources"}, "current": m["current"],
                                         "engine_now": None if run["engine"]["code_sha256"] == engine["code_sha256"] else {k: engine[k] for k in ("name", "version", "code_sha256")}},
            "runs": case.value("SELECT COUNT(*) FROM runs"), "counts": m["counts"], "alerts": alerts(case, src, run, m),
            "records": {k: case.value("SELECT COUNT(*) FROM records WHERE kind=?", k) for k in matching.KINDS},
            "relations": case.value("SELECT COUNT(*) FROM relations"),
            "recent": casework.history(case, 0, 8)["items"], "head": case.head()}


def alerts(case, src, run, m) -> list:
    """What the person should look at, most pressing first."""
    out = []
    clash = casework.Identity(casework.decisions(case)).clashes()
    if clash:
        out.append({"code": "alert_clash", "n": len(clash), "go": "matches"})
    if run and not m["current"]:
        out.append({"code": "alert_run_old", "go": "matches"})
    for s in src:
        if s["set_aside"]:
            continue
        for k in matching.KINDS:
            if s["about"].get("once_" + k) == "unknown" and s["stats"]["kinds"][k] > 20:
                out.append({"code": "alert_once_unknown", "source": s["id"], "name": s["about"]["name"], "kind": k, "go": "sources"})
        ck = s["stats"].get("check")
        if ck and ck["errors"]:
            out.append({"code": "alert_standard", "source": s["id"], "name": s["about"]["name"], "n": ck["errors"], "go": "sources"})
    return out


@route("PUT", "/api/cases/{c}", "Change an investigation's title, question or basis")
def edit(api, rq, c):
    return {"case": casework.edit_case(api.ws.case(c), rq.actor, rq.json())}


@route("DELETE", "/api/cases/{c}", "Delete an investigation for good; its title must be sent as confirmation")
def delete(api, rq, c):
    casework.actor(rq.actor)
    api.ws.remove(c, rq.query.get("title") or "")
    return {"deleted": c}


@route("GET", "/api/cases/{c}/file", "The whole investigation as one file")
def case_file(api, rq, c):
    name = _slug(api.ws.case(c)) + ".sdd"
    if rq.query.get("as") == "zip":
        return Response(200, api.ws.copy_out_zip(c, name), "application/zip", name + ".zip")
    return Response(200, api.ws.copy_out(c), "application/octet-stream", name)


def _slug(case) -> str:
    from namevariants import normalize
    return re.sub(r"[^a-z0-9]+", "-", normalize(case.meta("case")["title"])).strip("-")[:60] or "investigation"


# --------------------------------------------------------------------------- sources

@route("POST", "/api/cases/{c}/uploads", "Send a file and see what it holds, without adding it yet")
def upload(api, rq, c):
    seen = casework.look(_name(rq), rq.body)
    return {"upload": api.ws.hold(c, _name(rq), rq.body), "name": _name(rq), "size": len(rq.body), **seen}


@route("POST", "/api/cases/{c}/uploads/{u}/look", "Look again, at another sheet")
def look_again(api, rq, c, u):
    w = api.ws.held(c, u)
    return {"upload": u, "name": w["name"], "size": len(w["data"]), **casework.look(w["name"], w["data"], rq.json().get("sheet"))}


@route("POST", "/api/cases/{c}/uploads/{u}/preview", "What the import would give with this mapping")
def preview(api, rq, c, u):
    w, b = api.ws.held(c, u), rq.json()
    return casework.preview(w["name"], w["data"], {"sheet": b.get("sheet")}, b.get("mapping"))


@route("POST", "/api/cases/{c}/sources", "Add the file as a source")
def add_source(api, rq, c):
    b = rq.json()
    w = api.ws.held(c, b.get("upload"))
    s = casework.add_source(api.ws.case(c), rq.actor, w["name"], w["data"], {"sheet": b.get("sheet")}, b.get("mapping"), b.get("about") or {})
    api.ws.drop(b["upload"])
    return {"source": s}


@route("GET", "/api/cases/{c}/sources/{s}", "One source")
def one_source(api, rq, c, s):
    return {"source": casework.source(api.ws.case(c), s)}


@route("PUT", "/api/cases/{c}/sources/{s}", "Correct what is said about a source, or set it aside")
def describe(api, rq, c, s):
    return {"source": casework.describe_source(api.ws.case(c), rq.actor, s, rq.json())}


@route("GET", "/api/cases/{c}/sources/{s}/file", "The file exactly as it was received")
def source_file(api, rq, c, s):
    case = api.ws.case(c)
    x = casework.source(case, s)
    return Response(200, case.value("SELECT content FROM files WHERE sha256=?", x["file_sha"]), "application/octet-stream", x["file_name"])


@route("GET", "/api/cases/{c}/records", "Records, by source, kind or text")
def record_list(api, rq, c):
    return casework.records(api.ws.case(c), rq.query)


@route("GET", "/api/cases/{c}/records/{r}", "One record as it was read, and as it stood in the file")
def one_record(api, rq, c, r):
    return {"record": casework.record(api.ws.case(c), r)}


# ----------------------------------------------------------------------- matching

@route("POST", "/api/cases/{c}/runs", "Run the matching")
def run(api, rq, c):
    case, who = api.ws.case(c), casework.actor(rq.actor)
    job = casework.job(case, rq.json().get("settings"))
    return api.ws.start(c, job, lambda result: {"run": casework.save_run(case, who, job, result)})


@route("GET", "/api/cases/{c}/runs", "All runs with their settings")
def run_list(api, rq, c):
    return {"runs": casework.runs(api.ws.case(c))}


@route("POST", "/api/cases/{c}/runs/{r}/repeat", "Repeat a run from the stored files and compare")
def repeat(api, rq, c, r):
    case, who = api.ws.case(c), casework.actor(rq.actor)
    return api.ws.start(c, casework.repeat_job(case, r), lambda result: {"repeat": casework.compare_repeat(case, who, r, result)})


@route("GET", "/api/jobs/{j}", "How a running job stands")
def job(api, rq, j):
    return api.ws.job(j)


@route("GET", "/api/cases/{c}/matches", "Matches of a run, with their current standing")
def match_list(api, rq, c):
    try:
        return casework.matches(api.ws.case(c), rq.query.get("run"), rq.query)
    except ValueError:
        raise AppError("request_bad") from None


@route("GET", "/api/cases/{c}/matches/{m}", "One match with its records, evidence, settings and decisions")
def one_match(api, rq, c, m):
    return casework.match(api.ws.case(c), m)


@route("POST", "/api/cases/{c}/matches/{m}/decision", "Record a decision; an earlier one stays in the history")
def decision(api, rq, c, m):
    b = rq.json()
    return casework.decide(api.ws.case(c), rq.actor, m, b.get("verdict"), b.get("reason"), b.get("seen"))


@route("GET", "/api/cases/{c}/together", "Matches plain enough to decide in one go, by rule")
def together(api, rq, c):
    return casework.together(api.ws.case(c))


@route("POST", "/api/cases/{c}/together", "Support the listed matches together; each gets its own decision")
def decide_together(api, rq, c):
    b = rq.json()
    return {"decided": casework.decide_together(api.ws.case(c), rq.actor, b.get("rule"), b.get("kind"), b.get("matches"), b.get("reason"))}


@route("GET", "/api/cases/{c}/matches/{m}/check", "Follow a match back to its files and check every step")
def check(api, rq, c, m):
    return casework.check_match(api.ws.case(c), m)


@route("GET", "/api/cases/{c}/matches/{m}/evidence", "Everything behind one match, as a file")
def match_evidence(api, rq, c, m):
    case, who = api.ws.case(c), casework.actor(rq.actor)
    body = json.dumps(casework.evidence_of(case, m), ensure_ascii=False, indent=2).encode()
    casework.exported(case, who, "match_evidence", body, match=m)
    return Response(200, body, JSON, f"{_slug(case)}-{m}.json")


# ----------------------------------------------------------------------- ownership

def _focus(rq) -> list:
    return [f for f in (rq.query.get("focus") or "").split(",") if f]


@route("GET", "/api/cases/{c}/map", "Who holds what above and below the chosen points, on one day")
def map_(api, rq, c):
    wide = rq.query.get("width") or ""
    return ownership.view(api.ws.case(c), _focus(rq), rq.query.get("day") or None, rq.query.get("positions") == "1", min(int(wide), 2400) if wide.isdigit() and len(wide) < 6 else None)


@route("GET", "/api/cases/{c}/points", "People and companies to start a map from")
def points(api, rq, c):
    return ownership.points(api.ws.case(c), rq.query.get("text") or "")


@route("GET", "/api/cases/{c}/checks", "What does not fit together, with the records it rests on")
def checks(api, rq, c):
    return ownership.checks(api.ws.case(c), rq.query.get("day") or None)


# ------------------------------------------------------------------ report and files

def _want(rq) -> dict:
    q = rq.query
    return {"lang": q.get("lang"), "matches": q.get("matches"), "focus": _focus(rq), "day": q.get("day") or None, "positions": q.get("positions") == "1"}


@route("GET", "/api/cases/{c}/report", "The report, to read on the screen")
def report_view(api, rq, c):
    return Response(200, report.html(api.ws.case(c), rq.actor, _want(rq)), "text/html; charset=utf-8")


@route("GET", "/api/cases/{c}/export/{what}", "A file to keep: report, evidence, decisions or bods. Written in the history with its fingerprint")
def export(api, rq, c, what):
    case, who, want = api.ws.case(c), casework.actor(rq.actor), _want(rq)
    if what == "report":
        body, type_, end = report.html(case, who, want), "text/html; charset=utf-8", f"report-{'fr' if want['lang'] == 'fr' else 'en'}.html"
    elif what == "evidence":
        body, type_, end = exports.evidence(case, who, want), JSON, "evidence.json"
    elif what == "decisions":
        body, type_, end = exports.decisions_csv(case, want), "text/csv; charset=utf-8", "decisions.csv"
    elif what == "bods":
        body, type_, end = exports.ownership_zip(case, want), "application/zip", "ownership-data.zip"
    else:
        raise AppError("not_found", 404)
    casework.exported(case, who, what, body, options={k: v for k, v in want.items() if v})
    return Response(200, body, type_, f"{_slug(case)}-{end}")


# ------------------------------------------------------------------------- history

@route("GET", "/api/cases/{c}/history", "Every change, newest first")
def history(api, rq, c):
    try:
        return casework.history(api.ws.case(c), int(rq.query.get("start") or 0), int(rq.query.get("count") or 100))
    except ValueError:
        raise AppError("request_bad") from None


@route("GET", "/api/cases/{c}/verify", "Check the whole history and every stored file")
def verify(api, rq, c):
    return api.ws.case(c).verify()
