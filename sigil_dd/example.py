# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The invented example investigation: five files, brought in the same way a person would."""
from __future__ import annotations

import csv
import io
import os
import zipfile
from xml.sax.saxutils import escape

from . import casework

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo")
NAME = "SIGIL Due Diligence"

CASE = {
    "en": {"title": "Port Serrat harbour contract (invented example)",
           "question": "Five companies bid for the harbour contract in Port Serrat. Who owns each bidder, do any two bidders lead back to the same person, and does anyone behind them hold a public office?",
           "basis": "Every person, company and country in this example is invented. No real data is used.", "reference": "EXAMPLE-01"},
    "fr": {"title": "Marché du port de Port Serrat (exemple inventé)",
           "question": "Cinq sociétés répondent au marché du port de Port Serrat. Qui détient chaque candidat, deux candidats mènent-ils à la même personne, et l’un des propriétaires exerce-t-il une fonction publique ?",
           "basis": "Toutes les personnes, sociétés et pays de cet exemple sont inventés. Aucune donnée réelle n’est utilisée.", "reference": "EXEMPLE-01"}}
SOURCES = [
    ("harbour-tender-bidders.xlsx", {"kind": "tender", "retrieved": "2026-05-20", "once_entity": "yes", "once_person": None},
     "Bidders for the harbour contract", "Candidats au marché du port"),
    ("novaria-companies.csv", {"kind": "register", "retrieved": "2026-05-18", "once_entity": "yes", "once_person": None},
     "Novaria company register", "Registre des sociétés de Novaria"),
    ("novaria-officers-and-shareholders.csv", {"kind": "register", "retrieved": "2026-05-18", "once_entity": "no", "once_person": "no"},
     "Novaria officers and shareholders", "Dirigeants et associés, Novaria"),
    ("estmark-beneficial-owners.json", {"kind": "ownership", "retrieved": "2026-05-11", "once_entity": "yes", "once_person": "yes"},
     "Estmark ownership register", "Registre des propriétaires d’Estmark"),
    ("novaria-fonctions-publiques.csv", {"kind": "list", "retrieved": "2026-05-02", "once_entity": None, "once_person": "yes"},
     "Novaria public offices", "Fonctions publiques de Novaria")]
MAKER = "SIGIL Due Diligence"                    # the app itself adds the example; the person's own name goes on what they do
ORIGIN = {"en": "Invented for this example", "fr": "Inventé pour cet exemple"}


def files() -> list:
    return [(name, open_file(name)) for name, *_ in SOURCES]


def open_file(name: str) -> bytes:
    if name.endswith(".xlsx"):
        return workbook(list(csv.reader(io.StringIO(open_file(name[:-5] + ".csv").decode("utf-8")))))
    with open(os.path.join(FOLDER, name), "rb") as fh:
        return fh.read()


def workbook(table: list) -> bytes:
    """A small Excel file. Stored without compression, so its fingerprint is the same everywhere."""
    def cell(r, c, v):
        ref = f"{chr(65 + c)}{r}"
        if r > 1 and c == 5:
            return f'<c r="{ref}"><v>{v}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t>{escape(v)}</t></is></c>' if v else ""
    data = "".join(f'<row r="{i}">' + "".join(cell(i, j, v) for j, v in enumerate(row)) + "</row>" for i, row in enumerate(table, 1))
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    ns, rel = "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006/"
    ct = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    parts = {
        "[Content_Types].xml": f'{head}<Types xmlns="{pkg}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                               f'<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{ct}.sheet.main+xml"/>'
                               f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{ct}.worksheet+xml"/></Types>',
        "_rels/.rels": f'{head}<Relationships xmlns="{pkg}relationships"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'{head}<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="Bidders" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'{head}<Relationships xmlns="{pkg}relationships"><Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'{head}<worksheet xmlns="{ns}"><sheetData>{data}</sheetData></worksheet>'}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, body in parts.items():
            z.writestr(zipfile.ZipInfo(name, (2026, 5, 20, 9, 0, 0)), body, zipfile.ZIP_STORED)
    return out.getvalue()


def make(ws, who: str, lang: str, aside: bool = False) -> str:
    """Open the example, add its five sources and run the matching once. Decisions are left to the person."""
    lang = lang if lang in CASE else "en"
    cid = ws.create(who, CASE[lang], demo=True, aside=aside)
    case = ws.case(cid)
    for name, about, en, fr in SOURCES:
        casework.add_source(case, who, name, open_file(name), None, None, {**about, "name": fr if lang == "fr" else en, "origin": ORIGIN[lang]})
    job = casework.job(case, None)
    ws.wait(ws.start(cid, job, lambda result: {"run": casework.save_run(case, who, job, result)})["id"])
    return cid


# The guide walks through every screen, so it needs an investigation in which each screen has something to
# show: some matches decided, some not, and owners on the map. It is the same example with an invented
# person's decisions in it, kept apart from the person's own work.
GUIDE = {
    "en": {"who": "Alex Example", "number": "Same number and same name in both sources", "details": "Same name and same full date in both records",
           "same": "Same company: the names and countries agree, and nothing speaks against it", "person": "Same date of birth, and the names fit each other",
           "two": "Two companies: different names and different numbers", "open": "Same name, but the years of birth are twenty years apart. The offices list must be checked first",
           "first": "The office list gives only the year of birth. I will ask for the full date", "then": "The office confirmed the full date of birth, and it is the same"},
    "fr": {"who": "Camille Exemple", "number": "Même numéro et même nom dans les deux sources", "details": "Même nom et même date complète dans les deux fiches",
           "same": "Même société : les noms et les pays concordent, et rien ne s’y oppose", "person": "Même date de naissance, et les noms se correspondent",
           "two": "Deux sociétés : noms différents et numéros différents", "open": "Même nom, mais vingt ans d’écart entre les années de naissance. Il faut d’abord vérifier la liste des fonctions",
           "first": "La liste ne donne que l’année de naissance. Je vais demander la date complète", "then": "Le service a confirmé la date de naissance complète, et c’est la même"}}
SAME = [("S1-2", "S2-2", "same"), ("S1-3", "S2-3", "same"), ("S2-3", "S3-10", "same"), ("S3-1", "S4-1", "same"), ("S2-4", "S3-8", "same"), ("S2-5", "S3-9", "same"),
        ("S3-4", "S4-4", "same"), ("S3-5", "S4-2", "person"), ("S3-16", "S3-18", "person")]
OPEN, CHANGED = ("S3-7", "S4-3"), ("S3-5", "S5-1")           # the match the guide explains, still undecided; and one whose decision was changed once
SAMPLE = "novaria-officers-and-shareholders.csv"             # the file the guide shows on the screen that adds a source


def guide(ws, lang: str) -> dict:
    """The guide's own investigation and the places in it that the guide opens. Made once for each language."""
    lang = lang if lang in CASE else "en"
    with ws.guide_lock:                                      # two windows may ask at the same moment
        return next(({"id": cid, **x} for cid, x in ws.aside.items() if x.get("lang") == lang), None) or _guide(ws, lang)


def _guide(ws, lang: str) -> dict:
    cid = make(ws, MAKER, lang, aside=True)
    case, says = ws.case(cid), GUIDE[lang]
    ids = {frozenset((r["id"] for r in m["records"])): m["id"] for m in casework.matches(case, None, {"count": 300})["items"]}

    def decide(a, b, verdict, why):
        last = casework.match(case, ids[frozenset((a, b))])["decisions"]
        casework.decide(case, says["who"], ids[frozenset((a, b))], verdict, says[why], last[0]["seq"] if last else None)

    for rule, kind, why in (("same_number", "entity", "number"), ("same_details", "person", "details")):
        group = next(g for g in casework.together(case)["groups"] if (g["rule"], g["kind"]) == (rule, kind))
        casework.decide_together(case, says["who"], rule, kind, [x["id"] for x in group["items"]], says[why])
    for a, b, why in SAME:
        decide(a, b, "supported", why)
    decide("S4-5", "S4-6", "rejected", "two")
    decide("S3-37", "S5-11", "inconclusive", "open")
    decide(*CHANGED, "inconclusive", "first")
    decide(*CHANGED, "supported", "then")
    ws.aside[cid] = {"lang": lang, "source": "S3", "match": ids[frozenset(OPEN)], "changed": ids[frozenset(CHANGED)]}
    return {"id": cid, **ws.aside[cid]}
