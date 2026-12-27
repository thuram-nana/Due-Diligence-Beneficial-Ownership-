# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Pack the app for someone else to run:  python tools/make_zip.py OUT.zip
The same files always give the same ZIP. Legal drafts and working files stay out. The app as one file, which
`node build.mjs page PYODIDE_FOLDER` makes, goes to the top, and an old one is refused."""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import page_check  # noqa: E402
from sigil_dd import __version__  # noqa: E402

TOP = f"SIGIL-Due-Diligence-{__version__}"
ONE = "SIGIL-Due-Diligence.html"
KEEP = ("START-HERE.txt", "README.md", "LICENSE", "NOTICE", "COPYRIGHT.md", "TRADEMARKS.md", "THIRD_PARTY_NOTICES.md", "CHANGELOG.md", "SECURITY.md", "CONTRIBUTING.md", "DCO.txt",
        "GOVERNANCE.md", "CODE_OF_CONDUCT.md", "LICENSES", "start.sh", "start.command", "start.bat", "pyproject.toml", "engine", "sigil_dd", "web", "tests", "tools", "docs")
SKIP = {"node_modules", "__pycache__", ".pytest_cache"}


def files():
    for k in KEEP:
        p = os.path.join(ROOT, k)
        if os.path.isfile(p):
            yield k
        for d, dirs, names in os.walk(p):
            dirs[:] = sorted(x for x in dirs if x not in SKIP)
            for n in sorted(names):
                if not n.endswith((".pyc", ".sdd")):
                    yield os.path.relpath(os.path.join(d, n), ROOT)


def main(out):
    page = os.path.join(ROOT, "dist", ONE)
    old = page_check.missing(*page_check.unpacked(page)) or page_check.reaches(page)
    if old:
        raise SystemExit(f"{ONE} does not match the source, so build it again: {old[0]}")
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in [os.path.join("dist", ONE), *files()]:
            info = zipfile.ZipInfo(f"{TOP}/{f.removeprefix('dist' + os.sep)}".replace(os.sep, "/"), (2026, 12, 25, 0, 0, 0))
            info.external_attr = (0o755 if f.endswith((".sh", ".command")) else 0o644) << 16
            with open(os.path.join(ROOT, f), "rb") as fh:
                z.writestr(info, fh.read(), zipfile.ZIP_DEFLATED, 9)
            n += 1
    print(f"{out}: {n} files, {os.path.getsize(out):,} bytes")


if __name__ == "__main__":
    main(sys.argv[1])
