# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Start the app on this computer:  python -m sigil_dd"""
from __future__ import annotations

import argparse
import os
import sys
import webbrowser

from . import __version__


def default_folder() -> str:
    home = os.path.expanduser("~")
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
    elif sys.platform == "darwin":
        base = os.path.join(home, "Library", "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
    return os.path.join(base, "SIGIL Due Diligence")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="sigil-dd", description="SIGIL Due Diligence: who is who, and who owns what. Runs on this computer only.")
    p.add_argument("--folder", default=default_folder(), help="where investigations are kept (default: %(default)s)")
    p.add_argument("--port", type=int, default=8714, help="port on this computer (default: %(default)s; the next free one is taken)")
    p.add_argument("--no-browser", action="store_true", help="print the link without opening it")
    p.add_argument("--check", metavar="FILE", help="check an investigation file's history and stored files, then stop")
    p.add_argument("--version", action="version", version=f"SIGIL Due Diligence {__version__}")
    a = p.parse_args(argv)
    if sys.version_info < (3, 10):
        print("SIGIL Due Diligence needs Python 3.10 or newer.", file=sys.stderr)
        return 2
    if a.check:
        return check(a.check)
    from .api import Api
    from .server import serve
    from .workspace import Workspace
    ws = Workspace(a.folder)
    httpd, link = serve(Api(ws), a.port)
    print(f"SIGIL Due Diligence {__version__}\nOpen this link on this computer. It works until you stop the app:\n\n  {link}\n\n"
          f"Investigations are kept in {a.folder}\nPress Ctrl+C to stop.", flush=True)
    if not a.no_browser:
        webbrowser.open(link)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
        ws.close()
    return 0


def check(path: str) -> int:
    from .store import CaseFile
    from .util import AppError
    try:
        case = CaseFile.open(path)
    except (AppError, OSError) as e:
        print(f"Not opened: {getattr(e, 'code', e)}")
        return 1
    v = case.verify()
    print(f"{case.meta('case')['title']}\nEntries: {v['entries']}\nLast fingerprint: {v['head']}\nHistory and files: {'intact' if v['ok'] else 'DO NOT AGREE'}")
    for x in v["problems"]:
        print(f"  {x['what']}: {x['at']}")
    case.close()
    return 0 if v["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
