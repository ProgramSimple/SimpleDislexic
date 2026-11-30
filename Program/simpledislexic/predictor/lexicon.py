"""In-memory word list with frequency scores and fast lookups."""
from __future__ import annotations

import bisect
import gzip
import heapq
from pathlib import Path

from simpledislexic.predictor.fuzzy import fold, phonetic_key

DEFAULT_CUSTOM_SCORE = 450  # "common word" level on the 0-800 Zipf*100 scale
FUZZY_POOL_SIZE = 30_000  # only the most frequent words are fuzzy candidates
_HIGH = "\U0010ffff"


class Lexicon:
    """Words are stored in their canonical spelling ("I'm", "Paris", "élève")."""

    def __init__(self, entries: dict[str, int], sensitive: set[str] | None = None,
                 fixes: dict[str, str] | None = None):
        self.scores: dict[str, int] = dict(entries)
        self.sensitive: set[str] = set(sensitive or ())
        known = {fold(w) for w in self.scores}
        self.fixes: dict[str, str] = {}
        for wrong, right in (fixes or {}).items():
            if right in self.scores and fold(wrong) not in known:
                self.fixes[fold(wrong)] = right
        self._rebuild()

    @classmethod
    def load(cls, path: Path, fixes_path: Path | None = None) -> "Lexicon":
        entries: dict[str, int] = {}
        sensitive: set[str] = set()
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                parts = line.rstrip("\n").split("\t")
                if not parts[0]:
                    continue
                try:
                    entries[parts[0]] = int(parts[1]) if len(parts) > 1 else 0
                except ValueError:
                    entries[parts[0]] = 0
                if len(parts) > 2 and parts[2] == "s":
                    sensitive.add(parts[0])
        if not entries:
            raise ValueError(f"empty lexicon: {path}")
        fixes: dict[str, str] = {}
        if fixes_path is not None and fixes_path.exists():
            with gzip.open(fixes_path, "rt", encoding="utf-8") as fh:
                for line in fh:
                    wrong, _, right = line.rstrip("\n").partition("\t")
                    if wrong and right:
                        fixes[wrong] = right
        return cls(entries, sensitive, fixes)

    def _rebuild(self) -> None:
        by_fold = sorted((fold(w), w) for w in self.scores)
        self._fold_keys = [f for f, _ in by_fold]
        self._fold_words = [w for _, w in by_fold]
        self.canonical: dict[str, str] = {}
        for f, w in by_fold:  # prefer the most frequent spelling for a folded form
            if f not in self.canonical or self.scores[w] > self.scores[self.canonical[f]]:
                self.canonical[f] = w
        by_key = sorted((phonetic_key(w), w) for w in self.scores)
        self._phon_keys = [k for k, _ in by_key]
        self._phon_words = [w for _, w in by_key]
        # fuzzy pool, bucketed by first folded letter, most frequent first
        top = heapq.nlargest(FUZZY_POOL_SIZE, self.scores, key=self.scores.__getitem__)
        self._pool: dict[str, list[tuple[str, str]]] = {}
        for w in top:
            if w in self.sensitive:
                continue
            f = fold(w)
            self._pool.setdefault(f[0], []).append((w, f))
        self._fix_keys = sorted(self.fixes)
        self._prefix_cache: dict[str, list[str]] = {}

    def __contains__(self, word: str) -> bool:
        return word in self.scores

    def __len__(self) -> int:
        return len(self.scores)

    def lookup(self, text: str) -> str | None:
        """Canonical spelling of *text* if it is a known word."""
        return self.canonical.get(fold(text))

    def add(self, word: str, score: int = DEFAULT_CUSTOM_SCORE) -> None:
        self.add_many([word], score)

    def add_many(self, words, score: int = DEFAULT_CUSTOM_SCORE) -> None:
        changed = False
        for word in words:
            if self.scores.get(word, -1) < score:
                self.scores[word] = score
                self.fixes.pop(fold(word), None)
                changed = True
        if changed:
            self._rebuild()

    @staticmethod
    def _range(keys: list[str], prefix: str) -> tuple[int, int]:
        return bisect.bisect_left(keys, prefix), bisect.bisect_left(keys, prefix + _HIGH)

    def prefix_matches(self, prefix: str, limit: int = 60) -> list[str]:
        """Most frequent words starting with *prefix* (case/accent-insensitive)."""
        key = fold(prefix)
        cache_key = f"{key}\x00{limit}"
        cached = self._prefix_cache.get(cache_key)
        if cached is not None:
            return cached
        lo, hi = self._range(self._fold_keys, key)
        result = heapq.nlargest(limit, self._fold_words[lo:hi], key=self.scores.__getitem__)
        if len(key) <= 2:
            self._prefix_cache[cache_key] = result
        return result

    def phonetic_prefix_matches(self, fragment: str, limit: int = 100) -> list[str]:
        key = phonetic_key(fragment)
        if len(key) < 2:
            return []
        lo, hi = self._range(self._phon_keys, key)
        return heapq.nlargest(limit, self._phon_words[lo:hi], key=self.scores.__getitem__)

    def same_sound(self, word: str) -> list[str]:
        key = phonetic_key(word)
        lo = bisect.bisect_left(self._phon_keys, key)
        hi = bisect.bisect_right(self._phon_keys, key)
        return self._phon_words[lo:hi]

    def fix_matches(self, fragment: str, limit: int = 5, max_extra: int = 3) -> list[str]:
        """Corrections for known misspellings starting with *fragment* that are at
        most *max_extra* letters longer than it."""
        key = fold(fragment)
        lo, hi = self._range(self._fix_keys, key)
        seen: list[str] = []
        for k in self._fix_keys[lo:hi]:
            if len(k) > len(key) + max_extra:
                continue
            right = self.fixes[k]
            if right not in seen:
                seen.append(right)
        seen.sort(key=lambda w: -self.scores.get(w, 0))
        return seen[:limit]

    def top_words(self, limit: int) -> list[str]:
        if "\x00top" not in self._prefix_cache:
            self._prefix_cache["\x00top"] = heapq.nlargest(
                50, (w for w in self.scores if w not in self.sensitive),
                key=self.scores.__getitem__)
        return self._prefix_cache["\x00top"][:limit]

    def pool(self, first_letters: set[str]) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for c in first_letters:
            out.extend(self._pool.get(c, ()))
        return out
