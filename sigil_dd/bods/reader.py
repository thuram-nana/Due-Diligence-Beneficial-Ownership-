# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""From ownership statements to the app's records and relationships.

A record in the standard is described by a series of statements. The newest one is shown
and matched; the older ones stay in the file and can be read. Statements are never changed.
What a statement says about who is a beneficial owner is carried over as declared."""
from __future__ import annotations

from ..countries import code_of
from ..util import AppError
from .validate import SUPPORTED, validate, version_of


def _dict(v):
    return v if isinstance(v, dict) else {}


def _list(v):
    return v if isinstance(v, list) else []


def _str(v, n=1000):
    return v.strip()[:n] if isinstance(v, str) and v.strip() else None


def _country(v):
    v = _dict(v)
    text, code = _str(v.get("name"), 120), _str(v.get("code"), 10)
    found = code_of(code) or code_of(text)
    return {"text": text or code, "code": found} if text or code else None


def _address(items, first):
    items = [_dict(a) for a in _list(items)]
    items.sort(key=lambda a: 0 if a.get("type") == first else 1)
    for a in items:
        parts = [_str(a.get("address")), _str(a.get("postCode"), 40), (_country(a.get("country")) or {}).get("text")]
        if any(parts[:2]):
            return ", ".join(p.replace("\n", ", ") for p in parts if p)
    return None


def _ids(items):
    out = []
    for i in _list(items):
        i = _dict(i)
        v = _str(str(i["id"])) if i.get("id") not in (None, "") else None
        t = _str(i.get("scheme"), 60) or _str(i.get("schemeName"), 60)
        if v and t:
            out.append({"type": t.lower(), "value": v})
    return out


def _person(d):
    names = [n for n in (_dict(x) for x in _list(d.get("names"))) if _str(n.get("fullName"))]
    names.sort(key=lambda n: 0 if n.get("type") == "legal" else 1 if not n.get("type") else 2)
    full = [_str(n["fullName"], 300) for n in names]
    nat = [c for c in (_country(x) for x in _list(d.get("nationalities"))) if c]
    return full[0] if full else None, {
        "dob": _str(d.get("birthDate"), 20), "died": _str(d.get("deathDate"), 20), "country": nat[0] if nat else None,
        "other_countries": nat[1:], "address": _address(d.get("addresses"), "residence"), "role": None,
        "ids": _ids(d.get("identifiers")), "other_names": [n for n in full[1:] if n != full[0]], "links": [],
        "subtype": _str(d.get("personType"), 40), "unknown": _unknown(d.get("unspecifiedPersonDetails")),
        "political": _str(_dict(d.get("politicalExposure")).get("status"), 20)}


def _entity(d):
    et = _dict(d.get("entityType"))
    return _str(d.get("name"), 300), {
        "dob": _str(d.get("foundingDate"), 20), "died": _str(d.get("dissolutionDate"), 20), "country": _country(d.get("jurisdiction")),
        "address": _address(d.get("addresses"), "registered"), "role": None, "ids": _ids(d.get("identifiers")),
        "other_names": [n for n in (_str(x, 300) for x in _list(d.get("alternateNames"))) if n], "links": [],
        "subtype": _str(et.get("subtype"), 40) or _str(et.get("type"), 40), "unknown": _unknown(d.get("unspecifiedEntityDetails"))}


def _unknown(v):
    v = _dict(v)
    return {"reason": _str(v.get("reason"), 80), "description": _str(v.get("description"), 300)} if v.get("reason") else None


def _interest(i):
    i = _dict(i)
    out = {k: i[k] for k in ("type", "directOrIndirect", "details", "startDate", "endDate") if _str(i.get(k), 300)}
    if isinstance(i.get("beneficialOwnershipOrControl"), bool):
        out["beneficialOwnershipOrControl"] = i["beneficialOwnershipOrControl"]
    share = {k: float(v) for k, v in _dict(i.get("share")).items()
             if k in ("exact", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum") and isinstance(v, (int, float))
             and not isinstance(v, bool) and 0 <= v <= 100}
    if share:
        out["share"] = share
    out.setdefault("type", "unknownInterest")
    return out


def read(items: list, source_id: str) -> dict:
    """{"records", "relations", "statements", "check", "notes"} from a list of statements."""
    v = version_of(items)
    if v is not None and not (v == SUPPORTED or v.startswith(SUPPORTED + ".")):
        raise AppError("bods_version", version=v, supported=SUPPORTED)
    checked = validate(items)
    usable = [(n, x) for n, x in enumerate(items, 1) if isinstance(x, dict) and isinstance(x.get("recordId"), str)
              and x.get("recordType") in ("entity", "person", "relationship") and isinstance(x.get("recordDetails"), dict)]
    if not usable:
        raise AppError("bods_nothing_usable")
    history: dict = {}
    for n, x in usable:
        history.setdefault((x["recordType"], x["recordId"]), []).append((str(x.get("statementDate") or "")[:10], n, x))
    current = {k: max(v, key=lambda t: (t[0], t[1])) for k, v in history.items()}
    ids, records = {}, []
    for (kind, rid), (date, n, x) in current.items():
        if kind == "relationship":
            continue
        name, fields = (_person if kind == "person" else _entity)(x["recordDetails"])
        fields["closed"] = date if x.get("recordStatus") == "closed" else None
        fields["statements"] = len(history[(kind, rid)])
        rec = {"id": f"{source_id}-{len(records) + 1}", "kind": kind, "name": name or "", "fields": fields, "raw": x,
               "where": [{"item": n, "statement": _str(x.get("statementId"), 80), "record": rid[:200]}]}
        ids[rid] = rec
        records.append(rec)
    relations, missing = [], 0
    for (kind, rid), (date, n, x) in current.items():
        if kind != "relationship":
            continue
        d = x["recordDetails"]
        subject, party, unknown = d.get("subject"), d.get("interestedParty"), None
        s, p = (ids.get(subject) if isinstance(subject, str) else None), (ids.get(party) if isinstance(party, str) else None)
        if p is None:
            unknown = _unknown(party) if isinstance(party, dict) else {"reason": "missingRecord", "description": str(party)[:200]}
        if s is None or (p is None and not isinstance(party, dict)):
            missing += 1
        interests = [_interest(i) for i in _list(d.get("interests"))] or [{"type": "unknownInterest"}]
        for i in interests:
            i.setdefault("directOrIndirect", "unknown")
        kinds = {i["directOrIndirect"] for i in interests}
        relations.append({
            "id": f"{source_id}-L{len(relations) + 1}", "subject": s["id"] if s else None, "party": p["id"] if p else None,
            "party_unknown": unknown, "subject_unknown": None if s else (_unknown(subject) if isinstance(subject, dict)
                                                                         else {"reason": "missingRecord", "description": str(subject)[:200]}),
            "where": {"item": n, "statement": _str(x.get("statementId"), 80), "record": rid[:200]}, "interests": interests,
            "directness": kinds.pop() if len(kinds) == 1 else "mixed",
            "component": d.get("isComponent") is True, "components": [c for c in _list(d.get("componentRecords")) if isinstance(c, str)][:200],
            "status": "closed" if x.get("recordStatus") == "closed" else "current", "stated": date or None,
            "statements": len(history[(kind, rid)]), "words": {}})
        if s and p:
            if len(p["fields"]["links"]) < 50 and s["name"]:
                p["fields"]["links"].append(s["name"])
            if len(s["fields"]["links"]) < 50 and p["name"]:
                s["fields"]["links"].append(p["name"])
    chosen = {n for _, n, _ in current.values()}
    statements = [{"n": n, "statement_id": _str(x.get("statementId"), 80) if isinstance(x, dict) else None,
                   "record_key": x.get("recordId") if isinstance(x, dict) and isinstance(x.get("recordId"), str) else None,
                   "record_type": x.get("recordType") if isinstance(x, dict) and isinstance(x.get("recordType"), str) else None,
                   "current": n in chosen, "content": x} for n, x in enumerate(items, 1)]
    notes = []
    if len(items) > len(usable):
        notes.append(["note_statements_unusable", {"n": len(items) - len(usable)}])
    if missing:
        notes.append(["note_reference_missing", {"n": missing}])
    unnamed = sum(not r["name"] for r in records)
    if unnamed:
        notes.append(["note_unnamed", {"n": unnamed}])
    if v is None:
        notes.append(["note_version_unstated", {"version": SUPPORTED}])
    return {"records": records, "relations": relations, "statements": statements, "check": checked, "notes": notes}
