"""Manual update check against the project's GitHub releases (never automatic)."""
from __future__ import annotations

import re
from dataclasses import dataclass

import requests

from simpledislexic import config

API = "https://api.github.com/repos/{repo}/releases/latest"


@dataclass(frozen=True)
class UpdateInfo:
    available: bool
    latest: str
    url: str
    notes: str


class UpdateError(Exception):
    pass


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.3' -> (1, 2, 3); pre-release suffixes are ignored."""
    nums = re.findall(r"\d+", text.split("-")[0].split("+")[0])
    if not nums:
        raise ValueError(f"not a version: {text!r}")
    parts = [int(n) for n in nums[:4]]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def check(current: str = config.VERSION, session: requests.Session | None = None) -> UpdateInfo:
    if "OWNER/" in config.UPDATE_REPO:
        raise UpdateError("The update server is not configured yet (set UPDATE_REPO in config.py).")
    http = session or requests.Session()
    try:
        resp = http.get(API.format(repo=config.UPDATE_REPO), timeout=15,
                        headers={"Accept": "application/vnd.github+json",
                                 "User-Agent": f"{config.APP_NAME}/{current}"})
    except requests.RequestException as exc:
        raise UpdateError("Could not reach the update server. Check your internet connection.") from exc
    if resp.status_code == 404:
        raise UpdateError("No releases have been published yet.")
    if resp.status_code != 200:
        raise UpdateError(f"Update server error (HTTP {resp.status_code}).")
    try:
        data = resp.json()
        tag = str(data["tag_name"])
        available = is_newer(tag, current)
    except (ValueError, KeyError, TypeError) as exc:
        raise UpdateError("The update server sent an unexpected reply.") from exc
    return UpdateInfo(available, tag.lstrip("vV"), str(data.get("html_url", "")),
                      str(data.get("body") or "")[:2000])
