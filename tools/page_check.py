# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Does the page that runs without a server carry everything it can be asked for?

    python tools/page_check.py dist/page
    python tools/page_check.py dist/SIGIL-Due-Diligence.html

The build runs this and stops when something is missing. It follows the page's own files, from
index.html to the program it loads, so it looks at what a browser gets. Then it asks three things:
is every file of the engine and the app there, unchanged; does every import in them, also one inside
a function that is reached only by large or unusual files, find its module; and is the part of
Python's library they need there too."""
import ast
import base64
import gzip
import importlib.util
import json
import os
import re
import sys

from page_library import NEVER

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEFT_OUT = re.compile(r"^sigil_dd/static/|^sigil_dd/(server|__main__)\.py$|\.md$")       # the local server and what it serves; see build-page.mjs
ABSENT = NEVER | {"numpy"}              # numpy: only the engine's mode for millions of records, which the app does not use

NOT_USED = {("engine/ddlink/cli.py", "bench.synth")}      # a benchmark on the command line, which is not part of the engine's code here


def ours(root: str = ROOT) -> dict:
    """{name: text} of every file that belongs in the page."""
    out = {}
    for top in ("engine", "sigil_dd"):
        for d, dirs, names in os.walk(os.path.join(root, top)):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for n in names:
                name = os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
                if not LEFT_OUT.search(name):
                    with open(os.path.join(d, n), encoding="utf-8", newline="") as fh:
                        out[name] = fh.read()
    return out


def loaded(folder: str) -> tuple:
    """The program and the library that this page loads, found the way a browser finds them."""
    def text(name):
        with open(os.path.join(folder, name), encoding="utf-8", newline="") as fh:
            return fh.read()

    def named(where, pattern):
        got = re.search(pattern, text(where))
        if not got:
            raise SystemExit(f"{where}: no file like {pattern}")
        return got.group(1)
    page = named("index.html", r'src="(page[\w-]*\.js)"')
    runtime = named(named(page, r'"(worker-\w+\.js)"'), r'\./(runtime-\w+\.js)')
    if named(page, r'"\./(runtime-\w+\.js)"') != runtime:
        raise SystemExit("the page and its worker load different programs")
    parts = json.loads(text(named(runtime, r'"(parts-\w+\.json)"')))
    return json.loads(text(parts["app"])), json.loads(text("py/stdlib.json"))


def part(html: str, name: str) -> str:
    got = re.search(rf'<script [^>]*id="part-{re.escape(name)}">([^<]*)</script>', html)
    if not got:
        raise SystemExit(f"the file has no part {name}")
    return gzip.decompress(base64.b64decode(got.group(1))).decode("utf-8")


def unpacked(path: str) -> tuple:
    """The program and the library inside the app as one file."""
    with open(path, encoding="utf-8", newline="") as fh:
        html = fh.read()
    return json.loads(part(html, "app.json")), json.loads(part(html, "library.json"))


def reaches(path: str) -> list:
    """What the one file would load from outside itself, in words. Its own rules must forbid all of it, and it must not try."""
    with open(path, encoding="utf-8", newline="") as fh:
        html = fh.read()
    head = html[:html.index("<style>")]
    rules = re.search(r'Security-Policy" content="([^"]*)"', head).group(1)
    out = [f"the file's rules lack: {x}" for x in ("default-src 'none'", "connect-src 'none'", "form-action 'none'", "base-uri 'none'", "worker-src blob:") if x not in rules]
    out += [f"the file's rules let in {x}" for x in re.findall(r"https?:|\*", rules)]
    bare = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.S)
    return out + [f"the file names another one: {x.group(0)[:80]}" for x in re.finditer(r"""(?:src|href)=["'](?!data:)|url\(["']?(?!data:)|@import""", bare)]


def module(name: str) -> str:
    m = re.sub(r"^engine/|\.py$", "", name).replace("/", ".")
    return m[:-9] if m.endswith(".__init__") else m


def imports(source: str, name: str) -> set:
    """Every module a file imports, at the top or inside a function, as {(module, names)}."""
    here, out = module(name), set()
    package = here if name.endswith("__init__.py") else here.rpartition(".")[0]
    for x in ast.walk(ast.parse(source)):
        if isinstance(x, ast.Import):
            out |= {(a.name, ()) for a in x.names}
        elif isinstance(x, ast.ImportFrom):
            up = package.split(".")
            base = ".".join([*up[:len(up) - (x.level - 1)], *([x.module] if x.module else [])]) if x.level else x.module
            out.add((base, tuple(a.name for a in x.names)))
    return out


def missing(app: dict, library: dict, root: str = ROOT) -> list:
    """What the page lacks, in words. Empty when nothing does."""
    out = []
    for name, body in ours(root).items():
        if name not in app:
            out.append(f"{name} is not in the page")
        elif app[name] != body:
            out.append(f"{name} is not the same in the page")
    here = {module(n): n for n in app if n.endswith(".py")}
    tops = {m.split(".")[0] for m in here} | {"sigil_dd", "ddlink", "namevariants"}
    lib = {re.sub(r"\.__init__$", "", n[:-3].replace("/", ".")) for n in library if n.endswith(".py")}
    for name, body in app.items():
        if not name.endswith(".py"):
            continue
        for base, names in imports(body, name):
            if (name, base) in NOT_USED:
                continue
            top = base.split(".")[0]
            if top in tops:
                if base not in here:
                    out.append(f"{name} imports {base}, which is not in the page")
                else:                                   # from . import a, b: each is a module, or a name inside the package
                    inside = app[here[base]]
                    out += [f"{name} imports {base}.{n}, which is not in the page" for n in names
                            if n != "*" and f"{base}.{n}" not in here and not re.search(rf"\b{re.escape(n)}\b", inside)]
            elif top not in ABSENT and base not in ABSENT and base not in lib and top != "__future__":
                try:
                    spec = importlib.util.find_spec(base)
                except (ImportError, ValueError):
                    spec = None
                if spec is None or (spec.origin or "").endswith(".py"):      # the others are compiled into Python itself
                    out.append(f"{name} imports {base}, which is not in the page's Python")
    return sorted(set(out))


if __name__ == "__main__":
    program, python = (unpacked if sys.argv[1].endswith(".html") else loaded)(sys.argv[1])
    lacks = missing(program, python)
    print("\n".join(lacks) if lacks else f"nothing missing: {len(program)} files of the app and its engine, {len(python)} of Python's library")
    sys.exit(bool(lacks))
