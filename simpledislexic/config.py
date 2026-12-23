"""Static application configuration and filesystem locations."""
from __future__ import annotations

import os
from pathlib import Path

from simpledislexic import __version__

APP_NAME = "SimpleDislexic"
ORG_NAME = "SimpleDislexic"
VERSION = __version__

# GitHub "owner/repo" that hosts releases (app updates + language packs).
UPDATE_REPO = os.environ.get("SIMPLEDISLEXIC_REPO", "ProgramSimple/SimpleDislexic")
LANGPACK_TAG = "langpacks-v1"  # release tag that holds language-pack assets
VOICE_TAG = "voices-v1"  # release tag of the optional natural-voice mirror

OLLAMA_URL = os.environ.get("SIMPLEDISLEXIC_OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_AI_MODEL = "gemma3:1b"

PACKAGE_DIR = Path(__file__).resolve().parent
BUNDLED_LANG_DIR = PACKAGE_DIR / "data" / "lang"
QML_DIR = PACKAGE_DIR / "qml"


def _platform_dir(kind: str) -> Path:
    """Per-user config/data dir without needing a QApplication."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / APP_NAME / kind
    if kind == "config":
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_NAME


def config_dir() -> Path:
    home = os.environ.get("SIMPLEDISLEXIC_HOME")
    path = Path(home) / "config" if home else _platform_dir("config")
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_dir() -> Path:
    home = os.environ.get("SIMPLEDISLEXIC_HOME")
    path = Path(home) / "data" if home else _platform_dir("data")
    path.mkdir(parents=True, exist_ok=True)
    return path
