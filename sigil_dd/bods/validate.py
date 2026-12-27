# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Check a data set against the standard: its JSON schema, then the written rules that a
schema cannot express. Each problem says which statement, where in it, and what is wrong.

level "error":   breaks the schema or a rule the standard words with MUST
level "warning": allowed, but the person should know"""
from __future__ import annotations

import os
from functools import lru_cache

from .jsonschema_lite import load

SUPPORTED = "0.4"
_DIR = os.path.join(os.path.dirname(__file__), "schema")
_FILES = ("statement.json", "components.json", "entity-record.json", "person-record.json", "relationship-record.json")


@lru_cache(maxsize=1)
def schemas():
    return load([os.path.join(_DIR, f) for f in _FILES])


def version_of(items: list) -> str | None:
    """The version the data says it uses; None when it does not say."""
    seen = {}
    for x in items:
        v = (x.get("publicationDetails") or {}).get("bodsVersion") if isinstance(x, dict) and isinstance(x.get("publicationDetails"), dict) else None
        if isinstance(v, str):
            seen[v] = seen.get(v, 0) + 1
    if seen:
        return max(seen, key=seen.get)
    if any(isinstance(x, dict) and ("statementType" in x or "statementID" in x) for x in items[:50]):
        return "0.3 or earlier"
    return None


def _pointer(path: tuple) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in path)


def schema_problems(items: list) -> list:
    s = schemas()
    st = s.docs["urn:statement"]["$defs"]["Statement"]
    out = []
    for i, x in enumerate(items):
        seen = set()
        for path, keyword, detail in s.errors(x, st, "urn:statement"):
            key = (path, keyword, str(detail))
            if key in seen:                  # the same fault found through two parts of the schema
                continue
            seen.add(key)
            out.append({"level": "error", "code": "schema_" + keyword, "n": i + 1, "statement": _sid(x), "at": _pointer(path), "detail": detail})
    return out


def _sid(x):
    v = x.get("statementId") if isinstance(x, dict) else None
    return v if isinstance(v, str) else None


def rule_problems(items: list) -> list:
    out = []

    def add(level, code, i, at="", detail=None):
        out.append({"level": level, "code": code, "n": i + 1, "statement": _sid(items[i]), "at": at, "detail": detail})

    seen_ids, first_of, closed, last_status = {}, {}, {}, {}
    major = set()
    for i, x in enumerate(items):
        if not isinstance(x, dict):
            continue
        sid = _sid(x)
        if sid:
            if sid in seen_ids:
                add("error", "rule_statement_repeated", i, "/statementId", seen_ids[sid] + 1)
            seen_ids.setdefault(sid, i)
        rid, rtype = x.get("recordId"), x.get("recordType")
        d = x.get("recordDetails") if isinstance(x.get("recordDetails"), dict) else {}
        pub = x.get("publicationDetails") if isinstance(x.get("publicationDetails"), dict) else {}
        if isinstance(pub.get("bodsVersion"), str):
            major.add(pub["bodsVersion"].split(".")[0])
        if not isinstance(rid, str):
            continue
        key = rid
        if key in first_of and items[first_of[key]].get("recordType") != rtype:
            add("error", "rule_record_two_types", i, "/recordId", rid)
        status = x.get("recordStatus")
        if key in closed:
            add("error", "rule_after_closed", i, "/recordStatus", rid)
        if status == "new" and key in first_of:
            add("error", "rule_new_twice", i, "/recordStatus", rid)
        if status in ("updated", "closed") and key not in first_of:
            add("warning", "rule_history_missing", i, "/recordStatus", rid)
        if status == "closed":
            closed[key] = i
        if rtype == "relationship":
            for side in ("subject", "interestedParty"):
                v = d.get(side)
                if isinstance(v, str):
                    at = first_of.get(v)
                    if at is None:
                        later = any(isinstance(y, dict) and y.get("recordId") == v for y in items[i + 1:])
                        add("error", "rule_reference_later" if later else "rule_reference_missing", i, "/recordDetails/" + side, v)
                    elif side == "subject" and items[at].get("recordType") != "entity":
                        add("error", "rule_subject_not_entity", i, "/recordDetails/subject", v)
            parts = d.get("componentRecords")
            for c in parts if isinstance(parts, list) else []:
                if isinstance(c, str) and c not in first_of:
                    add("error", "rule_component_missing", i, "/recordDetails/componentRecords", c)
            party = d.get("interestedParty")
            kind = items[first_of[party]].get("recordType") if isinstance(party, str) and party in first_of else None
            for j, it in enumerate(d.get("interests") if isinstance(d.get("interests"), list) else []):
                if not isinstance(it, dict):
                    continue
                at = f"/recordDetails/interests/{j}"
                if it.get("beneficialOwnershipOrControl") is True and kind == "entity":
                    add("error", "rule_entity_as_beneficial_owner", i, at + "/beneficialOwnershipOrControl", party)
                a, b = it.get("startDate"), it.get("endDate")
                if isinstance(a, str) and isinstance(b, str) and b < a:
                    add("warning", "rule_dates_reversed", i, at + "/endDate", f"{a} > {b}")
                sh = it.get("share")
                if isinstance(sh, dict):
                    lo = sh.get("minimum", sh.get("exclusiveMinimum"))
                    hi = sh.get("maximum", sh.get("exclusiveMaximum"))
                    if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and lo > hi:
                        add("warning", "rule_share_range", i, at + "/share", f"{lo} > {hi}")
        first_of.setdefault(key, i)
    if len(major) > 1:
        out.append({"level": "error", "code": "rule_mixed_versions", "n": None, "statement": None, "at": "", "detail": ", ".join(sorted(major))})
    subjects = {x.get("declarationSubject") for x in items if isinstance(x, dict) and isinstance(x.get("declarationSubject"), str)}
    for s in sorted(subjects - set(first_of)):
        out.append({"level": "warning", "code": "rule_declaration_subject_missing", "n": None, "statement": None, "at": "/declarationSubject", "detail": s})
    return out


def validate(items: list) -> dict:
    problems = schema_problems(items) + rule_problems(items)
    counts = {"error": 0, "warning": 0}
    for p in problems:
        counts[p["level"]] += 1
    return {"version": version_of(items), "statements": len(items), "errors": counts["error"], "warnings": counts["warning"],
            "problems": problems}
