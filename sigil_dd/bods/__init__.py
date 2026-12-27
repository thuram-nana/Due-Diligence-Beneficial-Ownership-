# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The connector for the Beneficial Ownership Data Standard (BODS).

The JSON schema files in schema/ are Open Ownership's, unchanged, under the Apache
License 2.0. The connector itself is SIGIL's. Open Ownership has not reviewed it."""
from .validate import SUPPORTED, validate
from .reader import read
from .writer import annotate

__all__ = ["SUPPORTED", "validate", "read", "annotate"]
