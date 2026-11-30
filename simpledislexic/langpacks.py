"""Language packs: English is bundled, others are downloaded once and verified.

Pack files are published as assets of the GitHub release tagged
``config.LANGPACK_TAG``. Their SHA-256 checksums are pinned in
``data/langpacks.json`` so a tampered or truncated download is rejected.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests

from simpledislexic import config

log = logging.getLogger(__name__)

LANGUAGE_NAMES = {"en": "English", "fr": "Français (French)", "es": "Español (Spanish)"}
BUNDLED = {"en"}
CHUNK = 64 * 1024


@dataclass(frozen=True)
class PackFile:
    name: str
    sha256: str
    size: int


class LangPackError(Exception):
    pass


def manifest() -> dict[str, list[PackFile]]:
    raw = json.loads((config.PACKAGE_DIR / "data" / "langpacks.json").read_text(encoding="utf-8"))
    return {lang: [PackFile(f["file"], f["sha256"], int(f["size"])) for f in files]
            for lang, files in raw.items()}


def install_dir() -> Path:
    path = config.data_dir() / "lang"
    path.mkdir(parents=True, exist_ok=True)
    return path


def lexicon_paths(lang: str) -> tuple[Path, Path | None] | None:
    """(word list, fixes list or None) for an installed language, else None."""
    for base in (config.BUNDLED_LANG_DIR, install_dir()):
        words = base / f"{lang}.tsv.gz"
        if words.exists():
            fixes = base / f"{lang}.fixes.tsv.gz"
            return words, (fixes if fixes.exists() else None)
    return None


def is_installed(lang: str) -> bool:
    return lexicon_paths(lang) is not None


def available_languages() -> list[dict]:
    langs = sorted(set(BUNDLED) | set(manifest()), key=lambda l: (l != "en", l))
    return [{"code": l, "name": LANGUAGE_NAMES.get(l, l), "installed": is_installed(l),
             "bundled": l in BUNDLED} for l in langs]


def asset_url(filename: str) -> str:
    return f"https://github.com/{config.UPDATE_REPO}/releases/download/{config.LANGPACK_TAG}/{filename}"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def download(lang: str, progress: Callable[[float], None] | None = None,
             session: requests.Session | None = None, cancelled: Callable[[], bool] = lambda: False
             ) -> None:
    """Download and verify every file of *lang*; files are only moved into place
    once all of them verified, so a failure never leaves a half-installed pack."""
    files = manifest().get(lang)
    if not files:
        raise LangPackError(f"Unknown language pack: {lang}")
    if "OWNER/" in config.UPDATE_REPO:
        raise LangPackError("The download server is not configured yet "
                            "(set UPDATE_REPO in config.py).")
    http = session or requests.Session()
    total = sum(f.size for f in files) or 1
    done = 0
    dest = install_dir()
    staged: list[tuple[Path, Path]] = []
    try:
        for f in files:
            fd, tmp_name = tempfile.mkstemp(dir=dest, prefix=f".{f.name}.", suffix=".part")
            tmp = Path(tmp_name)
            staged.append((tmp, dest / f.name))
            h = hashlib.sha256()
            try:
                with os.fdopen(fd, "wb") as out, http.get(asset_url(f.name), stream=True,
                                                          timeout=30) as resp:
                    if resp.status_code != 200:
                        raise LangPackError(f"Download failed (HTTP {resp.status_code}).")
                    for block in resp.iter_content(CHUNK):
                        if cancelled():
                            raise LangPackError("Download cancelled.")
                        out.write(block)
                        h.update(block)
                        done += len(block)
                        if progress:
                            progress(min(done / total, 1.0))
            except requests.RequestException as exc:
                raise LangPackError(f"Network error: {exc}") from exc
            if h.hexdigest() != f.sha256:
                raise LangPackError(f"{f.name} is corrupted (checksum mismatch). Please retry.")
        for tmp, final in staged:
            os.replace(tmp, final)
        staged.clear()
    finally:
        for tmp, _ in staged:
            try:
                tmp.unlink()
            except OSError:
                pass


def remove(lang: str) -> None:
    if lang in BUNDLED:
        return
    for f in manifest().get(lang, []):
        try:
            (install_dir() / f.name).unlink()
        except FileNotFoundError:
            pass
