"""Per-language personal data: favourite words, custom words, learned usage."""
from __future__ import annotations

import json
import logging
import os
import tempfile
from collections import Counter
from pathlib import Path

log = logging.getLogger(__name__)

MAX_BIGRAMS = 20_000


class UserDictionary:
    def __init__(self, path: Path):
        self.path = path
        self.favorites: set[str] = set()
        self.custom_words: set[str] = set()
        self.blocked: set[str] = set()
        self.counts: Counter[str] = Counter()
        self.bigrams: Counter[str] = Counter()  # "prev\tword"
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.favorites = {w for w in raw.get("favorites", []) if isinstance(w, str)}
            self.custom_words = {w for w in raw.get("custom_words", []) if isinstance(w, str)}
            self.blocked = {w for w in raw.get("blocked", []) if isinstance(w, str)}
            self.counts = Counter({k: int(v) for k, v in raw.get("counts", {}).items()})
            self.bigrams = Counter({k: int(v) for k, v in raw.get("bigrams", {}).items()})
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            log.warning("User dictionary %s unreadable: %s", self.path, exc)

    def save(self) -> None:
        if len(self.bigrams) > MAX_BIGRAMS:
            self.bigrams = Counter(dict(self.bigrams.most_common(MAX_BIGRAMS // 2)))
        data = {
            "favorites": sorted(self.favorites), "custom_words": sorted(self.custom_words),
            "blocked": sorted(self.blocked), "counts": dict(self.counts),
            "bigrams": dict(self.bigrams),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def learn(self, word: str, previous: str | None) -> None:
        self.counts[word] += 1
        if previous:
            self.bigrams[f"{previous}\t{word}"] += 1

    def followers(self, previous: str, limit: int = 20) -> list[tuple[str, int]]:
        prefix = f"{previous}\t"
        found = [(k[len(prefix):], c) for k, c in self.bigrams.items() if k.startswith(prefix)]
        found.sort(key=lambda kv: -kv[1])
        return found[:limit]

    def clear_learning(self) -> None:
        self.counts.clear()
        self.bigrams.clear()
