# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Small helpers used everywhere: canonical JSON, fingerprints, times, errors."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone


class AppError(Exception):
    """An error meant for the person using the app. `code` names a text in i18n/."""

    def __init__(self, code: str, status: int = 400, **params):
        super().__init__(code)
        self.code, self.status, self.params = code, status, params


def canonical(obj) -> str:
    """One text for one value: sorted keys, no spaces, characters as they are."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha256(data) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def fingerprint(obj) -> str:
    return sha256(canonical(obj))


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> str:
    return date.today().isoformat()


def valid_date(s) -> bool:
    try:
        return isinstance(s, str) and len(s) == 10 and bool(date.fromisoformat(s))
    except ValueError:
        return False


def text(value, limit: int = 1000) -> str:
    """User text: control characters removed (line breaks kept), trimmed, cut to a length."""
    s = "" if value is None else str(value)
    s = "".join(c for c in s if c in "\n\t" or (ord(c) >= 32 and ord(c) != 127))
    return s.strip()[:limit]
