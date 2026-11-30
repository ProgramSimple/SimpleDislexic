"""Word prediction engine: prefix, known-misspelling and dyslexia-aware fuzzy
suggestions, personalised by favourites and learned usage."""
from __future__ import annotations

import heapq
import math
import re
from dataclasses import dataclass, field

from simpledislexic.predictor.fuzzy import (
    distance, fold, phonetic_key, prefix_distance,
)
from simpledislexic.predictor.lexicon import Lexicon
from simpledislexic.predictor.user_dict import UserDictionary

_L = r"[^\W\d_]"  # any letter
FRAGMENT_RE = re.compile(rf"({_L}(?:{_L}|['’-](?={_L}))*['’]?)$")
WORD_RE = re.compile(rf"{_L}+(?:['’-]{_L}+)*")
ELISION_LANGS = {"fr", "it"}

FAVORITE_BOOST = 250
FIX_BONUS = 150
FIX_EXACT_BONUS = 300
FUZZY_PENALTY = 100
DISTANCE_PENALTY = 150
MIN_FUZZY_LEN = 3
SENSITIVE_MIN_LEN = 4
EXACT_BONUS = 60  # keep the user's own (correctly spelled) word visible
PROPER_NOUN_PENALTY = 120  # "Diego" is rarely meant when typing "dog"
FIX_PREFIX_MIN_LEN = 4
SIMILAR_SHORT_MIN_SCORE = 450
MAX_DP = 700  # cap on fuzzy comparisons per keystroke (keeps typing smooth)

_FIRST_GROUPS = ["bdpq", "mn", "ckqs", "fv", "gj", "aeiouy", "wu", "sz"]


@dataclass(frozen=True)
class Suggestion:
    word: str
    score: float
    kind: str  # "prefix" | "fix" | "fuzzy" | "next" | "similar"


@dataclass
class Prediction:
    fragment: str  # text (left of the cursor) a chosen suggestion replaces
    previous: str | None
    suggestions: list[Suggestion] = field(default_factory=list)


def split_context(text_before_cursor: str, language: str = "en") -> tuple[str, str | None]:
    """Return (current fragment, previous word) for the text left of the cursor."""
    m = FRAGMENT_RE.search(text_before_cursor)
    fragment = m.group(1) if m else ""
    if language in ELISION_LANGS and fragment:
        # French elision: "qu'il", "l'école" -> predict the part after the apostrophe
        parts = re.split(r"['’]", fragment)
        if len(parts) > 1 and len(parts[0]) <= 3:
            fragment = parts[-1]
    rest = text_before_cursor[: len(text_before_cursor) - len(fragment)]
    tail = re.split(r"[.!?\n]", rest)[-1]  # previous word must be in this sentence
    words = WORD_RE.findall(tail)
    previous = fold(words[-1]) if words else None
    return fragment, previous


def max_distance(length: int) -> float:
    if length <= 4:
        return 1.0
    if length <= 7:
        return 2.0
    return 3.0


def first_letters(typed: str) -> set[str]:
    letters = {typed[0]}
    for g in _FIRST_GROUPS:
        if typed[0] in g:
            letters.update(g)
    if len(typed) > 1:
        letters.add(typed[1])  # swapped first two letters
    return letters


class Predictor:
    def __init__(self, lexicon: Lexicon, user: UserDictionary, language: str = "en"):
        self.lexicon = lexicon
        self.user = user
        self.language = language
        lexicon.add_many(sorted(user.custom_words))

    # ---------- scoring ----------
    def _boost(self, word: str, previous: str | None) -> float:
        key = fold(word)
        b = FAVORITE_BOOST if key in self.user.favorites else 0.0
        c = self.user.counts.get(key, 0)
        if c:
            b += min(200.0, 40.0 * math.log2(1 + c))
        if previous:
            bc = self.user.bigrams.get(f"{previous}\t{key}", 0)
            if bc:
                b += min(250.0, 60.0 * math.log2(1 + bc))
        return b

    def _base(self, word: str) -> float:
        return float(self.lexicon.scores.get(word, 0))

    def _allowed(self, word: str) -> bool:
        return fold(word) not in self.user.blocked

    # ---------- public API ----------
    def predict(self, text_before_cursor: str, limit: int = 6) -> Prediction:
        fragment, previous = split_context(text_before_cursor, self.language)
        result = Prediction(fragment, previous)
        if not fragment:
            result.suggestions = self._next_words(previous, limit)
            return result
        typed = fold(fragment)
        found: dict[str, Suggestion] = {}

        def offer(word: str, score: float, kind: str) -> None:
            if not self._allowed(word):
                return
            if word in self.lexicon.sensitive and (kind != "prefix"
                                                   or len(typed) < SENSITIVE_MIN_LEN):
                return  # never *guess* an offensive word
            old = found.get(word)
            if old is None or score > old.score:
                found[word] = Suggestion(word, score, kind)

        for w in self.lexicon.prefix_matches(typed, limit=60):
            exact = EXACT_BONUS if fold(w) == typed else 0
            offer(w, self._base(w) + self._boost(w, previous) + exact, "prefix")

        exact_fix = self.lexicon.fixes.get(typed)
        if exact_fix:
            offer(exact_fix, self._base(exact_fix) + self._boost(exact_fix, previous)
                  + FIX_EXACT_BONUS, "fix")
        if len(typed) >= FIX_PREFIX_MIN_LEN:
            for w in self.lexicon.fix_matches(typed, max_extra=3):
                offer(w, self._base(w) + self._boost(w, previous) + FIX_BONUS, "fix")

        if len(typed) >= MIN_FUZZY_LEN:
            self._fuzzy(typed, previous, offer)

        ranked = sorted(found.values(), key=lambda s: (-s.score, s.word))
        result.suggestions = [Suggestion(self.match_case(s.word, fragment), s.score, s.kind)
                              for s in ranked[:limit]]
        return result

    def _fuzzy(self, typed: str, previous: str | None, offer) -> None:
        limit = max_distance(len(typed))
        lt = len(typed)
        tkey = phonetic_key(typed)
        tset = set(typed)
        min_shared = len(tset) - int(limit * 2)
        scores = self.lexicon.scores

        # sounds-alike candidates first (fone -> phone), then frequency-ordered pool
        phon = [(w, fold(w)) for w in self.lexicon.same_sound(typed)[:200]]
        phon += [(w, fold(w)) for w in self.lexicon.phonetic_prefix_matches(typed, limit=80)]
        pool = self.lexicon.pool(first_letters(typed))
        merged = phon + heapq.nlargest(4000, pool, key=lambda c: scores[c[0]])
        checked = 0
        seen: set[str] = set()
        for w, f in merged:
            if w in seen:
                continue
            seen.add(w)
            if len(f) < lt - 2 * limit:
                continue
            head = f[: lt + 2]
            if len(tset & set(head)) < min_shared:
                continue
            checked += 1
            if checked > MAX_DP:
                break
            d = self._word_distance(typed, f, tkey, phonetic_key(w), limit)
            if d <= 0 or d > limit:
                continue
            penalty = PROPER_NOUN_PENALTY if w[:1].isupper() else 0
            offer(w, scores[w] + self._boost(w, previous) - FUZZY_PENALTY - penalty
                  - DISTANCE_PENALTY * d, "fuzzy")

    @staticmethod
    def _word_distance(typed: str, f: str, tkey: str, wkey: str, limit: float) -> float:
        """Distance used for ranking; sounding alike makes a spelling much closer."""
        lt = len(typed)
        same_sound = wkey == tkey and len(tkey) >= 2 and abs(len(f) - lt) <= 1
        wide = limit + 1.5 if same_sound else limit
        d = distance(typed, f, wide) if abs(len(f) - lt) * 0.5 <= wide else wide + 1
        if same_sound and d <= wide:
            d *= 0.5  # "fone" ~ "phone"
        elif d > limit:
            d = limit + 1
        if len(f) > lt:
            pd = prefix_distance(typed, f, limit) + 0.5
            if len(tkey) >= 3 and wkey.startswith(tkey) and pd <= limit + 0.5:
                pd = max(0.5, pd - 0.5)  # half-typed word that already sounds right
            d = min(d, pd)
        return d

    def _next_words(self, previous: str | None, limit: int) -> list[Suggestion]:
        out: list[Suggestion] = []
        names: set[str] = set()

        def add(word: str, score: float) -> None:
            canon = self.lexicon.lookup(word) or word
            if canon not in names and self._allowed(canon):
                names.add(canon)
                out.append(Suggestion(self.match_case(canon, ""), score, "next"))

        if previous:
            for word, count in self.user.followers(previous, limit * 2):
                add(word, 1000.0 + count)
        for w in sorted(self.user.favorites, key=lambda x: -self.user.counts.get(x, 0)):
            add(w, 500.0)
        if len(out) < limit:
            for w in self.lexicon.top_words(limit * 2):
                add(w, self._base(w))
        return out[:limit]

    def similar(self, word: str, limit: int = 8) -> list[Suggestion]:
        """Words that look or sound like *word* (shown for a selected word)."""
        typed = fold(word)
        if not typed or not WORD_RE.fullmatch(typed):
            return []
        lim = max_distance(len(typed))
        tkey = phonetic_key(typed)
        found: dict[str, float] = {}
        fix = self.lexicon.fixes.get(typed)
        if fix:
            found[fix] = self._base(fix) + FIX_EXACT_BONUS
        candidates = [(w, fold(w)) for w in self.lexicon.same_sound(typed)[:200]]
        candidates += self.lexicon.pool(first_letters(typed))
        checked = 0
        for w, f in candidates:
            if f == typed or w in found or w in self.lexicon.sensitive:
                continue
            if abs(len(f) - len(typed)) > 2 * lim:
                continue
            if len(f) < 2 or (len(f) <= 3 and self.lexicon.scores[w] < SIMILAR_SHORT_MIN_SCORE):
                continue  # skip obscure abbreviations ("bf", "db")
            checked += 1
            if checked > MAX_DP * 3:
                break
            wkey = phonetic_key(w)
            same = wkey == tkey and len(tkey) >= 2
            d = distance(typed, f, lim + 1.5 if same else lim)
            if same and d <= lim + 1.5:
                d *= 0.5
            if d <= lim:
                penalty = PROPER_NOUN_PENALTY if w[:1].isupper() else 0
                found[w] = self._base(w) - DISTANCE_PENALTY * d - penalty
        ranked = sorted(found.items(), key=lambda kv: (-kv[1], kv[0]))
        return [Suggestion(self.match_case(w, word), s, "similar")
                for w, s in ranked if self._allowed(w)][:limit]

    def accept(self, word: str, previous: str | None, learn: bool = True) -> None:
        if learn and WORD_RE.fullmatch(word):
            self.user.learn(fold(word), previous)

    def match_case(self, word: str, typed: str) -> str:
        if self.language == "en" and (word == "i" or word.startswith("i'")):
            word = "I" + word[1:]
        if len(typed) > 1 and typed.isupper():
            return word.upper()
        if typed[:1].isupper():
            return word[:1].upper() + word[1:]
        return word

    # ---------- personal dictionary ----------
    def add_custom_word(self, word: str) -> bool:
        w = word.strip()
        if not WORD_RE.fullmatch(w):
            return False
        self.user.custom_words.add(w)
        self.user.blocked.discard(fold(w))
        self.lexicon.add(w)
        return True

    def remove_custom_word(self, word: str) -> None:
        self.user.custom_words.discard(word)

    def set_favorite(self, word: str, favorite: bool) -> None:
        w = word.strip()
        if not WORD_RE.fullmatch(w):
            return
        if favorite:
            self.user.favorites.add(fold(w))
            if self.lexicon.lookup(w) is None:
                self.add_custom_word(w)
        else:
            self.user.favorites.discard(fold(w))

    def block_word(self, word: str) -> None:
        self.user.blocked.add(fold(word))
        self.user.favorites.discard(fold(word))
