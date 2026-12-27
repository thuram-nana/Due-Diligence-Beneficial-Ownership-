# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Give ownership data back in the standard's own form.

annotate(): the original statements, word for word, with the reviewers' identity decisions
added as annotations. The standard has a kind of annotation for this, "identifying". Taking
our annotations out again gives the original data, and a test checks that.

convert(): records that came from a spreadsheet, written as new statements. Each says which
file and row it came from. Nothing is added that the row did not say."""
from __future__ import annotations

import copy

from ..countries import name_of
from ..util import sha256
from .validate import SUPPORTED

MARK = "sigilIdentityDecision"         # the custom property our annotations carry


def annotate(items: list, links: list) -> list:
    """links: [{"item": n (from 1), "date", "reviewer", "text", "data"}]"""
    out = copy.deepcopy(items)
    for l in links:
        st = out[l["item"] - 1]
        note = {"statementPointerTarget": "", "creationDate": l["date"], "createdBy": {"name": l["reviewer"]},
                "motivation": "identifying", "description": l["text"], MARK: l["data"]}
        notes = st.get("annotations")
        st["annotations"] = (notes if isinstance(notes, list) else []) + [note]
    return out


def strip(items: list) -> list:
    """The data without our annotations."""
    out = copy.deepcopy(items)
    for st in out:
        if isinstance(st, dict) and isinstance(st.get("annotations"), list):
            left = [a for a in st["annotations"] if not (isinstance(a, dict) and MARK in a)]
            if left or len(left) == len(st["annotations"]):
                st["annotations"] = left
            else:
                del st["annotations"]
    return out


def _sid(*parts) -> str:
    return sha256("\n".join(str(p) for p in parts))


def _iso(d):
    return d if isinstance(d, str) and len(d) == 10 else None


def convert(records: list, relations: list, about: dict) -> list:
    """Statements for one spreadsheet source. `about`: file_sha, file_name, name, retrieved."""
    from ..mapping import iso_date
    from ddlink.records import parse_dob
    when = _iso(about.get("retrieved")) or about["imported"][:10]
    by_id = {r["id"]: r for r in records}
    subject_of = {}
    for l in relations:
        subject_of.setdefault(l["party"], l["subject"])

    def base(rid, kind, subject, details, where):
        place = ", ".join(f"{k} {v}" for k, v in where.items())
        return {"statementId": _sid(about["file_sha"], rid), "declarationSubject": subject, "statementDate": when,
                "recordId": rid, "recordType": kind, "recordStatus": "new",
                "source": {"type": ["thirdParty"], "description": f"{about['name']}: {about['file_name']}, {place}"[:500]},
                "recordDetails": details}

    def person(r):
        f = r["fields"]
        y, m, d = parse_dob(f.get("dob"))
        out = {"isComponent": False, "personType": "knownPerson", "names": [{"type": "legal", "fullName": r["name"]}]}
        out["names"] += [{"type": "alternative", "fullName": n} for n in f.get("other_names", [])]
        if y:
            out["birthDate"] = f"{y:04d}" + (f"-{m:02d}" if m else "") + (f"-{d:02d}" if m and d else "")
        _common(out, f, "nationalities", True)
        return out

    def entity(r):
        f = r["fields"]
        out = {"isComponent": False, "entityType": {"type": "registeredEntity" if f.get("ids") else "unknownEntity"}, "name": r["name"]}
        if out["entityType"]["type"] == "unknownEntity":
            out["unspecifiedEntityDetails"] = {"reason": "informationUnknownToPublisher", "description": "The source gives no registration number."}
        if f.get("other_names"):
            out["alternateNames"] = f["other_names"]
        if iso_date(f.get("dob")):
            out["foundingDate"] = iso_date(f["dob"])
        _common(out, f, "jurisdiction", False)
        return out

    def _common(out, f, key, many):
        c = f.get("country")
        if c:
            v = {"name": name_of(c["code"]) if c.get("code") else c["text"], **({"code": c["code"]} if c.get("code") else {})}
            out[key] = [v] if many else v
        if f.get("ids"):
            out["identifiers"] = [{"id": i["value"], "schemeName": i["type"]} for i in f["ids"]]
        if f.get("address"):
            out["addresses"] = [{"type": "residence" if many else "registered", "address": f["address"]}]

    out = []
    for r in records:
        if not r["name"]:
            continue
        subject = r["id"] if r["kind"] == "entity" else subject_of.get(r["id"], r["id"])
        out.append(base(r["id"], r["kind"], subject, (person if r["kind"] == "person" else entity)(r), r["where"][0]))
    for l in relations:
        if l["subject"] not in by_id or l["party"] not in by_id:
            continue
        interests = []
        for i in l["interests"]:
            i = {"directOrIndirect": "unknown", **i}
            if by_id[l["party"]]["kind"] == "entity" and i.get("beneficialOwnershipOrControl"):
                i.pop("beneficialOwnershipOrControl")
                i["details"] = (i.get("details", "") + " (declared as beneficial owner, but it is not a person)").strip()
            interests.append(i)
        out.append(base(l["id"], "relationship", l["subject"],
                        {"isComponent": False, "subject": l["subject"], "interestedParty": l["party"], "interests": interests}, l["where"]))
    return out


def package_note() -> str:
    return SUPPORTED
