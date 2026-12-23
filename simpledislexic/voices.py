"""Natural read-aloud voices (Piper): downloaded once, verified, then used offline.

Each language offers a few voices, listed in ``data/voices.json``. They come
from the rhasspy/piper-voices repository on Hugging Face at a pinned commit
(voices get retrained under the same name, so ``main`` would break the pinned
checksums). An optional copy attached to this app's ``config.VOICE_TAG``
release is the fallback. Every voice's MODEL_CARD, which holds its licence, is
downloaded with it.

Only voices whose whole training chain uses openly licensed recordings are
listed; see NOTICE.md.
"""
from __future__ import annotations

import functools
import importlib.util
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests

from simpledislexic import config
from simpledislexic.i18n import N_, tr
from simpledislexic.langpacks import PackFile, download_files


# Every "description" in data/voices.json, so it can be translated (tests/test_voices.py).
DESCRIPTIONS = (N_("Man, American English"), N_("Woman, American English"),
                N_("Woman, British English"), N_("Man, French (France)"),
                N_("Woman, French (France)"), N_("Man, Spanish (Spain)"),
                N_("Woman, Spanish (Spain)"))
log = logging.getLogger(__name__)

HF_REPO = "rhasspy/piper-voices"


@dataclass(frozen=True)
class Voice:
    id: str
    lang: str
    model: str  # file stem; voices of one multi-speaker model share it
    name: str
    description: str
    speaker: int | None
    credit: str
    default: bool
    files: tuple[PackFile, ...]  # .onnx, .onnx.json, MODEL_CARD
    sources: tuple[str, ...]  # path of each file in the Hugging Face repo

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files)


def _raw() -> dict:
    return json.loads((config.PACKAGE_DIR / "data" / "voices.json").read_text(encoding="utf-8"))


def revision() -> str:
    return _raw()["revision"]


def manifest() -> dict[str, list[Voice]]:
    out: dict[str, list[Voice]] = {}
    for lang, items in _raw()["languages"].items():
        out[lang] = [
            Voice(id=v["id"], lang=lang, model=v["model"], name=v["name"],
                  description=v["description"], speaker=v["speaker"], credit=v["credit"],
                  default=bool(v["default"]),
                  files=tuple(PackFile(f["file"], f["sha256"], int(f["size"])) for f in v["files"]),
                  sources=tuple(f["src"] for f in v["files"]))
            for v in items]
    return out


def voices_for(lang: str) -> list[Voice]:
    return manifest().get(lang, [])


def get(lang: str, voice_id: str) -> Voice | None:
    """The voice *voice_id* of *lang*; the language's default if it isn't one of them."""
    options = voices_for(lang)
    for v in options:
        if v.id == voice_id:
            return v
    return next((v for v in options if v.default), options[0] if options else None)


def install_dir() -> Path:
    path = config.data_dir() / "voices"
    path.mkdir(parents=True, exist_ok=True)
    return path


def model_path(voice: Voice) -> Path | None:
    """The voice's .onnx file if every file of the voice is installed, else None."""
    base = install_dir()
    for f in voice.files:
        p = base / f.name
        if not p.is_file() or p.stat().st_size != f.size:
            return None
    return base / voice.files[0].name


def is_installed(voice: Voice) -> bool:
    return model_path(voice) is not None


def urls(voice: Voice, f: PackFile) -> list[str]:
    src = voice.sources[voice.files.index(f)]
    found = [f"https://huggingface.co/{HF_REPO}/resolve/{revision()}/{src}"]
    if "OWNER/" not in config.UPDATE_REPO:
        found.append(f"https://github.com/{config.UPDATE_REPO}/releases/download/"
                     f"{config.VOICE_TAG}/{f.name}")
    return found


def download(voice: Voice, progress: Callable[[float], None] | None = None,
             session: requests.Session | None = None,
             cancelled: Callable[[], bool] = lambda: False) -> None:
    download_files(list(voice.files), install_dir(), lambda f: urls(voice, f), progress,
                   session, cancelled)


def remove(voice: Voice) -> None:
    for f in voice.files:
        try:
            (install_dir() / f.name).unlink()
        except FileNotFoundError:
            pass


def in_use(lang: str, chosen_id: str) -> Voice | None:
    """The downloaded voice that reads *lang*: the chosen one, else the default,
    else any other downloaded one. None when no voice of *lang* is downloaded."""
    chosen = get(lang, chosen_id)
    chosen_key = chosen.id if chosen else ""
    # Compare ids: manifest() builds new Voice objects on every call.
    options = sorted(voices_for(lang), key=lambda v: (v.id != chosen_key, not v.default))
    return next((v for v in options if is_installed(v)), None)


def active(lang: str, chosen_id: str, enabled: bool) -> tuple[Path, int | None] | None:
    """(model path, speaker) of the natural voice to read *lang* with, or None
    to use the system voice."""
    if not enabled or not supported():
        return None
    voice = in_use(lang, chosen_id)
    path = model_path(voice) if voice else None
    return (path, voice.speaker) if path else None


def listing(lang: str, chosen_id: str) -> list[dict]:
    """The voices of *lang* for the settings page; "current" marks the one in use."""
    current = in_use(lang, chosen_id)
    return [{"id": v.id, "name": v.name, "description": tr(v.description), "credit": v.credit,
             "installed": is_installed(v), "sizeMb": round(v.size / 1e6),
             "current": current is not None and v.id == current.id}
            for v in voices_for(lang)]


@functools.lru_cache(maxsize=1)
def supported() -> bool:
    """Can this copy of the app run Piper and play its audio?"""
    if not all(importlib.util.find_spec(m) for m in ("piper_tts", "onnxruntime")):
        log.info("Natural voice unavailable: piper-tts is not installed")
        return False
    try:
        importlib.import_module("PySide6.QtMultimedia")
    except ImportError as exc:
        log.info("Natural voice unavailable: %s", exc)
        return False
    return True
