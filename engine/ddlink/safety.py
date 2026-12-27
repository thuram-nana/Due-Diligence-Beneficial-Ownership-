# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Limits and output hygiene for untrusted input. See SECURITY.md.

The engine reads records that someone else wrote (registries, lists, scraped pages).
These helpers keep such input from doing harm beyond its own record: overlong fields
are cut, oversized inputs are refused with a clear message, and text written to a CSV
file cannot start a spreadsheet formula."""
from __future__ import annotations

MAX_NAME = 300           # characters kept of a name
MAX_FIELD = 1000         # characters kept of any other field
MAX_LINKS = 50           # linked entities kept per record
MAX_IDS = 20             # identifier columns kept per record
MAX_RECORDS_WEB = 20000  # records the in-browser engine accepts
MAX_TEXT_WEB = 5_000_000 # characters of pasted or uploaded text the page accepts

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def clip(value, n: int):
    if value is None:
        return None
    s = str(value)
    return s if len(s) <= n else s[:n]


def safe_cell(value):
    """A cell value that a spreadsheet will show as text, never run as a formula
    (OWASP 'CSV injection'): a leading = + - @ tab or return gets a leading quote."""
    if not isinstance(value, str) or not value:
        return value
    return "'" + value if value.startswith(_FORMULA_START) else value


class InputTooLarge(ValueError):
    pass
