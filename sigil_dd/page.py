# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The same program inside a web page, where Python itself runs in the browser (Pyodide).
There is no server: the page's screens call `call()` directly, and nothing leaves the page."""
from __future__ import annotations

import json
import sys
import traceback

from . import matching
from .api import Api, Request
from .util import AppError
from .workspace import Workspace

_api: Api | None = None
matching.MAX_RECORDS = 5_000    # measured: 5,000 take half a minute and 500 MB on a computer, 10,000 take four times as long and twice the memory


def start(folder: str) -> None:
    global _api
    _api = Api(Workspace(folder, inline_jobs=True), mode="page")


def refresh(cid: str) -> None:
    """Another tab changed this investigation: let go of the file, so that the new one is read."""
    _api.ws.let_go(cid)


def row(cid: str) -> str:
    """What the list says of one investigation, or why it cannot be opened."""
    try:
        return json.dumps(_api.ws.row(cid), ensure_ascii=False)
    except AppError as e:
        return json.dumps({"id": cid, "title": cid, "problem": e.code})


def away(rows: str) -> None:
    """The investigations that the browser keeps and that are not in memory now, each as the list shows it."""
    _api.ws.away = json.loads(rows)


def call(method: str, path: str, query: str, body, who: str) -> list:
    """[status, type, file name, bytes]"""
    data = bytes(body.to_py()) if hasattr(body, "to_py") else bytes(body or b"")
    try:
        q = {k: str(v) for k, v in json.loads(query or "{}").items() if v is not None and v != ""}
        r = _api.handle(Request(method, path, q, data, who))
        return [r.status, r.type, r.file_name or "", r.body]
    except MemoryError:                     # the change was rolled back
        return [507, "application/json", "", b'{"error":"no_memory","params":{}}']
    except Exception:                       # noqa: BLE001  (the page shows a plain message; the trace goes to its console)
        traceback.print_exc(file=sys.stderr)
        return [500, "application/json", "", b'{"error":"internal","params":{}}']
