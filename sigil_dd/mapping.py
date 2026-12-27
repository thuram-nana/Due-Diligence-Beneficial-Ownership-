# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""From the columns of a table to records and relationships.

A row describes a person or a company. When a column names another company (for example
in a list of directors or shareholders), the row also gives a relationship between the
two, and the named company becomes a record of its own.

Nothing is dropped or merged on import: every row stays a record with its place in the
file. The only grouping is of the companies named beside people, where one company named
on ten rows, with the same number, is one record that points to all ten."""
from __future__ import annotations

import re

from namevariants import normalize

from .countries import code_of
from .readers import HIDDEN
from .util import AppError

# target -> does it describe the row itself, or the company beside it
TARGETS = {
    "name": "row", "first_name": "row", "last_name": "row", "other_name": "row", "kind": "row", "dob": "row",
    "country": "row", "address": "row", "role": "row", "id": "row", "links": "row",
    "company": "other", "company_id": "other", "company_country": "other",
    "interest": "link", "share": "link", "start": "link", "end": "link",
}
MANY = {"other_name", "id", "links", "company_id"}      # targets several columns may share

_GUESS = [
    ("company_id", r"(company|entity|societe|entreprise|firm) (reg\w* )?(number|no|num|id|identifier|numero|reference|ref)|"
                   r"(numero|no|n) (de |d )?(la )?(societe|entreprise)"),
    ("company_country", r"(company|entity|societe|entreprise) (country|jurisdiction|pays|juridiction)"),
    ("company", r"(company|entity|societe|entreprise|firm|employer|employeur|organi[sz]ation|organisme)( name| nom)?|"
                r"(name|nom) (of |de |of the |de la )(company|entity|societe|entreprise|l entreprise)"),
    ("first_name", r"(first|given|fore) ?names?|prenoms?"),
    ("last_name", r"(last|family|sur) ?names?|nom de famille|patronyme"),
    ("other_name", r"(other|former|previous|trading|alternat\w+|alias) ?names?|alias|aka|autres? noms?|ancien nom|sigle|nom commercial"),
    ("dob", r"dob|(date of )?birth ?(date|day)?|date (de )?naissance|ne le|nee? le|naissance|"
            r"(incorporation|registration|founding|creation) date|date (of|de|d) (incorporation|registration|creation|immatriculation|constitution)|"
            r"(incorporated|founded|established|registered|created)( on)?|(immatriculee?|creee?|fondee?)( le)?|"
            r"year (of |de )?birth|birth year|annee (de )?(naissance|creation)|year (founded|established|of incorporation)"),
    ("kind", r"(party|owner|holder|person|entity|record)? ?type|kind|(type|nature|categorie) (de |of )?(partie|party|personne|holder|detenteur)|forme"),
    ("share", r"(share|shares|percentage|percent|pct|stake|holding|ownership|voting) ?(percent\w*|pct|held|share|stake|rights)?|"
              r"parts?|pourcentage|(part|participation|quote part)( du capital| detenue)?|droits de vote"),
    ("interest", r"interest( type)?|nature (of |de |du )?(control|interest|controle|l interet)|(type|nature) d interet|relationship|lien|relation"),
    ("role", r"role|position|title|function|occupation|profession|job|fonction|qualite|poste|titre|office"),
    ("start", r"(start|from|appointed|appointment|since|effective|notified)( date| on)?|date (de |of )?(debut|appointment|nomination)|debut|depuis|nomme le"),
    ("end", r"(end|until|resigned|ceased|cessation|termination)( date| on)?|date (de |of )?(fin|cessation)|fin|jusqu au"),
    ("country", r"country( of (residence|registration|incorporation|origin))?|registered in|incorporated in|pays (d |de |du )?(immatriculation|origine|enregistrement)|nationality|nationalite|pays( de residence)?|jurisdiction|juridiction|citizenship"),
    ("address", r"(registered |home |full |postal |business )?(address|office)|adresse|siege( social)?|domicile|localisation"),
    ("id", r"(registration|register|national|identity|passport|tax|licen[cs]e|file|vat|rccm|niu|company)? ?(number|no|num|numero|id|identifier|ref|reference)|"
           r"passport|passeport|cni|nic|rccm|niu|siren|siret|lei|tin|(numero|no|n) (d |de |du )?(identite|passeport|registre|contribuable|rccm|immatriculation)"),
    ("links", r"(linked|related|associated|other) (companies|company|entities)|(societes|entreprises) (liees|associees)"),
    ("name", r"(full |legal |registered |party |owner |holder |director |shareholder |bidder |supplier |person )?names?|nom( complet| et prenoms?| et prenom)?|"
             r"raison sociale|denomination( sociale)?|designation|bidder|tenderer|supplier|soumissionnaire|fournisseur|director|shareholder|"
             r"owner|actionnaire|dirigeant|administrateur|beneficiaire( effectif)?|noms? et prenoms?"),
]
_GUESS = [(t, re.compile(rf"^(?:{rx})$")) for t, rx in _GUESS]
_COMPANY_NAME_HEADS = re.compile(r"^(company|entity|societe|entreprise|firm|raison sociale|denomination( sociale)?|bidder|tenderer|supplier|"
                                 r"soumissionnaire|fournisseur)( name| nom)?$")
_LEGAL = re.compile(r"\b(sarl|sarlu|sa|sas|sasu|suarl|ltd|limited|llc|inc|plc|gmbh|ag|bv|nv|srl|spa|corp|corporation|gie|ets|etablissements|"
                    r"holdings?|company|co|cie|group|groupe|llp|lp|pty|trust|fund|bank|banque|association|foundation|fondation)\b")


def _head(h: str) -> str:
    h = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", h)
    return re.sub(r"[^a-z0-9]+", " ", normalize(h.replace("°", " "))).strip()


def looks_like_company(name: str) -> bool:
    return bool(_LEGAL.search(re.sub(r"[^a-z0-9]+", " ", normalize(name or ""))))


def suggest(columns: list, rows: list) -> dict:
    """A first mapping from the header names and a look at the values. The person checks it."""
    out, used = {}, set()
    heads = {c: _head(c) for c in columns}
    for c, h in heads.items():
        for target, rx in _GUESS:
            if rx.match(h) and (target in MANY or target not in used):
                out[c] = {"to": target}
                used.add(target)
                break
    for c, h in heads.items():                         # "Nom; Prénoms; Raison sociale; N° RCCM"
        if c not in out and "name" in used and "company" not in used and _COMPANY_NAME_HEADS.match(h):
            out[c] = {"to": "company"}
            used.add("company")
    for c, h in heads.items():                         # "From; To"
        if c not in out and "start" in used and "end" not in used and h in ("to", "au", "a", "till"):
            out[c] = {"to": "end"}
            used.add("end")
    for c, m in out.items():
        if m["to"] == "name" and "first_name" in used and "last_name" not in used and re.fullmatch(r"nom|name|surname", heads[c]):
            m["to"] = "last_name"
            used = (used - {"name"}) | {"last_name"}
        if m["to"] == "id" and "company" in used and "company_id" not in used and _id_type(heads[c], "id") == "company number":
            m["to"] = "company_id"
    # a file that names companies and no person: its company column is the row's own name
    if "name" not in used and "company" in used and not ({"first_name", "last_name"} & used):
        for c, m in out.items():
            m["to"] = {"company": "name", "company_id": "id", "company_country": "country"}.get(m["to"], m["to"])
        used = {m["to"] for m in out.values()}
    if "name" not in used and not ({"first_name", "last_name"} & used):
        best = _most_name_like(columns, rows, out)
        if best:
            out[best] = {"to": "name"}
    for c, m in out.items():
        if m["to"] in ("id", "company_id"):
            m["type"] = _id_type(heads[c], m["to"])
    name_col = next((c for c, m in out.items() if m["to"] == "name"), None)
    if "kind" in {m["to"] for m in out.values()}:
        kind_col = next(c for c, m in out.items() if m["to"] == "kind")
        seen = {_kind(r[columns.index(kind_col)]) for r in rows[:500] if r[columns.index(kind_col)]}
        if seen <= {None}:
            del out[kind_col]                         # a "type" column that says something else
            what = None
        else:
            what = "column"
    else:
        what = None
    if what is None:
        vals = [r[columns.index(name_col)] for r in rows[:300] if name_col and r[columns.index(name_col)]]
        companies = sum(looks_like_company(v) for v in vals)
        what = "companies" if name_col and (_COMPANY_NAME_HEADS.match(heads[name_col]) or companies > len(vals) * 0.5) else "people"
    return {"rows": what, "columns": out}


def _most_name_like(columns, rows, taken):
    best, score = None, 0.5
    for i, c in enumerate(columns):
        if c in taken:
            continue
        vals = [r[i] for r in rows[:200] if r[i]]
        if not vals:
            continue
        s = sum(bool(re.search(r"[^\W\d_]{2,}", v)) and not re.search(r"\d", v) and len(v) < 80 for v in vals) / len(vals)
        s *= min(1.0, len(set(vals)) / (len(vals) * 0.5))
        if s > score:
            best, score = c, s
    return best


def _id_type(head: str, target: str) -> str:
    if re.search(r"passport|passeport", head):
        return "passport"
    if re.search(r"tax|tin|vat|niu|contribuable", head):
        return "tax number"
    if re.search(r"\blei\b", head):
        return "lei"
    if target == "company_id" or re.search(r"compan|societ|entrepr|registration|register|rccm|registre|immatric|siren", head):
        return "company number"
    return "national id" if re.search(r"national|identi|cni|nic", head) else "number"


# -------------------------------------------------------------------- cell values

_PERSON = {"person", "natural person", "individual", "people", "p", "i", "personne", "personne physique", "physique",
           "particulier", "human", "natural", "pp"}
_ENTITY = {"company", "entity", "legal entity", "legal person", "corporate", "corporation", "organisation", "organization",
           "business", "firm", "c", "e", "societe", "entreprise", "personne morale", "morale", "entite", "legal", "pm",
           "corporate body", "body corporate", "registered entity"}


def _kind(v) -> str | None:
    k = _head(v or "")
    return "person" if k in _PERSON else "entity" if k in _ENTITY else None


_NUM = r"(\d{1,3}(?:[.,]\d+)?)"


def parse_share(v) -> dict | None:
    """'25%', '25,5', '25-50%', 'more than 75%' to the data standard's own share fields.
    None when the text is not a percentage between 0 and 100."""
    s = re.sub(r"\s+", " ", str(v or "").lower().replace("percent", "%").replace("pour cent", "%").replace("à", "a")).strip()
    if not s:
        return None

    def num(x):
        x = float(x.replace(",", "."))
        return x if 0 <= x <= 100 else None
    m = re.fullmatch(rf"{_NUM}\s*%?", s)
    if m:
        x = num(m[1])
        return None if x is None else {"exact": x}
    m = re.fullmatch(rf"(?:between|entre|from|de)?\s*{_NUM}\s*%?\s*(?:-|to|and|et|a|–)\s*{_NUM}\s*%?", s)
    if m:
        lo, hi = num(m[1]), num(m[2])
        return None if lo is None or hi is None or lo > hi else {"minimum": lo, "maximum": hi}
    m = re.fullmatch(rf"(?:>|more than|over|plus de|above|au moins|at least|>=)\s*{_NUM}\s*%?(?:\s*(?:but|mais).*)?", s)
    if m and num(m[1]) is not None:
        return {"minimum" if re.match(r">=|at least|au moins", s) else "exclusiveMinimum": num(m[1]), "maximum": 100.0}
    m = re.fullmatch(rf"(?:<|less than|under|moins de|below)\s*{_NUM}\s*%?", s)
    if m and num(m[1]) is not None:
        return {"minimum": 0.0, "exclusiveMaximum": num(m[1])}
    return None


_INTEREST = [
    ("shareholding", r"shares?|shareholder|shareholding|stockholder|equity|member|actionnaire|associe|actions?|parts? sociales?|detenteur|participation"),
    ("votingRights", r"voting( rights?)?|votes?|droits? de vote"),
    ("boardChair", r"chair(man|woman|person)?|president( du conseil.*)?|pca"),
    ("appointmentOfBoard", r"(right to )?appoint.*(board|directors?)|nomination du conseil"),
    ("boardMember", r"(non executive |executive )?directors?|board member|administrat(eur|rice)|membre du conseil.*"),
    ("seniorManagingOfficial", r"(general |managing |deputy )?(manager|director general)|managing director|ceo|chief executive.*|gerante?|"
                               r"direct(eur|rice)( generale?)?( adjointe?)?|dg|secretary|secretaire( generale?)?|officer"),
    ("nominee", r"nominee( .*)?|prete nom|mandataire"),
    ("trustee", r"trustee|fiduciaire"), ("settlor", r"settlor|constituant"), ("protector", r"protector|protecteur"),
    ("beneficiaryOfLegalArrangement", r"beneficiary( of .*)?|beneficiaire( du trust.*)?"),
]
_INTEREST = [(t, re.compile(rf"^(?:{rx})$")) for t, rx in _INTEREST]
_BO = re.compile(r"beneficial owner|ubo|ultimate owner|beneficiaire effecti|bo\b|person with significant control|psc\b")


def interests_from(words, share, start, end) -> list:
    """The interests one row declares. The register's own words are always kept in `details`;
    the type is our reading of them. "Beneficial owner" is recorded as declared by the
    source, never as a finding of ours."""
    out = []
    parts = [p.strip() for p in re.split(r"[;/|]|\band\b|\bet\b", words or "") if p.strip()] or [None]
    for part in parts[:10]:
        h = _head(part or "")
        kind = next((t for t, rx in _INTEREST if h and rx.match(h)), None)
        one = {"type": kind or ("shareholding" if share and not h else "otherInfluenceOrControl" if h else "unknownInterest")}
        if share and one["type"] in ("shareholding", "votingRights"):
            one["share"] = share
        if h and _BO.search(h):
            one["beneficialOwnershipOrControl"] = True
            if share:
                one["type"], one["share"] = "shareholding", share
        if part:
            one["details"] = part[:300]
        if start:
            one["startDate"] = start
        if end:
            one["endDate"] = end
        out.append(one)
    if share and not any("share" in i for i in out):
        out.append({"type": "shareholding", "share": share, **({"startDate": start} if start else {}), **({"endDate": end} if end else {})})
    return out


def iso_date(v) -> str | None:
    """A full date as YYYY-MM-DD, or None. The engine's own reader decides what a date is."""
    from ddlink.records import parse_dob
    y, m, d = parse_dob(v)
    return f"{y:04d}-{m:02d}-{d:02d}" if None not in (y, m, d) else None


# ------------------------------------------------------------------------ apply

_DMY = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$")


def check(mapping: dict, columns: list) -> dict:
    """The mapping as sent by the browser, checked and completed."""
    if not isinstance(mapping, dict) or mapping.get("rows") not in ("people", "companies", "column") or not isinstance(mapping.get("columns") or {}, dict):
        raise AppError("mapping_bad")
    cols = {}
    for c, m in (mapping.get("columns") or {}).items():
        if c not in columns or not isinstance(m, dict) or m.get("to") not in TARGETS:
            raise AppError("mapping_bad")
        cols[c] = {"to": m["to"]}
        if m["to"] in ("id", "company_id"):
            cols[c]["type"] = (re.sub(r"\s+", " ", str(m.get("type") or "")).strip().lower() or "number")[:60]
    to = [m["to"] for m in cols.values()]
    for t in set(to):
        if t not in MANY and to.count(t) > 1:
            raise AppError("mapping_twice", target=t)
    if not {"name", "first_name", "last_name"} & set(to):
        raise AppError("mapping_no_name")
    if mapping["rows"] == "column" and "kind" not in to:
        raise AppError("mapping_no_kind")
    if {"interest", "share", "company_id", "company_country"} & set(to) and "company" not in to and "company_id" not in to:
        raise AppError("mapping_no_company")
    return {"rows": mapping["rows"], "columns": cols}


def _country(v):
    v = (v or "").strip()
    return {"text": v, "code": code_of(v)} if v else None


def apply(table, mapping: dict, source_id: str) -> dict:
    """{"records": [...], "relations": [...], "notes": [...]} from a table and a checked mapping."""
    idx = {}
    for i, c in enumerate(table.columns):
        m = mapping["columns"].get(c)
        if m:
            idx.setdefault(m["to"], []).append((i, m.get("type")))

    def get(row, target):
        for i, _ in idx.get(target, []):
            if row[i]:
                return row[i]
        return None

    records, relations, notes = [], [], {}
    companies, by_number = {}, {}
    stated = []
    seen_rows = {}

    def note(code, where=None):
        n = notes.setdefault(code, {"n": 0, "where": []})
        n["n"] += 1
        if where and len(n["where"]) < 5:
            n["where"].append(where)

    # 06/25/1980 can only be read with the month first; then every date in that column is read that way
    turned = set()
    for i, _ in [x for t in ("dob", "start", "end") for x in idx.get(t, [])]:
        parts = [m.groups() for m in (_DMY.match(row[i] or "") for row in table.rows) if m]
        if any(int(b) > 12 for _, b, _ in parts) and not any(int(a) > 12 for a, _, _ in parts):
            turned.add(i)
    if turned:
        notes["note_month_first"] = {"n": len(turned), "where": []}

    for r, (row, where) in enumerate(zip(table.rows, table.where)):
        original = row
        row = [HIDDEN.sub("", v) or None if v else v for v in row]
        for i in turned:
            row[i] = _DMY.sub(lambda m: f"{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}", row[i]) if row[i] else row[i]
        name = get(row, "name")
        if not name:
            name = " ".join(x for x in (get(row, "first_name"), get(row, "last_name")) if x)
        company, numbers = get(row, "company"), [(t, row[i]) for i, t in idx.get("company_id", []) if row[i]]
        if not name and not company:
            note("note_no_name", where)
            continue
        kind = "entity" if mapping["rows"] == "companies" else "person"
        if mapping["rows"] == "column":
            got = _kind(get(row, "kind"))
            if got is None:
                note("note_kind_unknown", where)
                got = "entity" if looks_like_company(name) else "person"
            kind = got
        same = tuple(row)
        if same in seen_rows:
            note("note_repeated_row", where)
        seen_rows.setdefault(same, r)
        dob = get(row, "dob")
        if dob and iso_date(dob) is None:
            from ddlink.records import parse_dob
            if parse_dob(dob)[0] is None:
                note("note_date_unread", where)
        country = _country(get(row, "country"))
        if country and not country["code"]:
            note("note_country_unknown", where)
        me = None
        if name:
            fields = {"dob": dob, "country": country, "address": get(row, "address"), "role": get(row, "role"),
                      "ids": [{"type": t, "value": row[i]} for i, t in idx.get("id", []) if row[i]],
                      "other_names": [row[i] for i, _ in idx.get("other_name", []) if row[i]],
                      "links": [x.strip() for i, _ in idx.get("links", []) if row[i] for x in row[i].split(";") if x.strip()]}
            me = {"id": f"{source_id}-{len(records) + 1}", "kind": kind, "name": name, "where": [where], "fields": fields,
                  "raw": {c: v for c, v in zip(table.columns, original) if v is not None}}
            records.append(me)
            if kind == "entity":
                for one in fields["ids"]:
                    by_number.setdefault((one["type"], _norm(one["value"])), me)
        if company or numbers:
            stated.append((me, company, numbers, _country(get(row, "company_country")), row, where))
    # companies named beside the row: one record per number, or per name where no number is given
    for me, company, numbers, country, row, where in stated:
        key = (numbers[0][0], _norm(numbers[0][1])) if numbers else ("name", _head(company), (country or {}).get("code"))
        other = by_number.get(key) if numbers else None
        if other is None:
            other = companies.get(key)
        if other is None:
            other = {"id": f"{source_id}-C{len(companies) + 1}", "kind": "entity", "name": company or numbers[0][1], "where": [],
                     "fields": {"dob": None, "country": country, "address": None, "role": None,
                                "ids": [{"type": t, "value": v} for t, v in numbers], "other_names": [], "links": []},
                     "raw": {}, "named_beside": True}
            companies[key] = other
        if other.get("named_beside"):
            if where not in other["where"]:
                other["where"].append(where)
            if company and _head(company) != _head(other["name"]) and company not in other["fields"]["other_names"]:
                other["fields"]["other_names"].append(company)
            if country and not other["fields"]["country"]:
                other["fields"]["country"] = country
        share_text = get(row, "share")
        share = parse_share(share_text)
        if share_text and share is None:
            note("note_share_unread", where)
        start, end = get(row, "start"), get(row, "end")
        words = get(row, "interest") or (get(row, "role") if me else None)
        if me and me is not other:
            relations.append({"id": f"{source_id}-L{len(relations) + 1}", "subject": other["id"], "party": me["id"], "where": where,
                              "interests": interests_from(words, share, iso_date(start), iso_date(end)), "directness": "unknown",
                              "status": "current", "words": {k: v for k, v in (("interest", words), ("share", share_text),
                                                                              ("start", start), ("end", end)) if v}})
            me["fields"]["links"].append(other["name"])
            if len(other["fields"]["links"]) < 50:
                other["fields"]["links"].append(me["name"])
    for c in companies.values():
        c["raw"] = {"named_on": len(c["where"])}
        c["where"] = c["where"][:200]
        c.pop("named_beside", None)
        records.append(c)
    if len(records) < 1:
        raise AppError("file_no_rows")
    return {"records": records, "relations": relations,
            "notes": table.notes + [[k, v] for k, v in notes.items()]}


def _norm(v) -> str:
    from ddlink.records import norm_id
    return norm_id(v)
