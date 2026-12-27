# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""One investigation in one SQLite file.

The file holds everything: source files exactly as received, the records read from
them, every matching run with its settings, every decision, and the history.

History. Every change is an entry in `events`. An entry carries the SHA-256 of its
own content together with the fingerprint of the entry before it, so removing or
altering an entry breaks the chain from there on. Triggers refuse UPDATE and DELETE
on every table that holds evidence. This makes tampering evident, not impossible:
someone who holds the file can rebuild all of it, but then the last fingerprint no
longer equals the one printed in an earlier report.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import threading

from .util import AppError, canonical, now, sha256

FORMAT = 1
APP_ID = 0x53444431          # "SDD1", written in the file header

_TABLES = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE events (
  seq INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, type TEXT NOT NULL,
  data TEXT NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE files (sha256 TEXT PRIMARY KEY, name TEXT NOT NULL, size INTEGER NOT NULL, content BLOB NOT NULL);
CREATE TABLE sources (
  id TEXT PRIMARY KEY, n INTEGER NOT NULL, file_sha TEXT NOT NULL REFERENCES files(sha256),
  file_name TEXT NOT NULL, format TEXT NOT NULL, reading TEXT NOT NULL, mapping TEXT NOT NULL,
  at TEXT NOT NULL, actor TEXT NOT NULL, stats TEXT NOT NULL);
CREATE TABLE source_about (
  seq INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id), about TEXT NOT NULL);
CREATE TABLE records (
  id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id), n INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('person','entity')), name TEXT NOT NULL,
  locator TEXT NOT NULL, fields TEXT NOT NULL, raw TEXT NOT NULL);
CREATE TABLE relations (
  id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id), n INTEGER NOT NULL,
  subject TEXT, party TEXT, locator TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE statements (
  source_id TEXT NOT NULL REFERENCES sources(id), n INTEGER NOT NULL, statement_id TEXT,
  record_key TEXT, record_type TEXT, current INTEGER NOT NULL, content TEXT NOT NULL,
  PRIMARY KEY (source_id, n));
CREATE TABLE runs (
  id TEXT PRIMARY KEY, n INTEGER NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL,
  settings TEXT NOT NULL, engine TEXT NOT NULL, inputs TEXT NOT NULL,
  input_hash TEXT NOT NULL, result_hash TEXT NOT NULL, summary TEXT NOT NULL);
CREATE TABLE matches (
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), n INTEGER NOT NULL, kind TEXT NOT NULL,
  a TEXT NOT NULL REFERENCES records(id), b TEXT NOT NULL REFERENCES records(id),
  p REAL NOT NULL, view TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE decisions (
  seq INTEGER PRIMARY KEY, a TEXT NOT NULL REFERENCES records(id), b TEXT NOT NULL REFERENCES records(id),
  verdict TEXT NOT NULL, reason TEXT NOT NULL, actor TEXT NOT NULL, at TEXT NOT NULL,
  run_id TEXT NOT NULL REFERENCES runs(id), match_id TEXT NOT NULL REFERENCES matches(id), replaces INTEGER);
CREATE INDEX records_source ON records(source_id, n);
CREATE INDEX relations_source ON relations(source_id, n);
CREATE INDEX matches_run ON matches(run_id, n);
CREATE INDEX decisions_pair ON decisions(a, b, seq);
"""
FIXED = ("events", "files", "sources", "source_about", "records", "relations", "statements", "runs", "matches",
         "decisions")
_TRIGGERS = "".join(
    f"CREATE TRIGGER {t}_{op.lower()} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT, 'fixed'); END;\n"
    for t in FIXED for op in ("UPDATE", "DELETE"))
SCHEMA = _TABLES + _TRIGGERS


def _shape(db) -> list:
    return sorted((r[0], r[1], " ".join((r[2] or "").split())) for r in
                  db.execute("SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))


def _expected_shape() -> list:
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    out = _shape(db)
    db.close()
    return out


GENESIS = "0" * 64


def event_hash(seq: int, at: str, actor: str, type_: str, data: str, prev: str) -> str:
    return sha256(canonical([seq, at, actor, type_, data, prev]))


class CaseFile:
    """An open investigation. All access goes through one lock."""

    def __init__(self, path: str, db: sqlite3.Connection):
        self.path, self.db, self.lock = path, db, threading.RLock()

    # ---------------------------------------------------------------- open
    @staticmethod
    def _connect(path: str) -> sqlite3.Connection:
        db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA recursive_triggers=ON")
        db.execute("PRAGMA cell_size_check=ON")
        return db

    @classmethod
    def create(cls, path: str) -> "CaseFile":
        if os.path.exists(path):
            raise AppError("case_exists", 409)
        db = cls._connect(path)
        db.execute(f"PRAGMA application_id={APP_ID}")
        db.execute(f"PRAGMA user_version={FORMAT}")
        db.executescript(SCHEMA)
        return cls(path, db)

    @classmethod
    def open(cls, path: str) -> "CaseFile":
        """Open a file, which may come from someone else: refuse anything whose structure is
        not exactly ours, so a crafted file cannot bring its own triggers or views."""
        db = None
        try:
            with open(path, "rb") as fh:
                if fh.read(16) != b"SQLite format 3\x00":
                    raise AppError("case_not_ours")
            db = cls._connect(path)
            if db.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
                raise AppError("case_not_ours")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > FORMAT:
                raise AppError("case_newer")
            if version != FORMAT or _shape(db) != _expected_shape():
                raise AppError("case_not_ours")
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise AppError("case_damaged")
        except (sqlite3.DatabaseError, ValueError, TypeError):       # ValueError: text that is no longer text
            if db:
                db.close()
            raise AppError("case_damaged") from None
        except AppError:
            if db:
                db.close()
            raise
        return cls(path, db)

    def close(self):
        with self.lock:
            self.db.close()

    # ---------------------------------------------------------------- read
    def all(self, sql: str, *args) -> list:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def one(self, sql: str, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchone()

    def value(self, sql: str, *args):
        row = self.one(sql, *args)
        return row[0] if row else None

    def meta(self, key: str, default=None):
        v = self.value("SELECT value FROM meta WHERE key=?", key)
        return default if v is None else json.loads(v)

    # --------------------------------------------------------------- write
    def change(self):
        return _Change(self)

    # ------------------------------------------------------------- history
    def head(self) -> dict:
        r = self.one("SELECT seq, hash, at FROM events ORDER BY seq DESC LIMIT 1")
        return {"entries": r["seq"], "hash": r["hash"], "at": r["at"]} if r else {"entries": 0, "hash": GENESIS, "at": None}

    def verify(self) -> dict:
        """Check the whole file. Something altered so badly that it cannot even be read is a problem to report, not a crash."""
        try:
            return self._verify()
        except (sqlite3.Error, ValueError, KeyError, TypeError, ArithmeticError, IndexError):
            return {"ok": False, "entries": self.head()["entries"], "head": self.head()["hash"], "problems": [{"what": "history", "at": 1}]}

    def _verify(self) -> dict:
        """Recompute the whole chain, every stored file's fingerprint, and every decision and
        run against the history entry that recorded it."""
        problems = []
        prev = GENESIS
        n = 0
        decisions, runs, sources, about, about_case = {}, {}, {}, {}, None
        for r in self.all("SELECT * FROM events ORDER BY seq"):
            n += 1
            if r["seq"] != n or r["prev"] != prev or \
                    r["hash"] != event_hash(r["seq"], r["at"], r["actor"], r["type"], r["data"], r["prev"]):
                problems.append({"what": "history", "at": r["seq"]})
                break
            prev = r["hash"]
            d = json.loads(r["data"])
            if r["type"] == "decision":
                decisions[r["seq"]] = (d["a"], d["b"], d["verdict"], d["reason"], r["actor"], r["at"], d["run"], d["match"], d["replaces"])
            elif r["type"] == "run":
                runs[d["run"]] = (d["input_hash"], d["result_hash"], canonical(d["settings"]), canonical(d["engine"]), canonical(d["sources"]), r["actor"], r["at"])
            elif r["type"] == "source_added":
                sources[d["source"]] = (d["file_sha256"], d["content_hash"], d["file"], d["format"], canonical(d["reading"]), canonical(d["mapping"]), r["actor"], r["at"],
                                        d.get("stats_hash"))
            elif r["type"] == "source_described":
                about[r["seq"]] = (d["source"], canonical(d["about"]))
            elif r["type"] in ("case_opened", "case_edited"):
                about_case = d["case"]
        for r in self.all("SELECT sha256, CAST(content AS BLOB) AS content FROM files"):
            if sha256(r["content"]) != r["sha256"]:
                problems.append({"what": "file", "at": r["sha256"][:12]})
        for r in self.all("SELECT * FROM decisions"):
            got = (r["a"], r["b"], r["verdict"], r["reason"], r["actor"], r["at"], r["run_id"], r["match_id"], r["replaces"])
            if decisions.pop(r["seq"], None) != got:
                problems.append({"what": "decision", "at": r["seq"]})
        for r in self.all("SELECT * FROM runs"):
            if runs.pop(r["id"], None) != (r["input_hash"], r["result_hash"], r["settings"], r["engine"], r["inputs"], r["actor"], r["at"]) or \
                    run_hash(self, r["id"]) != r["result_hash"]:
                problems.append({"what": "run", "at": r["id"]})
        for r in self.all("SELECT run_id, p, detail FROM matches"):   # the estimate shown is the sum of its evidence
            if abs(1 / (1 + math.exp(-sum(x[2] for x in json.loads(r["detail"])["steps"]))) - r["p"]) > 1e-5:
                problems.append({"what": "run", "at": r["run_id"]})
                break
        for r in self.all("SELECT * FROM sources"):
            want = sources.pop(r["id"], None)
            got = (r["file_sha"], source_hash(self, r["id"]), r["file_name"], r["format"], r["reading"], r["mapping"], r["actor"], r["at"],
                   sha256(r["stats"]) if want and want[8] else None)
            if want != got:
                problems.append({"what": "source", "at": r["id"]})
        for r in self.all("SELECT * FROM source_about"):
            if about.pop(r["seq"], None) != (r["source_id"], r["about"]):
                problems.append({"what": "source", "at": r["source_id"]})
        if self.meta("case") != about_case:
            problems.append({"what": "case", "at": "case"})
        for what, left in (("decision", decisions), ("run", runs), ("source", sources), ("source", about)):
            problems += [{"what": what, "at": k} for k in left]
        return {"ok": not problems, "entries": n, "head": prev, "problems": problems[:50]}


def source_hash(case: CaseFile, source_id: str) -> str:
    """Fingerprint of the records and relations read from one source."""
    rec = [[r["id"], r["kind"], r["name"], r["locator"], r["fields"], r["raw"]] for r in
           case.all("SELECT * FROM records WHERE source_id=? ORDER BY n", source_id)]
    rel = [[r["id"], r["subject"], r["party"], r["locator"], r["detail"]] for r in
           case.all("SELECT * FROM relations WHERE source_id=? ORDER BY n", source_id)]
    st = [r["content"] for r in case.all("SELECT content FROM statements WHERE source_id=? ORDER BY n", source_id)]
    return sha256(canonical([rec, rel, st]))


def run_hash(case: CaseFile, run_id: str) -> str:
    """Fingerprint of everything a run produced."""
    summary = case.value("SELECT summary FROM runs WHERE id=?", run_id)
    rows = [[r["kind"], r["a"], r["b"], r["view"], r["detail"]] for r in
            case.all("SELECT * FROM matches WHERE run_id=? ORDER BY n", run_id)]
    return result_hash(json.loads(summary), rows)


def result_hash(summary: dict, rows: list) -> str:
    return sha256(canonical([{k: v for k, v in summary.items() if k != "seconds"}, rows]))


class _Change:
    """One change: every write in the block and its history entry succeed together or not at all."""

    def __init__(self, case: CaseFile):
        self.case = case

    def __enter__(self):
        self.case.lock.acquire()
        self.case.db.execute("BEGIN IMMEDIATE")
        return self

    def __exit__(self, kind, exc, tb):
        try:
            if self.case.db.in_transaction:             # after a full disk SQLite has already rolled back
                self.case.db.execute("ROLLBACK" if kind else "COMMIT")
        finally:
            self.case.lock.release()
        return False

    def run(self, sql: str, *args):
        return self.case.db.execute(sql, args)

    def many(self, sql: str, rows):
        self.case.db.executemany(sql, rows)

    def meta(self, key: str, value):
        self.run("INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 key, canonical(value))

    def log(self, actor: str, type_: str, data: dict, at: str | None = None) -> tuple[int, str]:
        r = self.run("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        seq, prev = (r["seq"] + 1, r["hash"]) if r else (1, GENESIS)
        at = at or now()
        body = canonical(data)
        self.run("INSERT INTO events VALUES(?,?,?,?,?,?,?)", seq, at, actor, type_, body, prev,
                 event_hash(seq, at, actor, type_, body, prev))
        return seq, at
