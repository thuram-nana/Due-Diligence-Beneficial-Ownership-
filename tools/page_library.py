# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Which parts of Python's library the page needs: everything our code, Pyodide and Python's
own start-up import, directly or through each other, also inside functions.

    python tools/page_library.py python_stdlib.zip app.json   ->  {"path": "source", ...} on standard output"""
import ast
import json
import re
import sys
import zipfile

START = ["site", "os", "codecs", "io", "abc", "runpy", "warnings", "traceback", "encodings", "linecache", "tokenize", "collections.abc", "zipimport", "importlib.metadata"]
ENCODINGS = {"__init__", "aliases", "ascii", "latin_1", "cp1252", "cp437", "utf_8", "utf_8_sig", "utf_16", "utf_16_le", "utf_16_be", "utf_32", "utf_32_le", "utf_32_be",
             "idna", "punycode", "unicode_escape", "raw_unicode_escape", "undefined", "charmap", "iso8859_1"}
# asked for only by parts nobody reaches in a page: help(), the debugger, other programs, web servers
NEVER = {"pydoc", "pdb", "doctest", "unittest", "multiprocessing", "_pyrepl", "tkinter", "webbrowser", "http.server", "xmlrpc", "wsgiref", "smtplib", "ftplib", "ctypes",
         "_pyio", "pickletools", "optparse", "distutils", "test", "turtle"}


def main(library, app):
    z = zipfile.ZipFile(library)
    text = {n: z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".py")}
    where = {}
    for n in text:
        m = n[:-3].replace("/", ".")
        where[m[:-9] if m.endswith(".__init__") else m] = n

    def asks(source, module, package):
        out = set()
        try:
            tree = ast.parse(source)
        except SyntaxError:                  # newer Python than ours: its import lines are enough
            tree = ast.parse("\n".join(x.strip() for x in re.findall(r"^[ \t]*(?:import [\w., ]+|from [\w.]+ import [\w, ]+)$", source, re.M)))
        for x in ast.walk(tree):
            if isinstance(x, ast.Import):
                out |= {a.name for a in x.names}
            elif isinstance(x, ast.ImportFrom):
                base = x.module or ""
                if x.level:
                    up = (module if package else module.rpartition(".")[0]).split(".")
                    up = up[:len(up) - (x.level - 1)]
                    base = ".".join([*up, *([base] if base else [])])
                out |= {base, *(f"{base}.{a.name}" for a in x.names)}
        return out
    want = [m for s in json.load(open(app, encoding="utf-8")).items() if s[0].endswith(".py") for m in asks(s[1], "app", False)]
    want += START + [m for m in where if m.split(".")[0] in ("pyodide", "_pyodide", "pyodide_js")] + [f"encodings.{e}" for e in ENCODINGS]
    got = set()
    while want:
        m = want.pop()
        if any(m == n or m.startswith(n + ".") for n in NEVER) or (m.startswith("encodings.") and m.split(".")[1] not in ENCODINGS):
            continue
        parts = m.split(".")
        for i in range(1, len(parts) + 1):
            k = ".".join(parts[:i])
            if k in where and k not in got:
                got.add(k)
                want += asks(text[where[k]], k, where[k].endswith("__init__.py"))
    got |= {m for m in where if m.startswith("_sysconfigdata")}
    json.dump({where[m]: text[where[m]] for m in sorted(got)}, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
