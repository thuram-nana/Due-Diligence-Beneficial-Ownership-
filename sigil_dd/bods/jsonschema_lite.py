# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The part of JSON Schema 2020-12 that the ownership data standard uses, and nothing more.

Kept small so the app needs no installed package. The tests compare it, statement by
statement, with the well-known `jsonschema` library on the standard's own examples and
on thousands of damaged copies of them. An unknown keyword raises an error instead of
being passed over."""
from __future__ import annotations

import json
import re
from datetime import date
from functools import lru_cache

_IGNORED = {"$id", "$schema", "$comment", "$defs", "title", "description", "version", "codelist", "openCodelist", "propertyOrder",
            "then", "else"}
_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool}


def _is(value, kind: str) -> bool:
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "null":
        return value is None
    return isinstance(value, _TYPES[kind])


@lru_cache(maxsize=512)
def _rx(p):
    return re.compile(p)


_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d:([0-5]\d|60)(\.\d+)?(z|[+-]([01]\d|2[0-3]):[0-5]\d)", re.I)


def _date(s) -> bool:
    try:
        return bool(re.fullmatch(r"\d{4}-\d\d-\d\d", s, re.A)) and bool(date.fromisoformat(s))
    except ValueError:
        return False


def _format(name: str, s: str) -> bool:
    if name == "date":
        return _date(s)
    if name == "date-time":
        return len(s) > 11 and s[10] in "Tt" and _date(s[:10]) and bool(_TIME.fullmatch(s[11:]))
    if name == "uri":
        return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9+.\-]*:[^\s<>\"{}|\\^`]+", s))
    raise ValueError(f"format {name} is not supported")


class Schemas:
    def __init__(self, documents: list):
        self.docs = {d["$id"]: d for d in documents}

    def _resolve(self, ref: str, root: str):
        base, _, path = ref.partition("#")
        root = base or root
        node = self.docs[root]
        for part in [x for x in path.split("/") if x]:
            node = node[part.replace("~1", "/").replace("~0", "~")]
        return node, root

    def errors(self, value, schema: dict, root: str, path: tuple = ()) -> list:
        """[(path, keyword, detail)] in the order found."""
        out = []
        for key, want in schema.items():
            if key in _IGNORED:
                continue
            if key == "$ref":
                node, r = self._resolve(want, root)
                out += self.errors(value, node, r, path)
            elif key == "type":
                kinds = want if isinstance(want, list) else [want]
                if not any(_is(value, k) for k in kinds):
                    out.append((path, "type", " or ".join(kinds)))
            elif key == "enum":
                if value not in want:
                    out.append((path, "enum", value))
            elif key == "const":
                if value != want or isinstance(value, bool) != isinstance(want, bool):
                    out.append((path, "const", want))
            elif key == "required":
                if isinstance(value, dict):
                    out += [(path, "required", k) for k in want if k not in value]
            elif key == "properties":
                if isinstance(value, dict):
                    for k, sub in want.items():
                        if k in value:
                            out += self.errors(value[k], sub, root, path + (k,))
            elif key == "items":
                if isinstance(value, list):
                    for i, v in enumerate(value):
                        out += self.errors(v, want, root, path + (i,))
            elif key == "allOf":
                for sub in want:
                    out += self.errors(value, sub, root, path)
            elif key == "anyOf":
                if all(self.errors(value, sub, root, path) for sub in want):
                    out.append((path, "anyOf", [list(s.values())[0] for s in want]))
            elif key == "oneOf":
                fits = sum(not self.errors(value, sub, root, path) for sub in want)
                if fits != 1:
                    out.append((path, "oneOf", fits))
            elif key == "not":
                if not self.errors(value, want, root, path):
                    out.append((path, "not", None))
            elif key == "if":
                branch = "else" if self.errors(value, want, root, path) else "then"
                if branch in schema:
                    out += self.errors(value, schema[branch], root, path)
            elif key == "minLength":
                if isinstance(value, str) and len(value) < want:
                    out.append((path, "minLength", want))
            elif key == "maxLength":
                if isinstance(value, str) and len(value) > want:
                    out.append((path, "maxLength", want))
            elif key == "minimum":
                if _is(value, "number") and value < want:
                    out.append((path, "minimum", want))
            elif key == "maximum":
                if _is(value, "number") and value > want:
                    out.append((path, "maximum", want))
            elif key == "minProperties":
                if isinstance(value, dict) and len(value) < want:
                    out.append((path, "minProperties", want))
            elif key == "pattern":
                if isinstance(value, str) and not _rx(want).search(value):
                    out.append((path, "pattern", want))
            elif key == "format":
                if isinstance(value, str) and not _format(want, value):
                    out.append((path, "format", want))
            else:
                raise ValueError(f"JSON Schema keyword {key} is not supported")
        return out


def load(paths: list) -> Schemas:
    docs = []
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            docs.append(json.load(fh))
    return Schemas(docs)
