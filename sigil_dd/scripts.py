# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Names in scripts the engine has no spelling rules for, such as Chinese or Hebrew.

It compares such words exactly: the same name is recognised, a close spelling or a Latin form
of it is not. The person is told, when a file is read and beside each match it bears on."""
from __future__ import annotations

from ddlink.translit import to_latin


def exact_only(text: str | None) -> bool:
    """True when the engine keeps this text in its own script."""
    return bool(text) and to_latin(text)[1] == "other"
