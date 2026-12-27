# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""SIGIL Due Diligence: from raw records to an evidence-backed report.

The application around the matching engine (`ddlink`) and the name engine
(`namevariants`), which are used unchanged. Python standard library only.
"""
import os
import sys

__version__ = "1.0.0-preview.1"
PRODUCT = "SIGIL Due Diligence"

_ENGINE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine")
if os.path.isdir(_ENGINE) and _ENGINE not in sys.path:
    sys.path.insert(0, _ENGINE)      # running from the unpacked folder, not installed
