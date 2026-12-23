"""Dyslexia-aware string similarity.

* ``distance`` - Damerau-Levenshtein (optimal string alignment) with reduced
  costs for letters dyslexic writers commonly confuse (b/d, p/q, m/n ...) and
  for swapped neighbouring letters.
* ``prefix_distance`` - same metric, but against the best-matching *start* of
  the candidate, so a half-typed misspelling ("becua") still finds "because".
* ``phonetic_key`` - a coarse "sounds-like" skeleton so that "fone"/"phone"
  and "nite"/"night" share a key.
"""
from __future__ import annotations

import unicodedata

_CONFUSABLE_GROUPS = [
    "bdpq", "mnu", "nh", "ckq", "sz", "sc", "fv", "ie", "ae", "ao", "ou", "uw", "iy", "gj",
    "ea", "eo", "ui",
]
CHEAP_SUB = 0.5
TRANSPOSE = 0.5
DOUBLE_LETTER = 0.5  # "adress" <-> "address", "untill" <-> "until"

_cheap: set[tuple[str, str]] = set()
for _group in _CONFUSABLE_GROUPS:
    for _a in _group:
        for _b in _group:
            if _a != _b:
                _cheap.add((_a, _b))


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def fold(text: str) -> str:
    """Lowercase, accent-free form used for all comparisons."""
    return strip_accents(text.lower()).replace("’", "'")


def _sub(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if (a, b) in _cheap:
        return CHEAP_SUB
    return 1.0


def _indel(word: str, i: int) -> float:
    """Cost of inserting/deleting word[i-1]; cheap when it doubles a neighbour."""
    c = word[i - 1]
    if c in "'-" or (i > 1 and word[i - 2] == c) or (i < len(word) and word[i] == c):
        return DOUBLE_LETTER  # doubled letter or a missing apostrophe ("dont")
    return 1.0


def _rows(s: str, t: str, limit: float):
    """Yield DP rows of the weighted OSA distance between s and t."""
    lt = len(t)
    prev2: list[float] = []
    prev = [0.0] * (lt + 1)
    for j in range(1, lt + 1):
        prev[j] = prev[j - 1] + _indel(t, j)
    yield prev
    for i in range(1, len(s) + 1):
        si = s[i - 1]
        del_cost = _indel(s, i)
        cur = [prev[0] + del_cost] + [0.0] * lt
        row_min = cur[0]
        for j in range(1, lt + 1):
            tj = t[j - 1]
            v = prev[j] + del_cost
            w = cur[j - 1] + _indel(t, j)
            if w < v:
                v = w
            w = prev[j - 1] + (0.0 if si == tj else _sub(si, tj))
            if w < v:
                v = w
            if i > 1 and j > 1 and si == t[j - 2] and s[i - 2] == tj and si != tj:
                w = prev2[j - 2] + TRANSPOSE
                if w < v:
                    v = w
            cur[j] = v
            if v < row_min:
                row_min = v
        if row_min > limit:
            return
        yield cur
        prev2, prev = prev, cur


def distance(s: str, t: str, limit: float = 99.0) -> float:
    """Weighted distance between whole words; returns > limit when too far."""
    if s == t:
        return 0.0
    if abs(len(s) - len(t)) * DOUBLE_LETTER > limit:
        return limit + 1
    last = None
    n = 0
    for n, last in enumerate(_rows(s, t, limit)):
        pass
    if last is None or n < len(s):
        return limit + 1
    return last[len(t)]


def prefix_distance(typed: str, word: str, limit: float = 99.0) -> float:
    """Smallest distance between *typed* and any prefix of *word*."""
    span = int(limit / DOUBLE_LETTER) + 1
    t = word[: len(typed) + span]
    last = None
    n = 0
    for n, last in enumerate(_rows(typed, t, limit)):
        pass
    if last is None or n < len(typed):
        return limit + 1
    lo = max(0, len(typed) - span)
    return min(last[lo:])


_PAIRS = [
    ("tch", "ch"), ("sch", "sk"), ("ght", "t"), ("igh", "i"), ("ph", "f"),
    ("ck", "k"), ("wh", "w"), ("qu", "kw"), ("x", "ks"), ("dg", "j"),
]
_START = [("kn", "n"), ("wr", "r"), ("gn", "n"), ("ps", "s"), ("pn", "n"), ("gh", "g")]
_VOWELS = set("aeiouy")


def phonetic_key(word: str) -> str:
    """First sound + consonant skeleton (vowels dropped, doubles collapsed)."""
    w = "".join(c for c in fold(word) if c.isalpha())
    if not w:
        return ""
    for a, b in _START:
        if w.startswith(a):
            w = b + w[len(a):]
            break
    for a, b in _PAIRS:
        w = w.replace(a, b)
    w = w.replace("gh", "")  # though, through, dough
    out = []
    for i, c in enumerate(w):
        nxt = w[i + 1] if i + 1 < len(w) else ""
        if c == "c":
            c = "s" if nxt in ("e", "i", "y") else "k"
        elif c == "q":
            c = "k"
        elif c == "z":
            c = "s"
        elif c == "g" and nxt in ("e", "i", "y"):
            c = "j"
        out.append(c)
    if not out:
        return ""
    first = "a" if out[0] in _VOWELS else out[0]  # leading vowels sound alike
    key = [first]
    for c in out[1:]:
        if c in _VOWELS or c in "hw":
            continue
        if c != key[-1]:
            key.append(c)
    return "".join(key)
