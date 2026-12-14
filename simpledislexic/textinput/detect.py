"""Can this session do system-wide prediction (typing in other apps)?"""
from __future__ import annotations

import os
import sys

from simpledislexic.i18n import N_, tr


def system_wide_support() -> tuple[bool, str]:
    """Return (supported, explanation)."""
    if sys.platform == "win32":
        ok, why = True, ""
    elif sys.platform == "darwin":
        ok, why = True, N_("macOS will ask you to allow SimpleDislexic under "
                           "System Settings > Privacy & Security > Accessibility.")
    else:
        session = os.environ.get("XDG_SESSION_TYPE", "").lower()
        if session == "wayland" or (os.environ.get("WAYLAND_DISPLAY") and session != "x11"):
            return False, N_("Your desktop uses Wayland, which does not let apps watch typing "
                             "in other windows. Use the writing box, or log in with an \"X11\" "
                             "session to predict in every app.")
        if not os.environ.get("DISPLAY"):
            return False, N_("No graphical X11 display was found.")
        ok, why = True, ""
    try:
        import pynput  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - any import failure means unsupported
        return False, tr("The keyboard helper (pynput) is not available: {error}", error=exc)
    return ok, why
