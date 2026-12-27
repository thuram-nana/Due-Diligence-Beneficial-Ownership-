# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Records, sources and field normalisation."""
from __future__ import annotations

import calendar
import csv
import io
import json
import re
from dataclasses import dataclass, field, asdict

from namevariants import normalize
from .translit import to_latin


@dataclass
class Source:
    id: str
    name: str = ""
    accessible: bool = True              # False: closed, paywalled or not open to you
    coverage_from: str | None = None     # YYYY or YYYY-MM-DD
    coverage_to: str | None = None
    script: str = "latin"
    kind: str = ""                       # registry, sanctions, gazette, media, leak, ...
    one_per_person: bool | None = None   # True: lists each person at most once; None: learn it

    def as_dict(self):
        return asdict(self)


@dataclass
class Record:
    id: str
    source: str
    name: str
    dob: str | None = None
    country: str | None = None
    ids: dict = field(default_factory=dict)
    address: str | None = None
    role: str | None = None
    links: list = field(default_factory=list)
    # filled in by prepare()
    name_latin: str = ""
    script: str = "latin"
    dob_parts: tuple = (None, None, None)

    def prepare(self) -> "Record":
        self.name_latin, self.script = to_latin(self.name or "")
        self.dob_parts = parse_dob(self.dob)
        self.country = norm_country(self.country)
        self.ids = {k.strip().lower(): norm_id(v) for k, v in (self.ids or {}).items() if v and norm_id(v)}
        self.links = [l for l in (self.links or []) if l and str(l).strip()]
        return self

    def as_dict(self):
        d = asdict(self)
        d["dob_parts"] = list(self.dob_parts)
        return d


_DOB_PATTERNS = [
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$"), ("y", "m", "d")),
    (re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$"), ("d", "m", "y")),
    (re.compile(r"^(\d{4})-(\d{1,2})$"), ("y", "m")),
    (re.compile(r"^(\d{4})$"), ("y",)),
    # added in version 5; none of the benchmark data uses these forms
    (re.compile(r"^(\d{4})[/.](\d{1,2})[/.](\d{1,2})$"), ("y", "m", "d")),
    (re.compile(r"^(\d{4})(\d{2})(\d{2})$"), ("y", "m", "d")),
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})[T ][0-9:.+\-Z]*$"), ("y", "m", "d")),
    (re.compile(r"^(\d{1,2})[/.-](\d{4})$"), ("m", "y")),
]
_MONTHS = {m: i + 1 for i, ms in enumerate((
    "jan janv january janvier enero januar", "feb fev fevr february fevrier febrero februar",
    "mar mars march marzo marz", "apr avr april avril abril", "may mai mayo",
    "jun juin june junio juni", "jul juil july juillet julio juli", "aug aou aout august agosto",
    "sep sept september septembre septiembre", "oct october octobre octubre oktober",
    "nov november novembre noviembre", "dec december decembre diciembre dezember")) for m in ms.split()}


def _month_words(s: str):
    """'2 May 1980', 'May 2, 1980', '2-mai-1980', 'May 1980' (English, French, Spanish, German)."""
    t = normalize(s).replace(",", " ").replace("-", " ").replace("/", " ").replace(".", " ").split()
    nums = [int(x) for x in t if x.isdigit()]
    mons = [_MONTHS[x] for x in t if x in _MONTHS]
    words = [x for x in t if not x.isdigit()]
    if len(mons) != 1 or len(words) != 1 or not nums:
        return None
    y = next((n for n in nums if n >= 1000), None)
    d = next((n for n in nums if n < 1000), None)
    return (y, mons[0], d)


def parse_dob(s) -> tuple:
    """(year, month, day), each None when not given. Accepts YYYY-MM-DD, DD/MM/YYYY, YYYY-MM, YYYY."""
    if s is None:
        return (None, None, None)
    s = str(s).strip()
    for rx, order in _DOB_PATTERNS:
        m = rx.match(s)
        if m:
            vals = dict(zip(order, (int(g) for g in m.groups())))
            return _valid(vals.get("y"), vals.get("m"), vals.get("d"))
    if s and any(c.isalpha() for c in s) and len(s) <= 40:
        got = _month_words(s)
        if got:
            return _valid(*got)
    return (None, None, None)


def _valid(y, mo, d):
    """Drop what cannot be a date: a month outside 1-12 (keep the year), a day past the
    month's end (keep year and month)."""
    if mo is not None and not 1 <= mo <= 12:
        return (y, None, None)
    if d is not None and not 1 <= d <= 31:
        d = None
    if d is not None and mo is not None and y is not None and d > calendar.monthrange(y, mo)[1]:
        d = None
    return (y, mo, d)


def norm_id(v) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", str(v)).upper()


def norm_country(v) -> str | None:
    if v is None:
        return None
    v = normalize(str(v))
    return v or None


def norm_text_tokens(v) -> set:
    return set(normalize(v or "").replace("-", " ").replace("'", " ").split()) if v else set()


FIELDS = ("id", "source", "name", "dob", "country", "ids", "address", "role", "links")


def records_from_rows(rows: list[dict]) -> list[Record]:
    """Rows with keys id, source, name, dob, country, address, role, links ('; '-separated)
    and any number of id_<type> columns."""
    from .safety import MAX_FIELD, MAX_IDS, MAX_LINKS, MAX_NAME, clip
    out = []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            raise ValueError(f"record {i + 1} is not a set of named fields")
        ids = {clip(k[3:], 50): clip(v, MAX_FIELD) for k, v in r.items()
               if isinstance(k, str) and k.startswith("id_") and v}
        if isinstance(r.get("ids"), dict):
            ids.update({clip(k, 50): clip(v, MAX_FIELD) for k, v in r["ids"].items() if v})
        ids = dict(list(ids.items())[:MAX_IDS])
        links = r.get("links") or []
        if isinstance(links, str):
            links = [x.strip() for x in links.split(";") if x.strip()]
        links = [clip(x, MAX_FIELD) for x in links[:MAX_LINKS]]
        out.append(Record(id=clip(r.get("id") or f"r{i}", MAX_FIELD), source=clip(r.get("source") or "S", 100),
                          name=clip(r.get("name") or "", MAX_NAME), dob=clip(r.get("dob"), 40) or None,
                          country=clip(r.get("country"), 100) or None, ids=ids,
                          address=clip(r.get("address"), MAX_FIELD) or None,
                          role=clip(r.get("role"), MAX_FIELD) or None, links=links).prepare())
    return out


HEADER_ALIASES = {"date_of_birth": "dob", "birth_date": "dob", "birthdate": "dob", "full_name": "name",
                  "record_id": "id"}


def decode(data: bytes) -> tuple[str, str]:
    """Bytes to text: a byte-order mark decides (UTF-8, UTF-16); otherwise UTF-8, and if that
    fails, Windows-1252 (Excel's usual export in Western Europe). Returns (text, encoding)."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace"), "utf-16"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace"), "cp1252"


def rows_from_text(text: str) -> list[dict]:
    """CSV text to rows. The separator (comma, semicolon, tab or bar) is read from the header
    line; header names are trimmed and lower-cased, so 'Name ' and 'NAME' both mean name.
    Windows, Unix and old Mac line endings all work."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff").strip("\n")
    if not text.strip():
        return []
    first = text.split("\n", 1)[0]
    counts = {d: _outside_quotes(first).count(d) for d in (",", ";", "\t", "|")}
    delim = max(counts, key=lambda d: (counts[d], d == ","))
    rd = csv.reader(io.StringIO(text), delimiter=delim)
    head = [_header(h) for h in next(rd)]
    rows = []
    for vals in rd:
        if not any(v.strip() for v in vals):
            continue                     # blank line
        rows.append({h: (vals[i] if i < len(vals) else None) for i, h in enumerate(head) if h})
    return rows


def _outside_quotes(line: str) -> str:
    return re.sub(r'"[^"]*"', "", line)


def _header(h: str) -> str:
    h = re.sub(r"\s+", "_", (h or "").strip().lower())
    return HEADER_ALIASES.get(h, h)


def check_ids(records: list[Record]) -> None:
    """Two records with the same id would be merged silently; refuse instead."""
    seen, dup = set(), []
    for r in records:
        if r.id in seen and r.id not in dup:
            dup.append(r.id)
        seen.add(r.id)
    if dup:
        more = f" and {len(dup) - 5} more" if len(dup) > 5 else ""
        raise ValueError("these record ids appear more than once: " + ", ".join(dup[:5]) + more)


def load_records(path: str) -> list[Record]:
    with open(path, "rb") as fh:
        text, _ = decode(fh.read())
    if path.lower().endswith(".json"):
        recs = records_from_rows(json.loads(text))
    else:
        rows = rows_from_text(text)
        if rows and "name" not in rows[0]:
            raise ValueError("the file needs a column called name (found: " + ", ".join(list(rows[0])[:8]) + ")")
        recs = records_from_rows(rows)
    check_ids(recs)
    return recs


def iter_rows(path: str):
    """CSV rows one at a time, for files too large to hold as Python dicts (large mode). Same
    rules as rows_from_text: encoding from a byte-order mark, else UTF-8, else Windows-1252;
    separator from the header line; header names trimmed, lower-cased and given their aliases;
    blank lines skipped. Refuses a file with no name column and a repeated record id."""
    with open(path, "rb") as fh:
        head = fh.read(1 << 16)
    if head.startswith(b"\xef\xbb\xbf"):
        enc = "utf-8-sig"
    elif head.startswith((b"\xff\xfe", b"\xfe\xff")):
        enc = "utf-16"
    else:
        enc = "utf-8"
        try:                                 # one pass to check that the whole file is UTF-8
            with open(path, encoding="utf-8") as fh:
                for _ in iter(lambda: fh.read(1 << 20), ""):
                    pass
        except UnicodeDecodeError:
            enc = "cp1252"
    with open(path, encoding=enc, errors="replace", newline="") as fh:
        first = fh.readline().replace("\r", "").rstrip("\n").lstrip("\ufeff")
        counts = {d: _outside_quotes(first).count(d) for d in (",", ";", "\t", "|")}
        delim = max(counts, key=lambda d: (counts[d], d == ","))
        cols = [_header(h) for h in next(csv.reader([first], delimiter=delim))]
        if "name" not in cols:
            raise ValueError("the file needs a column called name (found: " + ", ".join(cols[:8]) + ")")
        seen = set()
        for vals in csv.reader(fh, delimiter=delim):
            if not any(v.strip() for v in vals):
                continue
            row = {h: (vals[i] if i < len(vals) else None) for i, h in enumerate(cols) if h}
            rid = row.get("id")
            if rid:
                if rid in seen:
                    raise ValueError(f"the record id {rid[:60]} appears more than once")
                seen.add(rid)
            yield row


def load_sources(path: str) -> list[Source]:
    """A JSON list of sources. Unknown keys are refused with their names, rather than
    passed on."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError("sources file must hold a JSON list")
    known = set(Source.__dataclass_fields__)
    out = []
    for s in data:
        if not isinstance(s, dict) or "id" not in s:
            raise ValueError("each source needs at least an id")
        bad = sorted(set(s) - known)
        if bad:
            raise ValueError("unknown source fields: " + ", ".join(bad))
        out.append(Source(**s))
    return out
