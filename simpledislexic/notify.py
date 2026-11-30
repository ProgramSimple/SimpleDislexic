"""System notifications: tray balloon/toast, falling back to notify-send."""
from __future__ import annotations

import shutil
import subprocess
import sys

from PySide6.QtWidgets import QSystemTrayIcon

from simpledislexic import config


def notify(tray: QSystemTrayIcon | None, title: str, message: str) -> bool:
    """Show a desktop notification. Returns False if none could be shown."""
    if tray is not None and tray.isVisible() and QSystemTrayIcon.supportsMessages():
        tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 6000)
        return True
    if sys.platform.startswith("linux") and shutil.which("notify-send"):
        try:
            subprocess.Popen(["notify-send", "--app-name", config.APP_NAME, title, message],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            pass
    return False
