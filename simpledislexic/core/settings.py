"""Persistent, typed user settings stored as JSON."""
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1

AI_MODES = ("off", "partial", "on")
TIERS = ("low", "mid", "high")
THEMES = ("system", "light", "dark", "custom")
TYPING_MODES = ("writing_box", "system_wide")
APP_LANGUAGES = ("system", "en", "fr", "es")  # "system" follows the computer's language
SLIDERS = ("font_size", "ui_scale", "animation_speed", "read_rate")  # the ones with a padlock

DEFAULTS: dict[str, Any] = {
    "schema": SCHEMA_VERSION,
    "first_run_done": False,
    # appearance
    "app_language": "system",
    "theme": "system",
    "custom_colors": {
        "background": "#1e2430", "surface": "#2a3242", "text": "#f2f4f8",
        "accent": "#4f9dff", "highlight": "#ffd866",
    },
    "font_family": "",  # empty = system default
    "font_size": 15,
    "ui_scale": 1.0,
    "animations": True,
    "animation_speed": 1.0,  # multiplier: 0.5 = twice as fast, 2.0 = slower
    "dyslexia_spacing": False,
    "slider_locks": [],  # sliders (SLIDERS) frozen with their padlock
    # prediction
    "language": "en",
    "suggestion_count": 6,
    "learn_words": True,
    "typing_mode": "writing_box",
    # speech
    "read_rate": 0.0,  # -1.0 .. 1.0 (QTextToSpeech rate)
    "read_voice": "",
    "read_on_select": False,
    "natural_voice": True,  # use a downloaded natural voice instead of the system one
    "natural_voices": {"en": "", "es": "", "fr": ""},  # chosen voice id ("" = default)
    # device / AI
    "device_tier": "mid",
    "ai_mode": "off",
    "ai_model": "",  # empty = config.DEFAULT_AI_MODEL
    "ai_idle_minutes": 10,
    "ai_translate_target": "fr",
    "exam_mode": False,
    # updates
    "update_notify": True,  # check once a day and notify about a new version
    "update_announced": "",  # the last version that check notified about
    "update_last_check": 0,  # time of the last successful check (Unix seconds)
    # window geometry (-1 = let the system decide)
    "window_x": -1,
    "window_y": -1,
    "window_width": 380,
    "window_height": 440,
}


def _validate(key: str, value: Any) -> Any:
    """Return a sane value for *key*, falling back to the default when invalid."""
    default = DEFAULTS[key]
    choices = {"ai_mode": AI_MODES, "device_tier": TIERS, "theme": THEMES,
               "typing_mode": TYPING_MODES, "app_language": APP_LANGUAGES}
    if key in choices:
        return value if value in choices[key] else default
    if isinstance(default, bool):
        return value if isinstance(value, bool) else default
    if isinstance(default, (int, float)) and not isinstance(default, bool):
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return default
        ranges = {"font_size": (8, 48), "ui_scale": (0.5, 3.0), "animation_speed": (0.1, 4.0),
                  "read_rate": (-1.0, 1.0), "suggestion_count": (1, 12),
                  "ai_idle_minutes": (1, 240), "schema": (0, 10**6),
                  "update_last_check": (0, 10**12),
                  "window_x": (-1, 100_000), "window_y": (-1, 100_000),
                  "window_width": (260, 4000), "window_height": (160, 4000)}
        lo, hi = ranges.get(key, (float("-inf"), float("inf")))
        value = min(max(value, lo), hi)
        return type(default)(value)
    if isinstance(default, str):
        return value if isinstance(value, str) else default
    if key == "slider_locks":
        if not isinstance(value, (list, tuple)):
            return []
        return list(dict.fromkeys(v for v in value if isinstance(v, str) and v in SLIDERS))
    if isinstance(default, dict):
        if not isinstance(value, dict):
            return dict(default)
        merged = dict(default)
        merged.update({k: v for k, v in value.items() if k in default and isinstance(v, str)})
        return merged
    return value


class Settings:
    """Plain-Python settings store (Qt bridge lives in app.py)."""

    def __init__(self, path: Path):
        self.path = path
        self._data: dict[str, Any] = {k: (type(v)(v) if isinstance(v, (dict, list)) else v)
                                      for k, v in DEFAULTS.items()}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("Settings file unreadable (%s); using defaults", exc)
            backup = self.path.with_suffix(".broken.json")
            try:
                self.path.replace(backup)
            except OSError:
                pass
            return
        if not isinstance(raw, dict):
            return
        raw = self._migrate(raw)
        for key in DEFAULTS:
            if key in raw:
                self._data[key] = _validate(key, raw[key])
        self._data["schema"] = SCHEMA_VERSION

    @staticmethod
    def _migrate(raw: dict[str, Any]) -> dict[str, Any]:
        # Future schema migrations go here (raw["schema"] < SCHEMA_VERSION).
        return raw

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".settings-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, indent=2, sort_keys=True)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def get(self, key: str) -> Any:
        return self._data[key]

    def set(self, key: str, value: Any) -> bool:
        """Set a value; returns True when it changed. Unknown keys raise KeyError."""
        if key not in DEFAULTS:
            raise KeyError(key)
        value = _validate(key, value)
        if self._data[key] == value:
            return False
        self._data[key] = value
        return True

    def as_dict(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._data))
