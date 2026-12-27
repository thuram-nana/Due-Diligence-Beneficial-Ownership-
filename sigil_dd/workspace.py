# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The folder of investigations, files waiting to be imported, and running jobs."""
from __future__ import annotations

import io
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from functools import cached_property

from . import casework, matching
from .store import CaseFile
from .util import AppError, now

_ID = re.compile(r"^[a-z0-9]{12}$")
MAX_WAITING = 8
MAX_IMPORT = 500_000_000


class Workspace:
    def __init__(self, folder: str, inline_jobs: bool = False):
        self.folder, self.inline = folder, inline_jobs
        os.makedirs(folder, mode=0o700, exist_ok=True)
        self.open_files: dict = {}
        self.waiting: dict = {}
        self.jobs: dict = {}
        self.aside: dict = {}               # the guide's own example: in a folder of its own that goes away with the app, never in the person's list
        self.away: dict = {}                # in a web page: investigations that the browser keeps but that are not in memory, each as the list shows it
        self.lock, self.guide_lock = threading.RLock(), threading.Lock()

    def close(self) -> None:
        """When the app stops: every file is closed, and the guide's own example goes."""
        for cid in list(self.open_files):
            self.let_go(cid)
        if "_drawer" in self.__dict__:
            self._drawer.cleanup()

    # ------------------------------------------------------------------ files
    def _path(self, cid: str) -> str:
        if not isinstance(cid, str) or not _ID.match(cid):
            raise AppError("not_found", 404)
        return os.path.join(self._drawer.name if cid in self.aside else self.folder, cid + ".sdd")

    @cached_property
    def _drawer(self):
        return tempfile.TemporaryDirectory(prefix="sigil-dd-guide-", ignore_cleanup_errors=True)

    def _new_id(self) -> str:
        return "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(12))

    def case(self, cid: str) -> CaseFile:
        with self.lock:
            path = self._path(cid)
            if cid not in self.open_files:
                if not os.path.isfile(path):
                    raise AppError("not_found", 404)
                self.open_files[cid] = CaseFile.open(path)
            return self.open_files[cid]

    def list(self) -> list:
        out = []
        for name in sorted(os.listdir(self.folder)):
            cid, ext = os.path.splitext(name)
            if ext != ".sdd" or not _ID.match(cid):
                continue
            try:
                out.append(self.row(cid))
            except AppError as e:
                out.append({"id": cid, "title": name, "problem": e.code})
        out += [r for cid, r in self.away.items() if cid not in {x["id"] for x in out}]
        out.sort(key=lambda x: x["id"])                    # so that those changed in the same second always stand in the same order
        out.sort(key=lambda x: x.get("changed") or "", reverse=True)
        return out

    def row(self, cid: str) -> dict:
        """What the list of investigations says of one."""
        c = self.case(cid)
        info, head = c.meta("case"), c.head()
        m = casework.matches(c, None, {"count": 1})["counts"] if c.value("SELECT 1 FROM runs") else {}
        return {"id": cid, "title": info["title"], "reference": info.get("reference", ""), "invented": info.get("invented", False),
                "opened": info["opened"], "opened_by": info["opened_by"], "changed": head["at"], "entries": head["entries"],
                "sources": c.value("SELECT COUNT(*) FROM sources"), "records": c.value("SELECT COUNT(*) FROM records"),
                "to_review": m.get("to_review", 0), "decided": sum(v for k, v in m.get("verdict", {}).items() if k != "candidate")}

    def create(self, who: str, data: dict, demo: bool = False, aside: bool = False) -> str:
        cid = self._new_id()
        if aside:
            self.aside[cid] = {}
        c = casework.open_case(self._path(cid), who, data, demo)
        with self.lock:
            self.open_files[cid] = c
        return cid

    def bring_in(self, data: bytes) -> str:
        """An investigation file from elsewhere, or a ZIP with one inside. Its history is checked before it is accepted."""
        if data[:4] == b"PK\x03\x04":
            data = _unpacked(data)
        if len(data) > MAX_IMPORT:
            raise AppError("file_too_large", mb=MAX_IMPORT // 1_000_000)
        cid = self._new_id()
        path = self._path(cid)
        part = path + ".part"
        with open(part, "wb") as fh:
            fh.write(data)
        try:
            c = CaseFile.open(part)
            ok = c.verify()
            c.close()
            if not ok["ok"]:
                raise AppError("case_history_broken")
            os.replace(part, path)
        finally:
            for p in (part, part + "-journal"):
                if os.path.exists(p):
                    os.remove(p)
        return cid

    def let_go(self, cid: str) -> None:
        with self.lock:
            c = self.open_files.pop(cid, None)
        if c:
            c.close()

    def copy_out(self, cid: str) -> bytes:
        """A complete, consistent copy of the investigation file."""
        c = self.case(cid)
        fd, tmp = tempfile.mkstemp(suffix=".sdd", dir=self.folder)
        os.close(fd)
        try:
            with c.lock:
                to = sqlite3.connect(tmp)
                c.db.backup(to)
                to.close()
            with open(tmp, "rb") as fh:
                return fh.read()
        finally:
            os.remove(tmp)

    def copy_out_zip(self, cid: str, name: str) -> bytes:
        """The same in a ZIP, for places that do not let an .sdd file through."""
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(name, self.copy_out(cid))
        return out.getvalue()

    def remove(self, cid: str, title: str):
        c = self.case(cid)
        if title != c.meta("case")["title"]:
            raise AppError("title_differs", 422)
        with self.lock:
            if any(j["case"] == cid and j["state"] == "running" for j in self.jobs.values()):
                raise AppError("busy", 409)
            c.close()
            del self.open_files[cid]
            os.remove(self._path(cid))

    # ---------------------------------------------------------- waiting uploads
    def hold(self, cid: str, name: str, data: bytes) -> str:
        self.case(cid)
        with self.lock:
            while len(self.waiting) >= MAX_WAITING:
                del self.waiting[min(self.waiting, key=lambda k: self.waiting[k]["at"])]
            uid = secrets.token_hex(8)
            self.waiting[uid] = {"case": cid, "name": name, "data": data, "at": time.monotonic()}
        return uid

    def held(self, cid: str, uid) -> dict:
        w = self.waiting.get(uid) if isinstance(uid, str) else None
        if not w or w["case"] != cid:
            raise AppError("upload_gone", 410)
        return w

    def drop(self, uid: str):
        self.waiting.pop(uid, None)

    # ------------------------------------------------------------------- jobs
    def start(self, cid: str, job: dict, finish) -> dict:
        """Run the matching away from the request. `finish(result)` saves it and returns what to report."""
        with self.lock:
            if any(j["case"] == cid and j["state"] == "running" for j in self.jobs.values()):
                raise AppError("busy", 409)
            jid = secrets.token_hex(6)
            self.jobs[jid] = {"id": jid, "case": cid, "state": "running", "started": now(), "t0": time.monotonic(),
                              "records": sum(len(v) for v in job["kinds"].values())}
            for old in list(self.jobs)[:-50]:
                if self.jobs[old]["state"] != "running":
                    del self.jobs[old]

        def work():
            j = self.jobs[jid]
            try:
                result = matching.execute(job, 1) if self.inline else _elsewhere(job)
                done = {"state": "done", **finish(result)}
            except AppError as e:
                done = {"state": "failed", "error": e.code, "params": e.params}
            except Exception as e:          # noqa: BLE001  (a failed run must be reported, not lost)
                print(f"matching failed: {type(e).__name__}: {e}", file=sys.stderr)
                done = {"state": "failed", "error": "internal", "params": {}}
            j["seconds"] = round(time.monotonic() - j["t0"], 1)
            j.update(done)                  # last, so nobody sees "done" without its result
        if self.inline:
            work()
        else:
            threading.Thread(target=work, daemon=True).start()
        return self.job(jid)

    def wait(self, jid: str) -> dict:
        while self.job(jid)["state"] == "running":
            time.sleep(0.05)
        return self.job(jid)

    def job(self, jid: str) -> dict:
        j = self.jobs.get(jid)
        if not j:
            raise AppError("not_found", 404)
        out = {k: v for k, v in j.items() if k != "t0"}
        out.setdefault("seconds", round(time.monotonic() - j["t0"], 1))
        return out


def _unpacked(data: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            inside = [i for i in z.infolist() if i.filename.lower().endswith(".sdd")]
            if len(inside) != 1:
                raise AppError("case_not_ours")
            if inside[0].file_size > MAX_IMPORT:
                raise AppError("file_too_large", mb=MAX_IMPORT // 1_000_000)
            with z.open(inside[0]) as fh:
                got = fh.read(inside[0].file_size + 1)
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, zlib.error):
        raise AppError("case_damaged") from None
    if len(got) != inside[0].file_size:
        raise AppError("file_unsafe")
    return got


def _elsewhere(job: dict) -> dict:
    """The matching in a process of its own: the screen stays live, the memory is given back
    afterwards, and the engine may use every core."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = f"import sys; sys.path.insert(0, {root!r}); from sigil_dd.workspace import worker; worker()"
    p = subprocess.run([sys.executable, "-I", "-c", code], input=json.dumps(job).encode(), capture_output=True, check=False)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode(errors="replace")[-2000:])
    return json.loads(p.stdout)


def worker():
    job = json.loads(sys.stdin.buffer.read())
    out = os.dup(1)
    os.dup2(2, 1)                           # nothing but the result may reach standard output
    result = json.dumps(matching.execute(job)).encode()
    with os.fdopen(out, "wb") as fh:
        fh.write(result)
