# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Put the no-break spaces French needs into sigil_dd/i18n/fr.json (before : ; ? ! % and
inside guillemets) and check that both languages hold the same texts.

    python tools/french_spaces.py [source.json]"""
import json
import os
import re
import sys

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sigil_dd", "i18n")


def fix(s: str) -> str:
    s = re.sub(r" ([;?!%»])", "\u202f\\1", s)
    s = s.replace(" :", "\u00a0:").replace("« ", "«\u202f")
    return s.replace("'", "’")


def main():
    path = os.path.join(HERE, "fr.json")
    with open(sys.argv[1] if len(sys.argv) > 1 else path, encoding="utf-8") as fh:
        fr = json.load(fh)
    with open(os.path.join(HERE, "en.json"), encoding="utf-8") as fh:
        en = json.load(fh)
    bad = [f"missing in French: {k}" for k in en if k not in fr] + [f"missing in English: {k}" for k in fr if k not in en]
    for k in en:
        if k in fr:
            for side_en, side_fr in zip(en[k].split("|"), fr[k].split("|")):
                a, b = set(re.findall(r"\{(\w+)\}", side_en)), set(re.findall(r"\{(\w+)\}", side_fr))
                if a - {"n"} != b - {"n"}:
                    bad.append(f"placeholders differ: {k}")
            if ("|" in en[k]) != ("|" in fr[k]):
                bad.append(f"plural differs: {k}")
    if bad:
        sys.exit("\n".join(bad))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({k: fix(fr[k]) for k in en}, fh, ensure_ascii=False, indent=0)
        fh.write("\n")
    print(f"{len(en)} texts in both languages")


if __name__ == "__main__":
    main()
