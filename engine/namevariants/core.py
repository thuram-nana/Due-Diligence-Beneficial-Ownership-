# Copyright 2026 SIGIL SARL
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy
# of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Name normalisation, variant generation and fuzzy matching.

The algorithm is mirrored line for line in web/namevariants.js, and both read
the same rules.json. tests/test_parity.py checks that the two give identical
output, so change both files together.

Nothing here looks anything up. Every function works only on the strings it
is given.
"""
from __future__ import annotations

import json
import math
import unicodedata
from functools import lru_cache
from dataclasses import dataclass, field, asdict
from pathlib import Path

RULES = json.loads((Path(__file__).with_name("rules.json")).read_text(encoding="utf-8"))
_PARTICLES = set(RULES["particles"])
_TITLES = set(RULES["titles"])
_W = RULES["weights"]
_GIVEN = {}
for _gi, _group in enumerate(RULES["given_names"]):
    for _n in _group:
        _GIVEN.setdefault(_n, _gi)


def r4(x: float) -> float:
    """Round to 4 places the same way JavaScript's Math.round does."""
    return math.floor(x * 10000 + 0.5) / 10000


# ----------------------------------------------------------------- normalise

_LATIN = [tuple(x) for x in RULES["scripts"]["latin"]]
_NOMARK = [tuple(x) for x in RULES["scripts"]["marks_dropped"]]


def _in(cp: int, ranges) -> bool:
    for lo, hi in ranges:
        if lo <= cp <= hi:
            return True
    return False


def script_char(ch: str) -> bool:
    """A letter or mark of a script other than Latin (Han, Hangul, Hebrew, Thai...). Such
    characters are kept as written; there are no spelling rules for them, so they compare
    exactly. Mirrored in web/namevariants.js (scriptChar)."""
    cp = ord(ch)
    return cp > 0x36F and unicodedata.category(ch)[0] in "LM" and not _in(cp, _LATIN)


def _fold(text: str, expand: bool) -> str:
    out = []
    other = False
    for ch in text.lower():
        if expand and ch in RULES["expand_map"]:
            out.append(RULES["expand_map"][ch])
            continue
        if ch in RULES["char_map"]:
            out.append(RULES["char_map"][ch])
            continue
        if script_char(ch):
            other = True
            if _in(ord(ch), _NOMARK):
                out.extend(d for d in unicodedata.normalize("NFKD", ch) if not unicodedata.category(d).startswith("M"))
            else:
                out.append(unicodedata.normalize("NFKC", ch))
            continue
        for d in unicodedata.normalize("NFKD", ch):
            if not unicodedata.category(d).startswith("M"):
                out.append(d)
    s = "".join(out)
    # put split syllables and kana with separate voicing marks back together
    return unicodedata.normalize("NFC", s) if other else s


@lru_cache(maxsize=200_000)
def normalize(text: str, expand: bool = False) -> str:
    """Lower-case form that keeps apostrophes and hyphens as ' and -. Latin letters become
    ASCII; letters of other scripts are kept as written (see script_char)."""
    s = _fold(text, expand)
    buf = []
    for ch in s:
        if ch in RULES["apostrophes"]:
            buf.append("'")
        elif ch in RULES["hyphens"]:
            buf.append("-")
        elif ("a" <= ch <= "z") or ("0" <= ch <= "9") or (ch > "\u036f" and script_char(ch)):
            buf.append(ch)
        else:
            buf.append(" ")
    s = "".join(buf)
    # tidy punctuation that is not inside a word
    toks = []
    for t in s.split():
        t = t.strip("'-")
        while "--" in t:
            t = t.replace("--", "-")
        while "''" in t:
            t = t.replace("''", "'")
        if t:
            toks.append(t)
    return " ".join(toks)


def strip_titles(tokens: list[str]) -> tuple[list[str], list[str]]:
    """Drop honorifics and suffixes, but never below one real token."""
    kept = [t for t in tokens if t not in _TITLES]
    if not kept:
        return tokens, []
    return kept, [t for t in tokens if t in _TITLES]


def key_tokens(text: str) -> tuple[list[str], list[str]]:
    """Tokens for matching: titles out, hyphens split, apostrophes joined.

    Returns (tokens, notes)."""
    toks, notes = _key_tokens(text)
    return list(toks), list(notes)


@lru_cache(maxsize=200_000)
def _key_tokens(text: str) -> tuple[tuple, tuple]:
    notes = []
    toks = normalize(text).split()
    toks, dropped = strip_titles(toks)
    if dropped:
        notes.append("ignored title or suffix: " + ", ".join(dropped))
    out = []
    for t in toks:
        for part in t.split("-"):
            part = part.replace("'", "")
            if part:
                out.append(part)
    real = [t for t in out if t not in _PARTICLES]
    if real and len(real) < len(out):
        notes.append("ignored particle: " + ", ".join(t for t in out if t in _PARTICLES))
        out = real
    return tuple(out), tuple(notes)


# ------------------------------------------------------------------ phonetic

@lru_cache(maxsize=200_000)
def _skeleton(tok: str) -> str:
    s = tok.replace("'", "").replace("-", "")
    for a, b in (("tch", "ch"), ("sh", "ch"), ("ph", "f"), ("ck", "k"), ("qu", "k"),
                 ("q", "k"), ("dj", "j"), ("gn", "ny"), ("ou", "u"), ("oo", "u"),
                 ("w", "u"), ("y", "i"), ("ee", "i"), ("x", "ks"), ("z", "s")):
        s = s.replace(a, b)
    out = []
    for i, ch in enumerate(s):
        if ch == "c":
            nxt = s[i + 1] if i + 1 < len(s) else ""
            if nxt == "h":
                out.append("c")
            elif nxt in ("e", "i"):
                out.append("s")
            else:
                out.append("k")
        elif ch == "h":
            prev = s[i - 1] if i > 0 else ""
            if prev in ("c", "s"):
                out.append("h")
        else:
            out.append(ch)
    s = "".join(out)
    if len(s) > 3 and s.endswith("e"):
        s = s[:-1]
    if not s:
        return ""
    head, tail = s[0], "".join(c for c in s[1:] if c not in "aeiou")
    s = head + tail
    res = []
    for ch in s:
        if not res or res[-1] != ch:
            res.append(ch)
    return "".join(res)


def phonetic_key(text: str) -> str:
    """A sound-alike key for blocking: tokens' skeletons, sorted."""
    toks, _ = key_tokens(text)
    return " ".join(sorted(_skeleton(t) for t in toks))


# ------------------------------------------------------------------ variants

@dataclass
class Variant:
    text: str
    score: float
    rules: list[str] = field(default_factory=list)

    def as_dict(self):
        d = asdict(self)
        d["score"] = r4(self.score)
        return d


@dataclass
class Options:
    max_variants: int = 200
    min_score: float = 0.5
    beam: int = 400
    punctuation: bool = True
    particles: bool = True
    given_names: bool = True
    spelling: bool = True
    spelling_edits: int = 1
    order: bool = True
    max_perm_tokens: int = 4
    initials: bool = True
    ocr: bool = False


class _Pool:
    def __init__(self):
        self.items: dict[str, Variant] = {}

    def add(self, toks: list[str], score: float, rules: list[str]):
        toks = [t for t in toks if t]
        if not toks:
            return
        text = " ".join(toks)
        cur = self.items.get(text)
        if cur is None or score > cur.score:
            self.items[text] = Variant(text, score, list(rules))

    def ranked(self) -> list[Variant]:
        return sorted(self.items.values(), key=lambda v: (-v.score, v.text))


def _permutations(n: int):
    """Index permutations in lexicographic order (mirrored in JS)."""
    idx = list(range(n))
    yield list(idx)
    while True:
        i = n - 2
        while i >= 0 and idx[i] >= idx[i + 1]:
            i -= 1
        if i < 0:
            return
        j = n - 1
        while idx[j] <= idx[i]:
            j -= 1
        idx[i], idx[j] = idx[j], idx[i]
        idx[i + 1:] = reversed(idx[i + 1:])
        yield list(idx)


def _spell_once(tok: str) -> list[tuple[str, float, str]]:
    out = []
    for frm, to, w, pos, bidi, label in RULES["translit"]:
        pairs = [(frm, to)] + ([(to, frm)] if bidi and to else [])
        for a, b in pairs:
            if pos == "start":
                if tok.startswith(a) and len(tok) > len(a):
                    out.append((b + tok[len(a):], w, label))
            elif pos == "end":
                if tok.endswith(a) and len(tok) > len(a) + 1:
                    out.append((tok[: len(tok) - len(a)] + b, w, label))
            else:
                start = 0
                while True:
                    k = tok.find(a, start)
                    if k < 0:
                        break
                    out.append((tok[:k] + b + tok[k + len(a):], w, label))
                    start = k + 1
    for k in range(len(tok) - 1):
        if tok[k] == tok[k + 1] and "a" <= tok[k] <= "z":
            out.append((tok[:k] + tok[k + 1:], RULES["dedouble_weight"], "double letter"))
    return [o for o in out if o[0] and o[0] != tok]


def generate_variants(name: str, opts: Options | None = None) -> list[Variant]:
    """All spellings of one name, scored 0..1 by how close each stays to it."""
    o = opts or Options()
    base = normalize(name).split()
    base, dropped = strip_titles(base)
    if not base:
        return []
    pool = _Pool()
    first_rules = ["normalised"] + (["titles removed"] if dropped else [])
    pool.add(base, 1.0, first_rules)
    expanded = strip_titles(normalize(name, expand=True).split())[0]
    if expanded != base:
        pool.add(expanded, _W["expand_umlaut"], ["umlaut as ae/oe/ue"])

    def prune(p: _Pool) -> _Pool:
        q = _Pool()
        for v in p.ranked()[: o.beam]:
            if v.score >= o.min_score:
                q.items[v.text] = v
        return q

    def stage(fn):
        nonlocal pool
        nxt = _Pool()
        for v in pool.ranked():
            nxt.add(v.text.split(), v.score, v.rules)
            for toks, w, label in fn(v.text.split()):
                nxt.add(toks, v.score * w, v.rules + [label])
        pool = prune(nxt)

    if o.punctuation:
        def punct(toks):
            out = []
            if any("-" in t for t in toks):
                out.append(([p for t in toks for p in t.split("-")], _W["split_punct"], "hyphen as space"))
                out.append(([t.replace("-", "") for t in toks], _W["join_punct"], "hyphen removed"))
            if any("'" in t for t in toks):
                out.append(([p for t in toks for p in t.split("'")], _W["split_punct"], "apostrophe as space"))
                out.append(([t.replace("'", "") for t in toks], _W["join_punct"], "apostrophe removed"))
            return out
        stage(punct)

    if o.particles:
        def parts(toks):
            idx = [i for i, t in enumerate(toks) if t in _PARTICLES]
            if not idx or len(idx) == len(toks):
                return []
            out = [([t for t in toks if t not in _PARTICLES], _W["drop_particle"], "particle dropped")]
            joined, i = [], 0
            while i < len(toks):
                if toks[i] in _PARTICLES and i + 1 < len(toks):
                    j = i
                    acc = ""
                    while j < len(toks) - 1 and toks[j] in _PARTICLES:
                        acc += toks[j]
                        j += 1
                    joined.append(acc + toks[j])
                    i = j + 1
                else:
                    joined.append(toks[i])
                    i += 1
            if joined != toks:
                out.append((joined, _W["attach_particle"], "particle joined"))
            return out
        stage(parts)

    if o.given_names:
        def given(toks):
            out = []
            for i, t in enumerate(toks):
                g = _GIVEN.get(t)
                if g is None:
                    continue
                for alt in RULES["given_names"][g]:
                    if alt != t:
                        out.append((toks[:i] + [alt] + toks[i + 1:], RULES["given_name_weight"],
                                    f"given-name form {t}>{alt}"))
            return out
        stage(given)

    if o.spelling:
        def spell(toks):
            out = []
            for i, t in enumerate(toks):
                if len(t) < 3:
                    continue
                for alt, w, label in _spell_once(t):
                    out.append((toks[:i] + [alt] + toks[i + 1:], w, label))
            return out
        for _ in range(max(1, o.spelling_edits)):
            stage(spell)

    if o.initials:
        def inits(toks):
            if len(toks) < 2 or any(len(t) == 1 for t in toks):
                return []
            out = [([t[0] for t in toks[:-1]] + [toks[-1]], _W["all_initials"], "given names as initials"),
                   ([toks[0][0], toks[-1]], _W["first_initial"], "first initial only")]
            if len(toks) > 2:
                out.append(([toks[0], toks[-1]], _W["drop_middle"], "middle names dropped"))
            return out
        stage(inits)

    if o.order:
        def order(toks):
            n = len(toks)
            if n < 2:
                return []
            out = [(toks[-1:] + toks[:-1], _W["rotate"], "surname first"),
                   (toks[1:] + toks[:1], _W["rotate"], "first name last")]
            if n <= o.max_perm_tokens:
                rot = {tuple(toks[-1:] + toks[:-1]), tuple(toks[1:] + toks[:1]), tuple(toks)}
                for p in _permutations(n):
                    cand = [toks[i] for i in p]
                    if tuple(cand) not in rot:
                        out.append((cand, _W["permute"], "word order"))
            return out
        stage(order)

    if o.ocr:
        nxt = _Pool()
        for v in pool.ranked():
            nxt.add(v.text.split(), v.score, v.rules)
        text = " ".join(base)
        for a, b in RULES["ocr"]:
            start = 0
            while True:
                k = text.find(a, start)
                if k < 0:
                    break
                alt = text[:k] + b + text[k + len(a):]
                nxt.add(alt.split(), RULES["ocr_weight"], ["scan misread " + a + ">" + b])
                start = k + 1
        pool = prune(nxt)

    return pool.ranked()[: o.max_variants]


# ------------------------------------------------------------------ similarity

def levenshtein(a: str, b: str) -> int:
    """Edit distance, computed with the bit-parallel algorithm of Myers (1999) in the
    form given by Hyyrö (2001). It returns exactly the same number as the textbook
    dynamic programme (checked against it in the tests), about four times faster in
    Python. The JavaScript port keeps the dynamic programme; both agree."""
    if a == b:
        return 0
    m, n = len(a), len(b)
    if not m:
        return n
    if not n:
        return m
    peq = {}
    for i, c in enumerate(a):
        peq[c] = peq.get(c, 0) | (1 << i)
    mask = (1 << m) - 1
    last = 1 << (m - 1)
    pv, mv, score = mask, 0, m
    for c in b:
        eq = peq.get(c, 0)
        xv = eq | mv
        xh = (((eq & pv) + pv) ^ pv) | eq
        ph = mv | (~(xh | pv) & mask)
        mh = pv & xh
        if ph & last:
            score += 1
        elif mh & last:
            score -= 1
        ph = ((ph << 1) | 1) & mask
        mh = (mh << 1) & mask
        pv = mh | (~(xv | ph) & mask)
        mv = ph & xv
    return score


def levenshtein_dp(a: str, b: str) -> int:
    """The textbook dynamic programme, kept as the reference for tests."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def lev_ratio(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    return 1 - levenshtein(a, b) / max(len(a), len(b))


def jaro_winkler(a: str, b: str, p: float = 0.1) -> float:
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if not la or not lb:
        return 0.0
    rng = max(max(la, lb) // 2 - 1, 0)
    ma, mb = [False] * la, [False] * lb
    m = 0
    for i in range(la):
        lo, hi = max(0, i - rng), min(i + rng + 1, lb)
        for j in range(lo, hi):
            if not mb[j] and a[i] == b[j]:
                ma[i] = mb[j] = True
                m += 1
                break
    if not m:
        return 0.0
    t, k = 0, 0
    for i in range(la):
        if ma[i]:
            while not mb[k]:
                k += 1
            if a[i] != b[k]:
                t += 1
            k += 1
    t /= 2
    jaro = (m / la + m / lb + (m - t) / m) / 3
    pre = 0
    for i in range(min(4, la, lb)):
        if a[i] == b[i]:
            pre += 1
        else:
            break
    return jaro + pre * p * (1 - jaro)


def token_set_ratio(qa: list[str], ca: list[str]) -> float:
    sa, sb = set(qa), set(ca)
    inter = sorted(sa & sb)
    d1, d2 = sorted(sa - sb), sorted(sb - sa)
    t0 = " ".join(inter)
    t1 = " ".join(inter + d1)
    t2 = " ".join(inter + d2)
    vals = [lev_ratio(t1, t2)]
    if t0:
        vals += [lev_ratio(t0, t1), lev_ratio(t0, t2)]
    return max(vals)


def _canon(t: str) -> str:
    g = _GIVEN.get(t)
    return RULES["given_names"][g][0] if g is not None else t


@lru_cache(maxsize=2_000_000)
def token_similarity(a: str, b: str) -> tuple[float, str]:
    """Similarity of two single tokens, with the reason. Cached: the same pairs of words
    (LIMITED and LTD, common given names) come up again and again."""
    if a == b:
        return 1.0, "exact"
    if not (a.isascii() and b.isascii()):
        return 0.0, "different"          # no spelling rules outside Latin: exact or not at all
    if _GIVEN.get(a) is not None and _GIVEN.get(a) == _GIVEN.get(b):
        return 0.95, "same given name in another form"
    if (len(a) == 1 and b.startswith(a)) or (len(b) == 1 and a.startswith(b)):
        return 0.85, "initial"
    jw = jaro_winkler(a, b)
    if _skeleton(a) == _skeleton(b) and min(len(a), len(b)) >= 3:
        if jw < 0.9:
            return 0.9, "sounds alike"
    return jw, "spelling close" if jw >= 0.85 else "different"


INITIALS_CAP = 0.9


def _merge_compounds(ref: list[str], toks: list[str]) -> tuple[list[str], list[str]]:
    """Join adjacent tokens when the other name writes them as one word."""
    out, notes, i = [], [], 0
    refs = set(ref)
    while i < len(toks):
        if i + 1 < len(toks) and toks[i] + toks[i + 1] in refs and toks[i] not in refs:
            out.append(toks[i] + toks[i + 1])
            notes.append(f"read '{toks[i]} {toks[i + 1]}' as one word")
            i += 2
        else:
            out.append(toks[i])
            i += 1
    return out, notes


@dataclass
class MatchResult:
    query: str
    candidate: str
    score: float
    band: str
    components: dict
    pairs: list
    notes: list

    def as_dict(self):
        return asdict(self)


def match(query: str, candidate: str) -> MatchResult:
    """Score how likely two written names are the same name, and say why.

    A high score means the names agree. It never means two records are the
    same person: that needs identity anchors (see the playbook)."""
    q, nq = key_tokens(query)
    c, nc = key_tokens(candidate)
    notes = [f"query: {n}" for n in nq] + [f"candidate: {n}" for n in nc]
    c, m1 = _merge_compounds(q, c)
    q, m2 = _merge_compounds(c, q)
    notes += m1 + m2
    if not q or not c:
        return MatchResult(query, candidate, 0.0, "no match", {}, [], notes + ["empty name"])
    cells = []
    for i, a in enumerate(q):
        for j, b in enumerate(c):
            s, why = token_similarity(a, b)
            cells.append((s, i, j, why))
    cells.sort(key=lambda x: (-x[0], x[1], x[2]))
    used_q, used_c, pairs = set(), set(), []
    for s, i, j, why in cells:
        if i in used_q or j in used_c or s < 0.7:
            continue
        used_q.add(i)
        used_c.add(j)
        pairs.append({"query": q[i], "candidate": c[j], "score": r4(s), "why": why, "qi": i, "ci": j})
    pairs.sort(key=lambda p: p["qi"])
    short, long_ = min(len(q), len(c)), max(len(q), len(c))
    me = sum(p["score"] for p in pairs) / short
    cover = len(pairs) / long_
    tok = me * (0.85 + 0.15 * cover)
    # once two tokens are aligned for a known reason, compare them as one
    qa = list(q)
    for p in pairs:
        if p["why"] in ("initial", "same given name in another form", "sounds alike"):
            qa[p["qi"]] = p["candidate"]
    cq, cc = [_canon(t) for t in qa], [_canon(t) for t in c]
    ts = token_set_ratio(cq, cc)
    jws = jaro_winkler(" ".join(sorted(cq)), " ".join(sorted(cc)))
    kq = sorted(_skeleton(t) for t in qa)
    kc = sorted(_skeleton(t) for t in c)
    common, kc2 = 0, list(kc)
    for k in kq:
        if k in kc2:
            kc2.remove(k)
            common += 1
    ph = common / long_
    w = RULES["match_weights"]
    score = w["tokens"] * tok + w["token_set"] * ts + w["jw_sorted"] * jws + w["phonetic"] * ph
    if any(p["why"] == "initial" for p in pairs) and score > INITIALS_CAP:
        score = INITIALS_CAP
        notes.append("initials only: score capped at possible")
    score = r4(min(1.0, score))
    band = next(name for floor, name in RULES["bands"] if score >= floor)
    ci = [p["ci"] for p in pairs]
    if ci != sorted(ci):
        notes.append("word order differs")
    for i, t in enumerate(q):
        if i not in used_q:
            notes.append(f"no counterpart for '{t}' in the candidate")
    for j, t in enumerate(c):
        if j not in used_c:
            notes.append(f"no counterpart for '{t}' in the query")
    for p in pairs:
        del p["qi"], p["ci"]
    comps = {"tokens": r4(tok), "token_set": r4(ts), "jw_sorted": r4(jws), "phonetic": r4(ph)}
    return MatchResult(query, candidate, score, band, comps, pairs, notes)


def screen(query: str, candidates: list[str], threshold: float = 0.7, limit: int = 50) -> list[MatchResult]:
    """Rank a list of names the user already holds against one query."""
    res = [match(query, c) for c in candidates if c and c.strip()]
    res = [r for r in res if r.score >= threshold]
    res.sort(key=lambda r: (-r.score, r.candidate))
    return res[:limit]
