# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Add texts to both languages from a JSON file of {key: [English, French]}:
    python tools/add_texts.py texts.json"""
import json
import os
import sys

from french_spaces import HERE, fix, main


def add(new: dict) -> None:
    for i, lang in enumerate(("en", "fr")):
        path = os.path.join(HERE, lang + ".json")
        with open(path, encoding="utf-8") as fh:
            texts = json.load(fh)
        for k, v in new.items():
            if v is None:
                texts.pop(k, None)
            else:
                texts[k] = fix(v[1]) if i else v[0]
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(texts, fh, ensure_ascii=False, indent=0)
            fh.write("\n")


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        add(json.load(fh))
    sys.argv = sys.argv[:1]
    main()
