import json

import pytest

from simpledislexic.ai import tasks
from simpledislexic.ai.manager import EXAM_BLOCK_MESSAGE, default_ai_mode, effective_policy
from simpledislexic.core.device import recommend_tier
from simpledislexic.core.settings import DEFAULTS, Settings
from simpledislexic.textinput.tracker import MAX_CONTEXT, TypingTracker


# ---------- settings ----------
def test_settings_defaults_and_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    s = Settings(path)
    assert s.get("theme") == "system" and s.get("exam_mode") is False
    assert s.set("theme", "dark") is True
    assert s.set("theme", "dark") is False  # unchanged
    s.save()
    assert Settings(path).get("theme") == "dark"


@pytest.mark.parametrize("key,value,expected", [
    ("theme", "purple", "system"),
    ("ai_mode", "maybe", "off"),
    ("font_size", 999, 48),
    ("font_size", "big", 15),
    ("ui_scale", 0.01, 0.5),
    ("animations", "yes", True),
    ("exam_mode", 1, False),  # ints are not booleans
    ("window_width", 10.7, 260),
    ("update_last_check", -5, 0),
    ("slider_locks", ["font_size", "read_rate"], ["font_size", "read_rate"]),
    ("slider_locks", "font_size", []),
    ("slider_locks", ["font_size", 3, "font_size", "nope"], ["font_size"]),
])
def test_settings_validation(tmp_path, key, value, expected):
    s = Settings(tmp_path / "s.json")
    s.set(key, value)
    assert s.get(key) == expected


def test_settings_unknown_key(tmp_path):
    with pytest.raises(KeyError):
        Settings(tmp_path / "s.json").set("nope", 1)


def test_settings_corrupt_file_is_backed_up(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{broken")
    s = Settings(path)
    assert s.get("theme") == DEFAULTS["theme"]
    assert (tmp_path / "settings.broken.json").exists()


def test_settings_ignores_unknown_and_bad_values(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": "dark", "zzz": 1, "custom_colors": {"accent": "#ff0000",
                                                                            "evil": "x"}}))
    s = Settings(path)
    assert s.get("theme") == "dark"
    assert s.get("custom_colors")["accent"] == "#ff0000"
    assert "evil" not in s.get("custom_colors")


# ---------- device tier ----------
@pytest.mark.parametrize("ram,cores,tier", [
    (4, 4, "low"), (8, 2, "low"), (8, 4, "mid"), (7.3, 14, "mid"), (16, 8, "high"), (32, 4, "mid"),
])
def test_recommend_tier(ram, cores, tier):
    assert recommend_tier(ram, cores) == tier


# ---------- AI policy ----------
@pytest.mark.parametrize("tier", ["low", "mid", "high"])
@pytest.mark.parametrize("mode", ["off", "partial", "on"])
@pytest.mark.parametrize("exam", [False, True])
def test_ai_policy_matrix(tier, mode, exam):
    p = effective_policy(tier, mode, exam)
    if exam:
        assert p.mode == "off" and p.reason == EXAM_BLOCK_MESSAGE
    elif tier == "low":
        assert p.mode == "off"
    else:
        assert p.mode == mode


def test_keep_alive():
    assert effective_policy("mid", "partial", False).keep_alive(10) == 0
    assert effective_policy("high", "on", False).keep_alive(10) == "10m"
    assert default_ai_mode("low") == "off" and default_ai_mode("high") == "on"


def test_ai_prompts():
    for task in tasks.TASKS:
        system, prompt = tasks.build(task, "hello", "en", "ja")
        assert "hello" in prompt and system
    assert "Japanese" in tasks.build("translate", "x", "en", "ja")[1]
    assert 'French word "chat"' in tasks.build("translate", "chat", "fr", "en")[1]
    with pytest.raises(ValueError):
        tasks.build("hack", "x")
    assert tasks.clean("<think>hmm</think>\n```\nHi\n```") == "Hi"
    assert tasks.is_single_word("don't") and not tasks.is_single_word("two words")


# ---------- system-wide typing tracker ----------
def test_tracker():
    t = TypingTracker()
    for ch in "I like dinasor":
        t.char(ch)
    t.backspace()
    assert t.text == "I like dinaso"
    assert t.replace_fragment("dinaso", "dinosaurs") == 6
    assert t.text == "I like dinosaurs "
    t.reset()
    assert t.text == ""
    for _ in range(MAX_CONTEXT + 50):
        t.char("a")
    assert len(t.text) == MAX_CONTEXT
