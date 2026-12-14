"""The app's own language (Settings → Appearance → App language).

Text is written in English: ``qsTr("…")`` in QML and ``tr("…")`` in Python
(``N_("…")`` marks text that is translated later, where it is shown). The
translations are plain JSON files, ``data/i18n/<lang>.json``, mapping each
English text to its translation; tests/test_i18n.py checks that every text
has one. Placeholders stay as they are: ``%1`` in QML, ``{name}`` in Python.
"""
from __future__ import annotations

import json
from functools import lru_cache

from PySide6.QtCore import QCoreApplication, QLocale, QTranslator

from simpledislexic import config

I18N_DIR = config.PACKAGE_DIR / "data" / "i18n"
LANGUAGES = ("en", "fr", "es")  # English is the text in the code itself
CONTEXT = "SimpleDislexic"


def N_(text: str) -> str:
    """Marks *text* for translation; translate it with tr() where it is shown."""
    return text


def tr(text: str, **values: object) -> str:
    """*text* in the app language, with ``{name}`` placeholders filled in."""
    out = QCoreApplication.translate(CONTEXT, text)
    return out.format(**values) if values else out


@lru_cache(maxsize=None)
def catalog(lang: str) -> dict[str, str]:
    path = I18N_DIR / f"{lang}.json"
    if lang == "en" or not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def resolve(choice: str, system: str | None = None) -> str:
    """The language to show for the *choice* setting ("system" follows the computer)."""
    if choice in LANGUAGES:
        return choice
    name = system if system is not None else QLocale.system().name()  # "fr_FR"
    code = name.split("_")[0].split("-")[0].lower()
    return code if code in LANGUAGES else "en"


class Translator(QTranslator):
    """Serves one language's JSON catalog to Qt (qsTr in QML, tr in Python)."""

    def __init__(self, lang: str):
        super().__init__()
        self.lang = lang
        self._catalog = catalog(lang)

    def translate(self, context, source_text, disambiguation=None, n=-1):  # noqa: ARG002
        return self._catalog.get(source_text, "")

    def isEmpty(self) -> bool:
        return not self._catalog

    def language(self) -> str:
        return self.lang


_installed: Translator | None = None


def apply(choice: str) -> str:
    """Show the app in the language for *choice*; returns the language used.
    QML text follows after QQmlEngine.retranslate()."""
    global _installed
    lang = resolve(choice)
    app = QCoreApplication.instance()
    if _installed is not None:
        if _installed.lang == lang:
            return lang
        if app is not None:
            app.removeTranslator(_installed)
        _installed = None
    if lang != "en" and app is not None:
        _installed = Translator(lang)
        app.installTranslator(_installed)
    return lang
