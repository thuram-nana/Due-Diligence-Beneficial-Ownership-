# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The ownership data connector.

The tests against the standard's own files need a copy of its repository:
    git clone https://github.com/openownership/data-standard.git
    BODS_REPO=data-standard python -m pytest tests/test_bods.py
They are skipped without it. The comparison with the `jsonschema` library is skipped when
that library is not installed."""
import csv
import glob
import json
import os
import random

import pytest

from sigil_dd import bods
from sigil_dd.bods.validate import rule_problems, schema_problems, schemas
from sigil_dd.bods.writer import annotate, convert, strip

REPO = os.environ.get("BODS_REPO", "")
need_repo = pytest.mark.skipif(not os.path.isdir(os.path.join(REPO, "tests", "data")), reason="set BODS_REPO")


def load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def ent(rid, n, **kw):
    return {"statementId": f"{rid}-{'0' * 32}"[:40] + str(n), "declarationSubject": "e1", "statementDate": "2024-01-01", "recordId": rid,
            "recordType": "entity", "recordStatus": "new",
            "recordDetails": {"isComponent": False, "entityType": {"type": "registeredEntity"}, "name": f"Company {rid}", **kw}}


def per(rid, n, **kw):
    return {"statementId": f"{rid}-{'0' * 32}"[:40] + str(n), "declarationSubject": "e1", "statementDate": "2024-01-01", "recordId": rid,
            "recordType": "person", "recordStatus": "new",
            "recordDetails": {"isComponent": False, "personType": "knownPerson", "names": [{"fullName": f"Person {rid}"}], **kw}}


def rel(rid, n, subject, party, *interests):
    return {"statementId": f"{rid}-{'0' * 32}"[:40] + str(n), "declarationSubject": "e1", "statementDate": "2024-01-01", "recordId": rid,
            "recordType": "relationship", "recordStatus": "new",
            "recordDetails": {"isComponent": False, "subject": subject, "interestedParty": party, "interests": list(interests)}}


GOOD = [ent("e1", 1), per("p1", 2), rel("r1", 3, "e1", "p1", {"type": "shareholding", "directOrIndirect": "direct",
                                                             "beneficialOwnershipOrControl": True, "share": {"exact": 60}})]


@need_repo
def test_the_standards_own_valid_statements_pass():
    files = glob.glob(os.path.join(REPO, "tests/data/valid-statements/*.json"))
    assert len(files) > 100
    for f in files:
        assert schema_problems(load(f)) == [], f


@need_repo
def test_the_standards_own_invalid_statements_give_the_expected_error():
    with open(os.path.join(REPO, "tests/data/invalid-statements/expected_errors.csv"), encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    checked = 0
    for name, keyword, path, *rest in rows:
        f = os.path.join(REPO, "tests/data/invalid-statements", name)
        if not os.path.isfile(f):
            continue
        data = load(f)
        if not isinstance(data, list):
            continue                        # the app refuses it earlier: not a list of statements
        got = schema_problems(data)
        where = "".join(f"[{p}]" if p.isdigit() else f".{p}" for p in got[0]["at"].strip("/").split("/") if p) if got else ""
        assert len(got) == 1 and got[0]["code"] == "schema_" + keyword, (name, got)
        assert path == f"$[0]{where}", (name, path, where)
        checked += 1
    assert checked > 140


@need_repo
def test_the_standards_own_examples_import_and_export_unchanged():
    for f in glob.glob(os.path.join(REPO, "examples/*.json")):
        items = load(f)
        out = bods.read(items, "S1")
        assert [s["content"] for s in out["statements"]] == items
        links = [{"item": i + 1, "date": "2026-01-01", "reviewer": "A", "text": "t", "data": {"x": 1}} for i in range(len(items))]
        marked = annotate(items, links)
        assert schema_problems(marked) == schema_problems(items)
        assert strip(marked) == items


def _damage(rng, x):
    """One random change somewhere inside a statement."""
    x = json.loads(json.dumps(x))
    spots = []

    def walk(v):
        if isinstance(v, dict):
            spots.extend((v, k) for k in v)
            for c in v.values():
                walk(c)
        elif isinstance(v, list):
            spots.extend((v, i) for i in range(len(v)))
            for c in v:
                walk(c)
    walk(x)
    box, key = rng.choice(spots)
    how = rng.randrange(4)
    if how == 0 and isinstance(box, dict):
        del box[key]
    elif how == 1:
        box[key] = rng.choice([None, 7, -3.5, 101, True, "", "x", "2020-13-40", "2020-02-30", [], {}, ["a"], {"reason": "unknown"},
                               "2020-01-01T10:00:00Z", "http://a.b/c", "GB", "GBR", False, "transformation", "linking"])
    elif how == 2 and isinstance(box[key], str):
        box[key] = box[key] + rng.choice(["x", " ", "0" * 60])
    else:
        box[key] = [box[key]]
    return x


def _library():
    js = pytest.importorskip("jsonschema")
    ref = pytest.importorskip("referencing")
    from referencing.jsonschema import DRAFT202012
    docs = schemas().docs
    reg = ref.Registry().with_resources([(u, DRAFT202012.create_resource(d)) for u, d in docs.items()])
    checker = js.FormatChecker(formats=[])
    from sigil_dd.bods.jsonschema_lite import _format
    for name in ("date", "date-time", "uri"):
        checker.checks(name)(lambda v, name=name: not isinstance(v, str) or _format(name, v))
    return js.Draft202012Validator(docs["urn:statement"], registry=reg, format_checker=checker)


def test_same_verdict_as_the_jsonschema_library_on_damaged_statements():
    lib = _library()
    base = GOOD + ([x for f in sorted(glob.glob(os.path.join(REPO, "examples/*.json"))) for x in load(f)] if REPO else [])
    rng = random.Random(4)
    bad = 0
    for _ in range(4000):
        x = _damage(rng, rng.choice(base))
        mine = {(p["at"], p["code"]) for p in schema_problems([x])}
        theirs = {("".join(f"/{q}" for q in list(e.absolute_path)[1:]), "schema_" + e.validator) for e in lib.iter_errors([x])}
        assert mine == theirs, json.dumps(x)[:2000]
        bad += bool(mine)
    assert bad > 1000


def codes(items):
    return {p["code"] for p in rule_problems(items)}


def test_rules_that_a_schema_cannot_express():
    assert codes(GOOD) == set()
    assert "rule_reference_missing" in codes([ent("e1", 1), rel("r1", 2, "e1", "nobody")])
    assert "rule_reference_later" in codes([ent("e1", 1), rel("r1", 2, "e1", "p1"), per("p1", 3)])
    assert "rule_subject_not_entity" in codes([ent("e1", 1), per("p1", 2), rel("r1", 3, "p1", "e1")])
    assert "rule_entity_as_beneficial_owner" in codes(
        [ent("e1", 1), ent("e2", 2), rel("r1", 3, "e1", "e2", {"type": "shareholding", "beneficialOwnershipOrControl": True})])
    assert "rule_statement_repeated" in codes([ent("e1", 1), ent("e1", 1)])
    closed = {**ent("e1", 2), "recordStatus": "closed"}
    assert "rule_after_closed" in codes([ent("e1", 1), closed, {**ent("e1", 3), "recordStatus": "updated"}])
    assert "rule_dates_reversed" in codes(
        [ent("e1", 1), per("p1", 2), rel("r1", 3, "e1", "p1", {"type": "shareholding", "startDate": "2020-01-01", "endDate": "2019-01-01"})])


def test_newest_statement_is_shown_and_older_ones_kept():
    newer = {**per("p1", 9, birthDate="1970-02"), "statementDate": "2025-05-05", "recordStatus": "updated"}
    out = bods.read(GOOD + [newer], "S1")
    p = next(r for r in out["records"] if r["kind"] == "person")
    assert p["fields"]["dob"] == "1970-02" and p["fields"]["statements"] == 2 and p["where"][0]["item"] == 4
    assert [s["current"] for s in out["statements"]] == [True, False, True, True]


def test_unknown_owner_keeps_its_reason():
    out = bods.read([ent("e1", 1), rel("r1", 2, "e1", {"reason": "subjectUnableToConfirmOrIdentifyBeneficialOwner"})], "S1")
    r = out["relations"][0]
    assert r["party"] is None and r["party_unknown"]["reason"] == "subjectUnableToConfirmOrIdentifyBeneficialOwner"


def test_other_versions_are_refused_by_name():
    from sigil_dd.util import AppError
    x = {**ent("e1", 1), "publicationDetails": {"bodsVersion": "0.2", "publicationDate": "2024-01-01", "publisher": {"name": "x"}}}
    with pytest.raises(AppError) as e:
        bods.read([x], "S1")
    assert e.value.code == "bods_version" and e.value.params["version"] == "0.2"
    with pytest.raises(AppError):
        bods.read([{"statementID": "x", "statementType": "personStatement"}], "S1")


def test_spreadsheet_rows_become_valid_statements():
    from sigil_dd import mapping, readers
    t = readers.read_csv("Full name;Date of birth;Nationality;Role;Company name;Company number;Share %;Start date\n"
                         "Awa Tikombe;12/03/1970;Novaria;Shareholder;Sorelko SARL;NV-1002;60,5;2019-01-02\n"
                         "Bram Oketh;1965;Estmark;Beneficial owner;Kelmo Ltd;NV-1003;25-50%;\n".encode())
    got = mapping.apply(t, mapping.check(mapping.suggest(t.columns, t.rows), t.columns), "S1")
    items = convert(got["records"], got["relations"], {"file_sha": "a" * 64, "file_name": "x.csv", "name": "X", "retrieved": "2026-01-02",
                                                        "imported": "2026-01-03T00:00:00Z"})
    check = bods.validate(items)
    assert check["errors"] == 0, check["problems"][:3]
    back = bods.read(items, "S2")
    assert len(back["records"]) == 4 and len(back["relations"]) == 2
