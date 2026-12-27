# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""ddlink: version 6 of the due diligence toolkit.

Probabilistic record linkage over all fields (Fellegi-Sunter, trained in
stages), with name-frequency weighting counted over people, calibrated
probabilities with intervals and an abstain band, joint resolution of people
and linked companies, source copy detection, a challenger that argues
against every group, estimates of what was missed, a gap report per source,
and guarded learning from reviewer labels.

Large mode (ddlink.large.run_large, or `ddlink large` on the command line) runs the same
model on millions of records in bounded memory; it needs numpy.

It works only on records you supply. It never fetches anything.
"""
from .engine import Config, Result, run
from .records import Record, Source, load_records, load_sources, records_from_rows
from .learn import Label, Learner, review_queue
from .missed import gaps

__all__ = ["Config", "Result", "run", "Record", "Source", "load_records", "load_sources", "records_from_rows",
           "Label", "Learner", "review_queue", "gaps"]
__version__ = "6.0.0"
