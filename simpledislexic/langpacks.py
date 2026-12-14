"""Language packs: English is bundled, others are downloaded once and verified.

Pack files are downloaded straight from the GitHub repository: the copies in
``dist/lang/`` at the git tag ``config.LANGPACK_TAG`` (a tag, not ``main``, so
later edits to the word lists can never break the checksums of released apps).
The same files attached to that tag's GitHub release are the fallback.
Their SHA-256 checksums are pinned in ``data/langpacks.json`` so a tampered or
truncated download is rejected.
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
from simpledislexic.i18n import N_, tr

log = logging.getLogger(__name__)

LANGUAGE_NAMES = {"en": N_("English"), "fr": N_("Français (French)"),
                  "es": N_("Español (Spanish)")}  # tr() them to show them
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
    return [{"code": l, "name": tr(LANGUAGE_NAMES[l]) if l in LANGUAGE_NAMES else l,
             "installed": is_installed(l),
             "bundled": l in BUNDLED} for l in langs]


REPO_LANG_DIR = "dist/lang"


def asset_urls(filename: str) -> list[str]:
    """Where *filename* is downloaded from, in order: the repository's own copy
    at the pinned tag, then the file attached to that tag's release."""
    repo, tag = config.UPDATE_REPO, config.LANGPACK_TAG
    return [
        f"https://raw.githubusercontent.com/{repo}/{tag}/{REPO_LANG_DIR}/{filename}",
        f"https://github.com/{repo}/releases/download/{tag}/{filename}",
    ]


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
        raise LangPackError(tr("Unknown language pack: {lang}", lang=lang))
    if "OWNER/" in config.UPDATE_REPO:
        raise LangPackError(tr("The download server is not configured yet "
                               "(set UPDATE_REPO in config.py)."))
    download_files(files, install_dir(), lambda f: asset_urls(f.name), progress, session,
                   cancelled)


def download_files(files: list[PackFile], dest: Path, urls_for: Callable[[PackFile], list[str]],
                   progress: Callable[[float], None] | None = None,
                   session: requests.Session | None = None,
                   cancelled: Callable[[], bool] = lambda: False) -> None:
    """Download *files* into *dest*, trying ``urls_for(file)`` in order and checking
    each against its pinned SHA-256. Files are only moved into place once all of
    them verified, so a failure never leaves a half-installed set."""
    http = session or requests.Session()
    total = sum(f.size for f in files) or 1
    done = 0
    dest.mkdir(parents=True, exist_ok=True)
    staged: list[tuple[Path, Path]] = []
    try:
        for f in files:
            fd, tmp_name = tempfile.mkstemp(dir=dest, prefix=f".{f.name}.", suffix=".part")
            os.close(fd)
            tmp = Path(tmp_name)
            staged.append((tmp, dest / f.name))
            done += _fetch(http, f, urls_for(f), tmp, done, total, progress, cancelled)
        for tmp, final in staged:
            os.replace(tmp, final)
        staged.clear()
    finally:
        for tmp, _ in staged:
            try:
                tmp.unlink()
            except OSError:
                pass


def _fetch(http: requests.Session, f: PackFile, urls: list[str], tmp: Path, done: int,
           total: int, progress: Callable[[float], None] | None,
           cancelled: Callable[[], bool]) -> int:
    """Download *f* into *tmp* from the first of *urls* that has it; return its size."""
    problem = ""
    for url in urls:
        got = 0
        h = hashlib.sha256()
        try:
            with tmp.open("wb") as out, http.get(url, stream=True, timeout=30) as resp:
                if resp.status_code != 200:
                    problem = tr("Download failed (HTTP {status}).", status=resp.status_code)
                    log.info("%s: HTTP %s", url, resp.status_code)
                    continue
                for block in resp.iter_content(CHUNK):
                    if cancelled():
                        raise LangPackError(tr("Download cancelled."))
                    out.write(block)
                    h.update(block)
                    got += len(block)
                    if progress:
                        progress(min((done + got) / total, 1.0))
        except requests.RequestException as exc:
            problem = tr("Network error: {error}", error=exc)
            log.info("%s: %s", url, exc)
            continue
        if h.hexdigest() != f.sha256:
            problem = tr("{file} is corrupted (checksum mismatch). Please retry.", file=f.name)
            log.warning("%s: checksum mismatch", url)
            continue
        return got
    raise LangPackError(problem or tr("Could not download {file}.", file=f.name))


def remove(lang: str) -> None:
    if lang in BUNDLED:
        return
    for f in manifest().get(lang, []):
        try:
            (install_dir() / f.name).unlink()
        except FileNotFoundError:
            pass
