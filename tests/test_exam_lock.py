import json

import pytest

from simpledislexic.core.exam_lock import COOLDOWN_S, MAX_TRIES, ExamLock, enforce
from simpledislexic.core.settings import Settings


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def lock(tmp_path):
    return ExamLock(tmp_path / "exam_lock.json")


def test_set_and_verify(lock):
    assert lock.is_set() is False
    lock.set("secret1")
    assert lock.is_set() is True
    assert lock.verify("secret1") is True
    assert lock.verify("secret2") is False
    assert lock.verify("") is False


def test_file_never_holds_the_password(lock):
    lock.set("hunter22")
    text = lock.path.read_text(encoding="utf-8")
    assert "hunter22" not in text
    data = json.loads(text)
    assert set(data) >= {"salt", "hash", "iterations"}


def test_same_password_gets_a_new_salt(lock):
    lock.set("secret1")
    first = json.loads(lock.path.read_text(encoding="utf-8"))
    lock.set("secret1")
    second = json.loads(lock.path.read_text(encoding="utf-8"))
    assert first["salt"] != second["salt"] and first["hash"] != second["hash"]


@pytest.mark.parametrize("bad", ["", "abc", "    ", " \t\n "])
def test_short_or_blank_password_is_refused(lock, bad):
    with pytest.raises(ValueError):
        lock.set(bad)
    assert lock.is_set() is False


def test_unicode_forms_match(lock):
    lock.set("café!")  # é as one character
    assert lock.verify("café!") is True  # e + combining accent


@pytest.mark.parametrize("content", ["not json", "[]", '{"salt": "zz", "hash": "00"}', "{}"])
def test_corrupt_file_stays_locked(lock, content):
    lock.path.write_text(content, encoding="utf-8")
    assert lock.is_set() is True
    assert lock.verify("anything") is False


def test_clear(lock):
    lock.clear()  # nothing to remove: no error
    lock.set("secret1")
    lock.clear()
    assert lock.is_set() is False
    assert not lock.path.exists()


def test_throttle_after_wrong_passwords(tmp_path):
    clock = FakeClock()
    lock = ExamLock(tmp_path / "exam_lock.json", clock=clock)
    lock.set("secret1")
    for _ in range(MAX_TRIES - 1):
        assert lock.verify("wrong") is False
    assert lock.wait_seconds() == 0
    assert lock.verify("wrong") is False  # the last allowed try
    assert lock.wait_seconds() == COOLDOWN_S
    assert lock.verify("secret1") is False  # refused while waiting
    clock.now += COOLDOWN_S - 1
    assert lock.wait_seconds() == 1
    clock.now += 1
    assert lock.wait_seconds() == 0
    assert lock.verify("secret1") is True


def test_right_password_resets_the_count(tmp_path):
    lock = ExamLock(tmp_path / "exam_lock.json", clock=FakeClock())
    lock.set("secret1")
    for _ in range(MAX_TRIES - 1):
        lock.verify("wrong")
    assert lock.verify("secret1") is True
    for _ in range(MAX_TRIES - 1):
        lock.verify("wrong")
    assert lock.wait_seconds() == 0


def test_enforce_turns_exam_mode_on_when_locked(tmp_path, lock):
    settings = Settings(tmp_path / "settings.json")
    enforce(settings, lock)
    assert settings.get("exam_mode") is False
    lock.set("secret1")
    enforce(settings, lock)
    assert settings.get("exam_mode") is True
