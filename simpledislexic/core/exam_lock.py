"""Password lock for exam mode.

The person who turns exam mode on (a teacher, say) picks a temporary password.
Only a salted hash of it is written, to ``exam_lock.json`` in the settings
folder. While that file exists exam mode stays on, whatever settings.json says,
and it can only be turned off with the password. Turning exam mode off deletes
the file.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import os
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Callable

from simpledislexic.core.settings import Settings
from simpledislexic.i18n import tr

log = logging.getLogger(__name__)

MIN_LENGTH = 4
ITERATIONS = 200_000
MAX_TRIES = 5      # wrong passwords in a row before having to wait
COOLDOWN_S = 60    # seconds to wait after MAX_TRIES wrong passwords


def _normalise(password: str) -> bytes:
    # The same visible text typed differently (é vs e + accent) must match.
    return unicodedata.normalize("NFC", password).encode("utf-8")


def _hash(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", _normalise(password), salt, iterations)


class ExamLock:
    def __init__(self, path: Path, clock: Callable[[], float] = time.monotonic):
        self.path = path
        self._clock = clock
        self._fails = 0
        self._wait_until = 0.0

    def is_set(self) -> bool:
        return self.path.exists()

    def set(self, password: str) -> None:
        """Store a new password. Raises ValueError if it is too short, OSError if it can't be saved."""
        normal = unicodedata.normalize("NFC", password)
        if len(normal) < MIN_LENGTH or not normal.strip():
            raise ValueError(tr("Use at least {count} characters.", count=MIN_LENGTH))
        salt = os.urandom(16)
        data = {"v": 1, "iterations": ITERATIONS, "salt": salt.hex(),
                "hash": _hash(password, salt, ITERATIONS).hex()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".exam_lock-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        self._fails = 0
        self._wait_until = 0.0

    def wait_seconds(self) -> int:
        """Seconds left before another password may be tried (0 = try now)."""
        return max(0, math.ceil(self._wait_until - self._clock()))

    def verify(self, password: str) -> bool:
        """True if *password* matches. A missing or damaged lock file never matches."""
        if self.wait_seconds():
            return False
        if self._matches(password):
            self._fails = 0
            return True
        self._fails += 1
        if self._fails >= MAX_TRIES:
            self._fails = 0
            self._wait_until = self._clock() + COOLDOWN_S
        return False

    def _matches(self, password: str) -> bool:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            iterations = data["iterations"]
            if not isinstance(iterations, int) or not 1 <= iterations <= 10_000_000:
                raise ValueError("bad iteration count")
            salt, expected = bytes.fromhex(data["salt"]), bytes.fromhex(data["hash"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("Exam lock file unreadable (%s); exam mode stays on", exc)
            return False
        return hmac.compare_digest(_hash(password, salt, iterations), expected)

    def clear(self) -> None:
        """Delete the password. Raises OSError if the file can't be removed."""
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


def enforce(settings: Settings, lock: ExamLock) -> None:
    """At startup the lock file wins: if a password is set, exam mode is on."""
    if lock.is_set():
        settings.set("exam_mode", True)
