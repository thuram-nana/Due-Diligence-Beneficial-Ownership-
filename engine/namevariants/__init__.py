# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""namevariants: name normalisation, variant generation and explainable fuzzy matching.

Generic and target-agnostic: it only transforms the strings you give it.
"""
from .core import (Options, Variant, MatchResult, normalize, key_tokens, phonetic_key,
                   generate_variants, match, screen, jaro_winkler, levenshtein,
                   lev_ratio, token_set_ratio, token_similarity, RULES)

__all__ = ["Options", "Variant", "MatchResult", "normalize", "key_tokens", "phonetic_key",
           "generate_variants", "match", "screen", "jaro_winkler", "levenshtein",
           "lev_ratio", "token_set_ratio", "token_similarity", "RULES"]
__version__ = "1.0.0"
