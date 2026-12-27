# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Read files that someone else made: CSV, Excel (.xlsx), JSON and JSON Lines.

Every reader returns a Table (columns, rows, and where each row stands in the file) or,
for ownership data, the list of statements. Files are treated as hostile: sizes are
capped, archives are checked before they are unpacked, and XML with a document type is
refused, which closes entity attacks."""
from __future__ import annotations

import csv
import io
import json
import math
import re
import struct
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from xml.etree import ElementTree

from .util import AppError

MAX_FILE = 50_000_000
MAX_ROWS = 20_000
MAX_COLUMNS = 200
MAX_CELL = 5_000
MAX_UNZIPPED = 300_000_000
MAX_JSON_DEPTH = 60
HIDDEN = re.compile("[\u00ad\u200b\u202a-\u202e\u2060-\u2069\ufeff]")      # invisible, and able to change how a name looks
csv.field_size_limit(10_000_000)


@dataclass
class Table:
    columns: list                       # header names as written, made unique
    rows: list                          # each a list of texts (or None), one per column
    where: list                         # each row's place, e.g. {"row": 2} as a spreadsheet counts
    reading: dict = field(default_factory=dict)      # how the file was read
    notes: list = field(default_factory=list)        # [code, params] for the person


def sniff(name: str, data: bytes) -> str:
    """csv | xlsx | bods | json, from the content first and the name second."""
    if len(data) > MAX_FILE:
        raise AppError("file_too_large", mb=MAX_FILE // 1_000_000)
    if not data.strip():
        raise AppError("file_empty")
    if data[:4] == b"PK\x03\x04":
        return "xlsx"
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise AppError("file_old_excel")
    if data[:5] == b"%PDF-":
        raise AppError("file_pdf")
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head[:1] in (b"[", b"{"):
        items = read_json(data)
        return "bods" if looks_like_bods(items) else "json"
    if not data.startswith((b"\xff\xfe", b"\xfe\xff")):          # a table is text: other control characters mean a picture, a program...
        odd = sum(c < 32 and c not in (9, 10, 12, 13) for c in data[:20_000])
        if b"\x00" in data[:20_000] or odd > len(data[:20_000]) / 200:
            raise AppError("file_unknown")
    return "csv"


# ------------------------------------------------------------------------ text

def decode(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace"), "utf-16"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace"), "windows-1252"


def _unique(head: list) -> list:
    out, seen = [], {}
    for i, h in enumerate(head):
        h = re.sub(r"\s+", " ", str(h or "")).strip()[:120] or f"Column {i + 1}"
        k = h.lower()
        seen[k] = seen.get(k, 0) + 1
        out.append(h if seen[k] == 1 else f"{h} ({seen[k]})")
    return out


def _cell(v):
    if v is None:
        return None
    v = str(v).replace("\x00", "").strip()
    return v[:MAX_CELL] if v else None


def _table(head, body, where, reading) -> Table:
    """Common end of every reader: `body` yields value lists, `where` their places."""
    head = list(head)
    while head and not (head[-1] or "").strip():
        head.pop()
    if not head:
        raise AppError("file_no_header")
    if len(head) > MAX_COLUMNS:
        raise AppError("file_too_many_columns", max=MAX_COLUMNS)
    t = Table(_unique(head), [], [], reading)
    long_rows = hidden = 0
    for vals, place in zip(body, where):
        vals = [_cell(v) for v in vals]
        if not any(vals):
            continue
        if len(vals) > len(head) and any(vals[len(head):]):
            long_rows += 1
        if len(t.rows) >= MAX_ROWS:
            raise AppError("file_too_many_rows", max=MAX_ROWS)
        hidden += any(v and HIDDEN.search(v) for v in vals)
        t.rows.append((vals + [None] * len(head))[:len(head)])
        t.where.append(place)
    if not t.rows:
        raise AppError("file_no_rows")
    if long_rows:
        t.notes.append(["note_long_rows", {"n": long_rows}])
    if hidden:
        t.notes.append(["note_hidden_marks", {"n": hidden}])
    return t


SEPARATORS = (",", ";", "\t", "|")


def _split(text: str, delim: str, most: int | None = None) -> list:
    """Rows of a CSV text. A quotation mark that opens and never closes would swallow the rest
    of the file into one cell without a word, so that is refused."""
    out, before = [], 0
    r = csv.reader(io.StringIO(text), delimiter=delim)
    try:
        for row in r:
            out.append(row)
            if most and len(out) >= most:
                return out
            last, before = before, r.line_num
    except csv.Error as e:
        raise AppError("file_unreadable", detail=str(e)[:200]) from None
    if out and r.line_num - last > 1:
        try:
            tail = "\n".join(text.split("\n")[last:])
            list(csv.reader(io.StringIO(tail), delimiter=delim, strict=True))
        except csv.Error as e:
            if "end of data" in str(e):
                raise AppError("file_open_quote", line=last + 1) from None
    return out


def _separator(text: str) -> str:
    """The mark that splits the first lines into the same number of cells, more than one."""
    best, choice = (0.0, 0), ","
    head = "\n".join(text.split("\n", 60)[:60])
    for d in SEPARATORS:
        try:
            n = [len(r) for r in csv.reader(io.StringIO(head), delimiter=d) if any(c.strip() for c in r)][:50]
        except csv.Error:
            continue
        wide = [x for x in n if x > 1]
        if wide:
            usual = max(set(wide), key=lambda x: (wide.count(x), x))
            score = (wide.count(usual) / len(n), usual)
            if score > best:
                best, choice = score, d
    return choice


def _header(rows: list) -> int | None:
    """Which row holds the column names: the first with something in it, unless it is a title
    or a remark above a wider table."""
    filled = [sum(bool((str(c) if c is not None else "").strip()) for c in r) for r in rows[:60]]
    first = next((i for i, n in enumerate(filled) if n), None)
    if first is None:
        first = next((i for i, r in enumerate(rows) if any((str(c) if c is not None else "").strip() for c in r)), None)
        return first
    later = sorted(n for n in filled[first + 1:] if n)
    usual = later[len(later) // 2] if later else 0
    if usual >= 3 and filled[first] == 1:
        return next((i for i, n in enumerate(filled) if n > 1 and n * 2 >= usual), first)
    return first


def _skipped(t: Table, rows: list, start: int) -> Table:
    above = sum(any((str(c) if c is not None else "").strip() for c in r) for r in rows[:start])
    if above:
        t.notes.append(["note_lines_above", {"n": above}])
    return t


def read_csv(data: bytes, reading: dict | None = None) -> Table:
    """`reading` says how the file was read the first time, so that it is always read the same way again."""
    known = reading or {}
    text, enc = decode(data)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    delim = known.get("separator")
    hint = re.match(r"\n*sep=(.)\n", text)                      # a line Excel understands, which names the separator
    if delim not in SEPARATORS:
        delim = hint.group(1) if hint and hint.group(1) in SEPARATORS else _separator(text)
    rows = _split(text, delim)
    if hint and rows:
        i = next(i for i, r in enumerate(rows) if r)
        rows[i] = []
    start = known["header"] - 1 if isinstance(known.get("header"), int) and 0 < known["header"] <= len(rows) else _header(rows)
    if start is None:
        raise AppError("file_empty")
    t = _table(rows[start], rows[start + 1:], ({"row": start + 2 + i} for i in range(len(rows))),
               {"encoding": enc, "separator": delim, "header": start + 1})
    if "\ufffd" in text:
        t.notes.append(["note_bad_characters", {"n": text.count("\ufffd")}])
    return _skipped(t, rows, start)


# ------------------------------------------------------------------------ JSON

def read_json(data: bytes) -> list:
    """A JSON array, one JSON object, or JSON Lines, as a list of items."""
    text, _ = decode(data)
    try:
        items = json.loads(text, parse_constant=_no_constant)
        items = items if isinstance(items, list) else [items]
    except RecursionError:
        raise AppError("file_unreadable", detail="nested too deeply") from None
    except ValueError as whole:
        items = []
        for i, line in enumerate(text.split("\n")):
            if not line.strip():
                continue
            try:
                items.append(json.loads(line, parse_constant=_no_constant))
            except (ValueError, RecursionError):
                if i == 0:
                    raise AppError("file_unreadable", detail=str(whole)[:200]) from None
                raise AppError("file_bad_line", line=i + 1) from None
    if len(items) > MAX_ROWS * 5:
        raise AppError("file_too_many_rows", max=MAX_ROWS * 5)
    if any(_depth(x) > MAX_JSON_DEPTH for x in items):
        raise AppError("file_unreadable", detail="nested too deeply")
    return items


def _no_constant(name):
    raise ValueError(f"{name} is not JSON")


def _depth(x, limit=MAX_JSON_DEPTH + 1) -> int:
    level, stack = 0, [(x, 1)]
    while stack:
        v, d = stack.pop()
        level = max(level, d)
        if level > limit:
            break
        if isinstance(v, dict):
            stack += [(c, d + 1) for c in v.values()]
        elif isinstance(v, list):
            stack += [(c, d + 1) for c in v]
    return level


def looks_like_bods(items: list) -> bool:
    some = [x for x in items[:20] if isinstance(x, dict)]
    return any("statementId" in x or "statementID" in x or "recordType" in x or "statementType" in x for x in some)


def table_from_json(items: list) -> Table:
    if len(items) == 1 and isinstance(items[0], dict):           # {"results": [ ... ]}, as many services give it
        lists = [v for v in items[0].values() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)]
        if len(lists) == 1:
            items = lists[0]
    if not items or not all(isinstance(x, dict) for x in items):
        raise AppError("json_not_records")
    head = []
    for x in items:
        for k in x:
            if k not in head:
                head.append(k)
        if len(head) > MAX_COLUMNS:
            raise AppError("file_too_many_columns", max=MAX_COLUMNS)

    def flat(v):
        if v is None or isinstance(v, str):
            return v
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, list) and all(not isinstance(i, (dict, list)) for i in v):
            return "; ".join("" if i is None else str(i) for i in v)
        return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
    return _table(head, ([flat(x.get(k)) for k in head] for x in items),
                  ({"item": i + 1} for i in range(len(items))), {})


# ----------------------------------------------------------------------- Excel

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "p": "http://schemas.openxmlformats.org/package/2006/relationships"}
_M = "{%s}" % _NS["m"]
_DATE_IDS = set(range(14, 23)) | {27, 30, 36, 45, 46, 47, 50, 57}


def _xml(z: zipfile.ZipFile, name: str):
    try:
        raw = z.read(name)
    except KeyError:
        return None
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, NotImplementedError, ValueError):
        raise AppError("file_unreadable", detail="damaged Excel file") from None
    said = re.match(rb"(?:\xef\xbb\xbf)?\s*<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._-]+)", raw[:300])
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw or b"\x00" in raw[:4000] or (said and said.group(1).lower() not in (b"utf-8", b"us-ascii", b"ascii", b"iso-8859-1", b"windows-1252")):
        raise AppError("file_unsafe")                            # another encoding could hide a document type from this check
    try:
        return ElementTree.fromstring(raw)
    except (ElementTree.ParseError, ValueError, LookupError):
        raise AppError("file_unreadable", detail="damaged Excel file") from None


def _open_xlsx(data: bytes) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError, struct.error, OverflowError):
        raise AppError("file_unreadable", detail="damaged Excel file") from None
    if len(infos) > 5000 or sum(i.file_size for i in infos) > MAX_UNZIPPED:
        raise AppError("file_unsafe")
    if "xl/workbook.xml" not in z.namelist():
        raise AppError("file_unknown")
    return z


def _sheets(z) -> list:
    wb, rels = _xml(z, "xl/workbook.xml"), _xml(z, "xl/_rels/workbook.xml.rels")
    target = {r.get("Id"): r.get("Target") for r in (rels if rels is not None else [])}
    out = []
    for s in wb.findall("m:sheets/m:sheet", _NS):
        t = target.get(s.get("{%s}id" % _NS["r"]), "")
        path = t.lstrip("/") if t.startswith("/") else "xl/" + t
        if s.get("state", "visible") == "visible" and path in z.namelist():
            out.append((s.get("name") or "Sheet", path))
    return out


def sheet_names(data: bytes) -> list:
    return [n for n, _ in _sheets(_open_xlsx(data))]


def _int(v, other: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return other


def _is_date_format(code: str) -> bool:
    code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", code or "").lower()
    return bool(re.search(r"[yd]|m{3}", code)) or bool(re.search(r"\bm+\b", code) and "h" not in code and "s" not in code and "0" not in code and "#" not in code)


def _column(ref: str) -> int:
    n = 0
    for c in ref or "":
        if not c.isalpha():
            break
        n = n * 26 + ord(c.upper()) - 64
    return n - 1


def read_xlsx(data: bytes, reading: dict | None = None) -> Table:
    known = reading or {}
    sheet = known.get("sheet")
    z = _open_xlsx(data)
    sheets = _sheets(z)
    if not sheets:
        raise AppError("file_no_sheet")
    name, path = next(((n, p) for n, p in sheets if n == sheet), sheets[0]) if sheet else sheets[0]
    strings = []
    sst = _xml(z, "xl/sharedStrings.xml")
    if sst is not None:
        for si in sst.findall("m:si", _NS):
            strings.append("".join(t.text or "" for t in si.iter(_M + "t")
                                   ) if si.find("m:rPh", _NS) is None else
                           "".join(t.text or "" for r in si.findall("m:r", _NS) for t in r.findall("m:t", _NS)))
    dates, percents, empty_formulas = set(), set(), 0
    styles = _xml(z, "xl/styles.xml")
    if styles is not None:
        custom = {_int(f.get("numFmtId")): f.get("formatCode", "") for f in styles.findall("m:numFmts/m:numFmt", _NS)}
        for i, xf in enumerate(styles.findall("m:cellXfs/m:xf", _NS)):
            nid = _int(xf.get("numFmtId"))
            if nid in _DATE_IDS or (nid in custom and _is_date_format(custom[nid])):
                dates.add(i)
            if nid in (9, 10) or "%" in custom.get(nid, ""):
                percents.add(i)
    wb = _xml(z, "xl/workbook.xml")
    pr = wb.find("m:workbookPr", _NS)
    base = datetime(1904, 1, 1) if pr is not None and pr.get("date1904") in ("1", "true") else datetime(1899, 12, 30)

    def value(c):
        kind = c.get("t", "n")
        if kind == "inlineStr":
            return "".join(t.text or "" for t in c.iter(_M + "t"))
        v = c.find("m:v", _NS)
        if v is None or v.text is None:
            return None
        if kind == "s":
            i = int(v.text) if v.text.isdigit() else -1
            return strings[i] if 0 <= i < len(strings) else None
        if kind == "b":
            return "true" if v.text == "1" else "false"
        if kind in ("str", "d"):
            return v.text
        if kind == "e":
            return None
        try:
            x = float(v.text)
        except ValueError:
            return v.text
        if not math.isfinite(x):
            return v.text
        if _int(c.get("s")) in dates and 0 < x < 2958466 - 1462:
            d = base + timedelta(days=x)
            return d.strftime("%Y-%m-%d") if x == int(x) else d.strftime("%Y-%m-%d %H:%M")
        if _int(c.get("s")) in percents:
            return f"{round(x * 100, 6):g}%"
        return str(int(x)) if x == int(x) and abs(x) < 1e15 else repr(x)

    ws = _xml(z, path)
    grid, places = [], []
    for i, row in enumerate(ws.findall("m:sheetData/m:row", _NS)):
        if i > MAX_ROWS + 100:
            raise AppError("file_too_many_rows", max=MAX_ROWS)
        vals = []
        for j, c in enumerate(row.findall("m:c", _NS)):
            k = _column(c.get("r")) if c.get("r") else j
            if k < 0 or k >= MAX_COLUMNS * 5:
                continue
            vals += [None] * (k + 1 - len(vals))
            vals[k] = value(c)
            if vals[k] is None and c.find("m:f", _NS) is not None:
                empty_formulas += 1
        grid.append(vals)
        places.append({"sheet": name, "row": _int(row.get("r"), i + 1)})
    start = next((i for i, p in enumerate(places) if p["row"] == known.get("header")), None) or _header(grid)
    if start is None:
        raise AppError("file_empty")
    t = _table(grid[start], grid[start + 1:], places[start + 1:], {"sheet": name, "header": places[start]["row"], "sheets": [n for n, _ in sheets]})
    _skipped(t, grid, start)
    if empty_formulas:
        t.notes.append(["note_empty_formulas", {"n": empty_formulas}])
    return t


def read_table(fmt: str, data: bytes, reading: dict | None = None) -> Table:
    if fmt == "csv":
        return read_csv(data, reading)
    if fmt == "xlsx":
        return read_xlsx(data, reading)
    if fmt == "json":
        return table_from_json(read_json(data))
    raise AppError("file_unknown")
