# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""What leaves an investigation: the report (report.py), the evidence file, the list of
decisions and the ownership data. All four start from the same gathering, so they agree."""
from __future__ import annotations

import csv
import io
import json
import math
import zipfile

from . import __version__, casework, ownership, readers
from .bods import writer
from .util import AppError, canonical, now, sha256
from .words import Words

NOTE = {"en": "An estimate is not proof of identity. A decision says whether two records are the same person or company. It says nothing about who owns what.",
        "fr": "Une estimation n’est pas une preuve d’identité. Une décision dit si deux fiches sont la même personne ou société. Elle ne dit rien sur qui détient quoi."}


def reread(case, wanted: dict | None = None) -> dict:
    """Read every source file again and compare it with what the investigation holds.
    wanted: {source: record ids}. Gives {record or source id: what is wrong}."""
    wrong = {}
    for s in casework.sources(case):
        if wanted is not None and s["id"] not in wanted:
            continue
        data = case.value("SELECT content FROM files WHERE sha256=?", s["file_sha"])
        if not isinstance(data, bytes) or sha256(data) != s["file_sha"]:
            wrong[s["id"]] = "file"
            continue
        try:
            again = {r["id"]: r for r in casework.read_source(s["format"], data, s["reading"], s["mapping"], s["id"])["records"]}
        except AppError:
            wrong[s["id"]] = "file"
            continue
        for r in case.all("SELECT * FROM records WHERE source_id=? ORDER BY n", s["id"]):
            if wanted is not None and r["id"] not in wanted[s["id"]]:
                continue
            x = again.get(r["id"])
            if not x or [x["kind"], x["name"], canonical(x["where"]), canonical(x["fields"]), canonical(x["raw"])] != [r["kind"], r["name"], r["locator"], r["fields"], r["raw"]]:
                wrong[r["id"]] = "row"
    return wrong


def gather(case, weak: bool = False) -> dict:
    """Every match to show, with its records, evidence, run and decisions, each one checked back to its files."""
    run = casework.run_row(case)
    rows, dec, who = casework.standings(case, run, "*") if run else ([], {}, casework.Identity({}))
    items, left = [], 0
    for m in rows:
        pair, state = (m["a"], m["b"]), m["state"]
        if m["view"] == "weak" and state != "decided" and not weak:
            left += 1
            continue
        history = casework.decisions_on(case, *pair) if pair in dec else []
        items.append({"id": m["id"], "run": m["run_id"], "kind": m["kind"], "a": m["a"], "b": m["b"], "p": m["p"], "view": m["view"], "detail": json.loads(m["detail"]),
                      "standing": m["verdict"], "follows": m["follows"], "behind": m["behind"], "clash": m["clash"], "decisions": history,
                      "because": [{k: dec[x][k] for k in ("a", "b", "verdict", "match_id", "seq")} for x in who.because(*pair)] if m["follows"] else [],
                      "group": state if state != "decided" else "together" if history[0]["together"] and not m["clash"] else "single"})
    ids = {x for i in items for x in (i["a"], i["b"])} | {x for g in who.groups().values() for x in g}
    records = {x: casework.record(case, x) for x in sorted(ids, key=casework._order)}
    wanted: dict = {}
    for r in records.values():
        wanted.setdefault(r["source"], set()).add(r["id"])
    wrong = reread(case, wanted)
    for i in items:
        bad = [{"record": x, "what": wrong.get(x) or wrong.get(records[x]["source"])} for x in (i["a"], i["b"]) if x in wrong or records[x]["source"] in wrong]
        if abs(1 / (1 + math.exp(-sum(s[2] for s in i["detail"]["steps"]))) - i["p"]) > 1e-5:
            bad.append({"record": None, "what": "sum"})
        i["problems"] = bad
    history = case.verify()
    runs = {r: casework.run_row(case, r) for r in dict.fromkeys(([run["id"]] if run else []) + [i["run"] for i in items])}
    return {"case": case.meta("case"), "sources": casework.sources(case), "run": run, "runs": runs, "current": casework.run_is_current(case, run) if run else None,
            "items": items, "weak_left": left, "records": records, "groups": who.groups(), "history": history,
            "ok": history["ok"] and not any(i["problems"] for i in items), "head": case.head()}


# ------------------------------------------------------------------- evidence file

def evidence(case, who: str, want: dict) -> bytes:
    """Everything the report rests on, for another program or another investigator."""
    g = gather(case, want.get("matches") == "all")
    v = ownership.view(case, want.get("focus"), want.get("day"), want.get("positions", False)) if g["sources"] else None
    if v:
        v.pop("picture")
    events = [{**{k: r[k] for k in ("seq", "at", "actor", "type", "prev", "hash")}, "data": json.loads(r["data"])} for r in case.all("SELECT * FROM events ORDER BY seq")]
    out = {"what": "sigil-due-diligence/evidence", "format": 1, "app": __version__, "made": now(), "made_by": who, "note": NOTE["en"],
           "case": g["case"], "history": g["head"], "check": {"ok": g["ok"], "history": g["history"], "matches": len(g["items"]), "to_review": sum(i["group"] == "open" for i in g["items"]), "not_listed_weak": g["weak_left"]},
           "sources": g["sources"], "runs": list(g["runs"].values()), "records": g["records"], "matches": g["items"], "joined": g["groups"],
           "ownership": v, "checks": ownership.checks(case, want.get("day")) if g["sources"] else None, "events": events}
    return json.dumps(out, ensure_ascii=False, indent=1).encode("utf-8")


# --------------------------------------------------------------- list of decisions

def safe(v) -> str:
    """A cell a spreadsheet shows as text. One that begins like a formula gets a leading quote mark."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r", "\n") else s


def decisions_csv(case, want: dict) -> bytes:
    """One row for each match, ready for a spreadsheet: French Excel expects semicolons and decimal commas."""
    w = Words(want.get("lang"))
    g = gather(case, want.get("matches") == "all")
    names = {s["id"]: s for s in g["sources"]}
    out = io.StringIO()
    c = csv.writer(out, delimiter=";" if w.lang == "fr" else ",", lineterminator="\r\n")
    cols = ("match", "kind", "a", "a_name", "a_source", "a_place", "b", "b_name", "b_source", "b_place", "estimate", "evidence", "standing", "reason", "by", "at", "entry",
            "together", "follows", "checked")
    c.writerow([w.t("csv." + k) for k in cols])
    for i in g["items"]:
        d = i["decisions"][0] if i["decisions"] else {}
        side = []
        for x in (i["a"], i["b"]):
            r = g["records"][x]
            side += [x, r["name"], names[r["source"]]["about"]["name"], w.places(r["where"])]
        p = f"{min(max(i['p'], 0.0001), 0.9999):.4f}"
        c.writerow([safe(v) for v in (i["id"], w.t("kind." + i["kind"]), *side, p.replace(".", ",") if w.lang == "fr" else p, w.t("view." + i["view"]),
                                      w.t("verdict." + ("behind" if i["behind"] else i["follows"] or i["standing"])), d.get("reason"), d.get("actor"), d.get("at"), d.get("seq"),
                                      w.t("src.yes_short") if d.get("together") else "", i["behind"] or " ".join(x["match_id"] for x in i["because"]), w.t("csv.ok" if not i["problems"] else "csv.not_ok"))])
    return b"\xef\xbb\xbf" + out.getvalue().encode("utf-8")


# ----------------------------------------------------------------- ownership data

def statements(case, sid: str, lang: str = "en", g: dict | None = None) -> list:
    """One source as ownership statements, with the supported matches added as annotations."""
    w = Words(lang)
    g = g or gather(case)
    s = casework.source(case, sid)
    recs = {r["id"]: casework.record(case, r["id"]) for r in case.all("SELECT id FROM records WHERE source_id=? ORDER BY n", sid)}
    if s["format"] == "bods":
        items = readers.read_json(case.value("SELECT content FROM files WHERE sha256=?", s["file_sha"]))
        at = {r["id"]: r["where"][0]["item"] for r in recs.values()}
    else:
        rel = [{"id": r["id"], "subject": r["subject"], "party": r["party"], "where": json.loads(r["locator"]), **json.loads(r["detail"])}
               for r in case.all("SELECT * FROM relations WHERE source_id=? ORDER BY n", sid)]
        items = writer.convert(list(recs.values()), rel, {"file_sha": s["file_sha"], "file_name": s["file_name"], "name": s["about"]["name"],
                                                          "retrieved": s["about"].get("retrieved"), "imported": s["at"]})
        at = {st["recordId"]: n for n, st in enumerate(items, 1)}
    names = {x["id"]: x["about"]["name"] for x in g["sources"]}
    links = []
    for i in g["items"]:
        if i["standing"] != "supported":
            continue
        d = i["decisions"][0]
        for x, y in ((i["a"], i["b"]), (i["b"], i["a"])):
            if x in at:
                o = g["records"][y]
                links.append({"item": at[x], "date": d["at"][:10], "reviewer": d["actor"],
                              "text": w.t("bods.same_" + i["kind"], who=d["actor"], record=y, name=o["name"], source=names[o["source"]], place=w.place(o["where"][0]), reason=d["reason"]),
                              "data": {"match": i["id"], "record": x, "other": y, "otherSourceSha256": casework.source(case, o["source"])["file_sha"], "estimate": i["p"],
                                       "verdict": "supported", "at": d["at"], "historyEntry": d["seq"]}})
    return writer.annotate(items, links)


def ownership_zip(case, want: dict) -> bytes:
    """Every source in use as ownership statements, one file each, and a short explanation."""
    w = Words(want.get("lang"))
    g = gather(case)
    used = [s for s in g["sources"] if not s["set_aside"]]
    if not used:
        raise AppError("no_sources", 422)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        lines = [w.t("bods.readme"), ""]
        for s in used:
            name = f"{s['id']}.json"
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), json.dumps(statements(case, s["id"], w.lang, g), ensure_ascii=False, indent=1).encode("utf-8"), zipfile.ZIP_DEFLATED)
            lines.append(f"{name}: {s['about']['name']} ({s['file_name']}). " + w.t("bods.kept" if s["format"] == "bods" else "bods.made"))
        lines += ["", NOTE[w.lang], w.t("bods.no_endorsement"), "", "SIGIL Due Diligence " + __version__]
        z.writestr(zipfile.ZipInfo("README.txt", (2026, 1, 1, 0, 0, 0)), "\r\n".join(lines).encode("utf-8"), zipfile.ZIP_DEFLATED)
    return out.getvalue()
