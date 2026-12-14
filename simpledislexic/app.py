"""Application entry point and the Python <-> QML bridge."""
from __future__ import annotations

import logging
import os
import signal
import sys
import threading
import time
import warnings
from typing import Any, Callable

from PySide6.QtCore import (
    Property, QObject, QRunnable, QThreadPool, QTimer, QUrl, Signal, Slot, Qt,
)
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QIcon, QPalette
from PySide6.QtQml import QQmlApplicationEngine, QQmlPropertyMap, qmlRegisterSingletonInstance
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from simpledislexic import config, i18n, langpacks, updates, voices
from simpledislexic.ai import tasks as ai_tasks
from simpledislexic.ai.manager import AI_WARNING, EXAM_BLOCK_MESSAGE, effective_policy
from simpledislexic.ai.ollama_client import AIError, OllamaClient
from simpledislexic.core import device
from simpledislexic.core.exam_lock import ExamLock, enforce as enforce_exam_lock
from simpledislexic.core.settings import DEFAULTS, Settings
from simpledislexic.i18n import tr
from simpledislexic.icons import IconProvider, app_icon
from simpledislexic.notify import notify
from simpledislexic.predictor.engine import Predictor, split_context
from simpledislexic.predictor.fuzzy import fold
from simpledislexic.predictor.lexicon import Lexicon
from simpledislexic.predictor.user_dict import UserDictionary
from simpledislexic.textinput.detect import system_wide_support
from simpledislexic.tts import Speech, sample_sentence

log = logging.getLogger("simpledislexic")


# --------------------------------------------------------------------------- threading
class _Dispatcher(QObject):
    """Runs callables on the main (GUI) thread."""

    call = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.call.connect(self._run, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _run(self, fn: Callable[[], None]) -> None:
        fn()


class _Job(QRunnable):
    def __init__(self, fn: Callable[[], Any], done: Callable[[Any], None],
                 failed: Callable[[str], None], dispatcher: _Dispatcher):
        super().__init__()
        self.fn, self.done, self.failed, self.dispatcher = fn, done, failed, dispatcher

    def run(self) -> None:
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001 - surfaced to the user, never crash
            log.warning("background job failed: %s", exc, exc_info=not isinstance(
                exc, (AIError, langpacks.LangPackError, updates.UpdateError)))
            msg = str(exc) or exc.__class__.__name__
            self.dispatcher.call.emit(lambda: self.failed(msg))
        else:
            self.dispatcher.call.emit(lambda: self.done(result))


# --------------------------------------------------------------------------- settings
class SettingsMap(QQmlPropertyMap):
    """Exposes settings to QML as bindable properties (``Settings.theme``).

    Python code is told about changes through ``listeners`` (plain callables):
    signals declared on a QQmlPropertyMap subclass never fire in PySide, and
    its methods cannot be used as slots, because the map's meta-object is dynamic.
    """

    def __init__(self, settings: Settings, exam_lock: ExamLock | None = None):
        with warnings.catch_warnings():
            # PySide only offers the (deprecated) plain constructor for subclasses.
            warnings.simplefilter("ignore", DeprecationWarning)
            super().__init__()
        self._settings = settings
        self._exam_lock = exam_lock
        self.listeners: list[Callable[[str], None]] = []
        for key, value in settings.as_dict().items():
            self.insert(key, value)
        self._save_timer = QTimer(self, singleShot=True, interval=400)
        self._save_timer.timeout.connect(settings.save)
        # A lambda, not a bound method: PySide would otherwise look the method up
        # as a Qt slot on QQmlPropertyMap's dynamic meta-object and fail.
        self.valueChanged.connect(lambda key, value: self.apply(key, value))

    def apply(self, key: str, value: Any) -> None:
        if key not in DEFAULTS:
            return
        if hasattr(value, "toVariant"):
            value = value.toVariant()
        if (key == "exam_mode" and value is not True and self._exam_lock is not None
                and self._exam_lock.is_set()):
            value = True  # password-locked: only Backend.disableExamMode can turn it off
        changed = self._settings.set(key, value)
        validated = self._settings.get(key)
        if self.value(key) != validated:
            self.insert(key, validated)  # QML wrote an invalid value: correct it
        if changed:
            self._save_timer.start()
            for listener in list(self.listeners):
                listener(key)

    def save_now(self) -> None:
        self._save_timer.stop()
        self._settings.save()


# --------------------------------------------------------------------------- backend
class Backend(QObject):
    suggestionsChanged = Signal()
    aiChanged = Signal()
    languagesChanged = Signal()
    languageStateChanged = Signal()
    updateStateChanged = Signal()
    wordsChanged = Signal()
    systemWideChanged = Signal()
    examLockChanged = Signal()
    voiceStateChanged = Signal()  # download busy / progress / message
    voiceOptionsChanged = Signal()  # the list of voices, or which one is in use
    toast = Signal(str)  # short in-app message
    requestSettings = Signal()
    requestShow = Signal()
    appLanguageChanged = Signal()  # Python-made text is in the new language
    _sw_event = Signal(str, str)  # from the keyboard-hook thread

    def __init__(self, settings: SettingsMap, raw: Settings, app: QApplication,
                 exam_lock: ExamLock):
        super().__init__()
        self._settings, self._raw, self._app = settings, raw, app
        self._exam_lock = exam_lock
        self._dispatch = _Dispatcher()
        self._pool = QThreadPool.globalInstance()
        self.tray: QSystemTrayIcon | None = None
        self.engine: QQmlApplicationEngine | None = None  # retranslated when the app language changes
        self._device = device.detect()

        # prediction state
        self._predictor: Predictor | None = None
        self._suggestions: list[dict] = []
        self._fragment = ""
        self._similar_mode = False
        self._last_fragment = ""
        self._last_previous: str | None = None

        # languages
        self._lang_busy = False
        self._lang_progress = 0.0
        self._lang_message = ""
        self._lang_pending = ""  # language being downloaded, shown as the choice meanwhile

        # natural voices
        self._voice_pending = ""  # voice being downloaded, shown as the choice meanwhile
        self._voice_busy = False
        self._voice_progress = 0.0
        self._voice_message = ""

        # AI
        self._ai = OllamaClient()
        self._ai_busy = False
        self._ai_title = ""
        self._ai_text = ""
        self._ai_error = ""
        self._ai_needs_model = False
        self._ai_progress = -1.0
        self._ai_open = False
        self._ai_cancel = threading.Event()
        self._ai_idle = QTimer(self, singleShot=True)
        self._ai_idle.timeout.connect(self._ai_went_idle)

        # updates
        self._update_state = "idle"  # idle|checking|available|current|error
        self._update_info: updates.UpdateInfo | None = None
        self._update_message = ""
        self._auto_checking = False
        self._update_timer = QTimer(self, singleShot=True)  # the daily check: see auto_check_updates
        self._update_timer.timeout.connect(self.auto_check_updates)
        self._notify_url = ""  # opened when the last notification is clicked

        # speech
        self.speech = Speech(self)

        # system-wide typing
        self._sw_supported, self._sw_reason = system_wide_support()
        self._sw = None
        self._bar_rect = (0, 0, 0, 0)  # physical pixels, for the click filter
        self._sw_event.connect(self._on_sw_event, Qt.ConnectionType.QueuedConnection)

        settings.listeners.append(self._on_setting)
        self._load_language(self._raw.get("language"), initial=True)
        self._configure_speech()

    # ------------------------------------------------------------------ helpers
    def run_async(self, fn: Callable[[], Any], done: Callable[[Any], None],
                  failed: Callable[[str], None]) -> None:
        self._pool.start(_Job(fn, done, failed, self._dispatch))

    def _on_setting(self, key: str) -> None:
        if key == "language":
            self._load_language(self._raw.get("language"))
        if key in ("read_rate", "read_voice", "language", "natural_voice", "natural_voices"):
            self._configure_speech()
        if key in ("language", "natural_voices"):
            self.voiceOptionsChanged.emit()
        if key in ("exam_mode", "ai_mode", "device_tier"):
            self._apply_ai_policy()
        if key == "typing_mode":
            self._apply_typing_mode()
        if key == "app_language":
            self._apply_app_language()

    def _apply_app_language(self) -> None:
        i18n.apply(self._raw.get("app_language"))
        if self.engine is not None:
            self.engine.retranslate()  # every qsTr() in QML
        if self.tray is not None:
            _translate_tray(self.tray)
        self.appLanguageChanged.emit()
        self.languagesChanged.emit()  # their names
        self.voiceOptionsChanged.emit()  # their descriptions
        self.aiChanged.emit()  # aiBlockedReason

    def _chosen_voice(self) -> str:
        return self._raw.get("natural_voices").get(self._raw.get("language"), "")

    def _configure_speech(self) -> None:
        lang = self._raw.get("language")
        natural = voices.active(lang, self._chosen_voice(), self._raw.get("natural_voice"))
        model, speaker = natural if natural else (None, None)
        self.speech.configure(self._raw.get("read_rate"), self._raw.get("read_voice"), lang,
                              model, speaker)

    def finish_startup(self) -> None:
        self._apply_typing_mode()
        self._apply_ai_policy()
        self._update_timer.start(30_000)  # first daily update check, once the app has settled

    # ------------------------------------------------------------------ device
    @Property(str, constant=True)
    def recommendedTier(self) -> str:
        return self._device.recommended_tier

    @Property(str, notify=appLanguageChanged)
    def deviceSummary(self) -> str:
        return tr("{ram} GB memory, {cores} processor threads",
                  ram=f"{self._device.ram_gb:g}", cores=self._device.cores)

    @Property(str, constant=True)
    def version(self) -> str:
        return config.VERSION

    @Property(str, notify=appLanguageChanged)
    def aiWarning(self) -> str:
        return tr(AI_WARNING)

    @Property(str, constant=True)
    def systemAccent(self) -> str:
        return self._app.palette().color(QPalette.ColorRole.Accent).name()

    hasTrayChanged = Signal()

    @Property(bool, notify=hasTrayChanged)
    def hasTray(self) -> bool:
        return self.tray is not None

    @Property(bool, constant=True)
    def canPositionWindows(self) -> bool:
        """Wayland does not let apps place or read window positions."""
        return QGuiApplication.platformName() not in ("wayland", "wayland-egl")

    @Property(str, constant=True)
    def platformName(self) -> str:
        return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")

    # ------------------------------------------------------------------ languages
    def _load_language(self, lang: str, initial: bool = False) -> None:
        paths = langpacks.lexicon_paths(lang)
        if paths is None:
            if lang != "en":
                self._raw.set("language", "en")
                self._settings.insert("language", "en")
                self.toast.emit(tr("That language is not downloaded yet. Using English."))
            lang = "en"
            paths = langpacks.lexicon_paths("en")
        assert paths is not None
        user_path = config.data_dir() / "user" / f"{lang}.json"

        def load() -> Predictor:
            return Predictor(Lexicon.load(*paths), UserDictionary(user_path), lang)

        if initial:
            self._set_predictor(load())
            return
        self._lang_busy = True
        self._lang_message = tr("Loading words…")
        self.languageStateChanged.emit()

        def done(pred: Predictor) -> None:
            self._lang_busy = False
            self._lang_message = ""
            self._set_predictor(pred)
            self.languageStateChanged.emit()

        def failed(msg: str) -> None:
            self._lang_busy = False
            self._lang_message = tr("Could not load the language: {error}", error=msg)
            self.languageStateChanged.emit()

        self.run_async(load, done, failed)

    def _set_predictor(self, pred: Predictor) -> None:
        if self._predictor is not None:
            self._save_user()
        self._predictor = pred
        self._suggestions = []
        self.suggestionsChanged.emit()
        self.wordsChanged.emit()

    def _save_user(self) -> None:
        if self._predictor is not None:
            try:
                self._predictor.user.save()
            except OSError as exc:
                log.warning("could not save personal dictionary: %s", exc)

    @Property("QVariantList", notify=languagesChanged)
    def languages(self) -> list[dict]:
        return langpacks.available_languages()

    @Property(bool, notify=languageStateChanged)
    def languageBusy(self) -> bool:
        return self._lang_busy

    @Property(float, notify=languageStateChanged)
    def languageProgress(self) -> float:
        return self._lang_progress

    @Property(str, notify=languageStateChanged)
    def languageMessage(self) -> str:
        return self._lang_message

    @Property(str, notify=languageStateChanged)
    def languagePending(self) -> str:
        return self._lang_pending

    @Slot(str)
    def chooseLanguage(self, code: str) -> None:
        """Select a language, downloading its pack first when needed."""
        if langpacks.is_installed(code):
            self._settings.apply("language", code)
            return
        self._lang_busy = True
        self._lang_progress = 0.0
        self._lang_message = tr("Downloading…")
        self._lang_pending = code
        self.languageStateChanged.emit()

        def progress(frac: float) -> None:
            def upd() -> None:
                self._lang_progress = frac
                self.languageStateChanged.emit()
            self._dispatch.call.emit(upd)

        def done(_: Any) -> None:
            self._lang_busy = False
            self._lang_message = ""
            self._lang_pending = ""
            self.languagesChanged.emit()
            self.languageStateChanged.emit()
            self._settings.apply("language", code)

        def failed(msg: str) -> None:
            self._lang_busy = False
            self._lang_message = msg
            self._lang_pending = ""  # the previous language is shown as chosen again
            self.languageStateChanged.emit()

        self.run_async(lambda: langpacks.download(code, progress), done, failed)

    # ------------------------------------------------------------------ natural voices
    @Property(bool, notify=voiceOptionsChanged)  # fixed for a run, but tests can swap it
    def voiceSupported(self) -> bool:
        return voices.supported()

    @Property("QVariantList", notify=voiceOptionsChanged)
    def voiceOptions(self) -> list[dict]:
        return voices.listing(self._raw.get("language"), self._chosen_voice())

    @Property(bool, notify=voiceStateChanged)
    def voiceBusy(self) -> bool:
        return self._voice_busy

    @Property(float, notify=voiceStateChanged)
    def voiceProgress(self) -> float:
        return self._voice_progress

    @Property(str, notify=voiceStateChanged)
    def voiceMessage(self) -> str:
        return self._voice_message

    @Property(str, notify=voiceStateChanged)
    def voicePending(self) -> str:
        return self._voice_pending

    def _set_voice_choice(self, lang: str, voice_id: str) -> None:
        chosen = dict(self._raw.get("natural_voices"))
        chosen[lang] = voice_id
        self._settings.apply("natural_voices", chosen)

    @Slot(str)
    def chooseVoice(self, voice_id: str) -> None:
        """Use a natural voice, downloading it first when needed."""
        lang = self._raw.get("language")
        voice = voices.get(lang, voice_id)
        if voice is None or voice.id != voice_id or self._voice_busy:
            return
        if voices.is_installed(voice):
            self._set_voice_choice(lang, voice_id)
            return
        self._voice_busy = True
        self._voice_progress = 0.0
        self._voice_message = tr("Downloading {name}…", name=voice.name)
        self._voice_pending = voice_id
        self.voiceStateChanged.emit()

        def progress(frac: float) -> None:
            def upd() -> None:
                self._voice_progress = frac
                self.voiceStateChanged.emit()
            self._dispatch.call.emit(upd)

        def done(_: Any) -> None:
            self._voice_busy = False
            self._voice_message = ""
            self._voice_pending = ""
            self._set_voice_choice(lang, voice_id)
            self._configure_speech()  # the choice may not have changed
            self.voiceOptionsChanged.emit()
            self.voiceStateChanged.emit()

        def failed(msg: str) -> None:
            self._voice_busy = False
            self._voice_message = msg
            self._voice_pending = ""  # the voice in use is shown as chosen again
            self.voiceStateChanged.emit()

        self.run_async(lambda: voices.download(voice, progress), done, failed)

    @Slot(str)
    def removeVoice(self, voice_id: str) -> None:
        voice = voices.get(self._raw.get("language"), voice_id)
        if voice is None or voice.id != voice_id or self._voice_busy:
            return
        self.speech.stop()
        voices.remove(voice)
        self._configure_speech()
        self.voiceOptionsChanged.emit()

    @Slot(str)
    def removeLanguage(self, code: str) -> None:
        if code == self._raw.get("language"):
            self._settings.apply("language", "en")
        langpacks.remove(code)
        self.languagesChanged.emit()

    # ------------------------------------------------------------------ prediction
    @Property("QVariantList", notify=suggestionsChanged)
    def suggestions(self) -> list[dict]:
        return self._suggestions

    @Property(str, notify=suggestionsChanged)
    def fragment(self) -> str:
        return self._fragment

    @Property(bool, notify=suggestionsChanged)
    def similarMode(self) -> bool:
        return self._similar_mode

    def _publish(self, items, fragment: str, similar: bool) -> None:
        self._suggestions = [{"word": s.word, "kind": s.kind,
                              "favorite": fold(s.word) in self._predictor.user.favorites}
                             for s in items] if self._predictor else []
        self._fragment = fragment
        self._similar_mode = similar
        self.suggestionsChanged.emit()

    @Slot(str)
    def predict(self, text_before_cursor: str) -> None:
        if self._predictor is None:
            return
        pred = self._predictor.predict(text_before_cursor, self._raw.get("suggestion_count"))
        self._maybe_learn(pred.fragment, pred.previous)
        self._publish(pred.suggestions, pred.fragment, False)

    def _maybe_learn(self, fragment: str, previous: str | None) -> None:
        """When the user finishes typing a correctly spelled word, learn it."""
        if (self._raw.get("learn_words") and not fragment and previous
                and self._last_fragment and fold(self._last_fragment) == previous
                and self._predictor is not None and self._predictor.lexicon.lookup(previous)):
            self._predictor.accept(previous, self._last_previous)
        self._last_fragment, self._last_previous = fragment, previous

    @Slot(str)
    def showSimilar(self, word: str) -> None:
        if self._predictor is None:
            return
        word = word.strip()
        items = self._predictor.similar(word, self._raw.get("suggestion_count") + 2)
        self._publish(items, word, True)
        if self._raw.get("read_on_select") and word:
            self.speech.say(word)

    @Slot(str, str)
    def accepted(self, word: str, text_before: str) -> None:
        """A suggestion was chosen (``text_before`` = text left of the fragment)."""
        if self._predictor is None:
            return
        _, previous = split_context(text_before + " ", self._raw.get("language"))
        self._predictor.accept(word, previous, self._raw.get("learn_words"))
        self._last_fragment, self._last_previous = "", None

    # ------------------------------------------------------------------ personal words
    @Property("QStringList", notify=wordsChanged)
    def favorites(self) -> list[str]:
        return sorted(self._predictor.user.favorites) if self._predictor else []

    @Property("QStringList", notify=wordsChanged)
    def customWords(self) -> list[str]:
        return sorted(self._predictor.user.custom_words) if self._predictor else []

    @Property("QStringList", notify=wordsChanged)
    def blockedWords(self) -> list[str]:
        return sorted(self._predictor.user.blocked) if self._predictor else []

    @Slot(str, bool)
    def setFavorite(self, word: str, favorite: bool) -> None:
        if self._predictor:
            self._predictor.set_favorite(word, favorite)
            self._after_words_change()
            for s in self._suggestions:
                if fold(s["word"]) == fold(word):
                    s["favorite"] = favorite
            self.suggestionsChanged.emit()

    @Slot(str, result=bool)
    def addCustomWord(self, word: str) -> bool:
        ok = bool(self._predictor and self._predictor.add_custom_word(word))
        if ok:
            self._after_words_change()
        return ok

    @Slot(str)
    def removeCustomWord(self, word: str) -> None:
        if self._predictor:
            self._predictor.remove_custom_word(word)
            self._after_words_change()

    @Slot(str)
    def blockWord(self, word: str) -> None:
        if self._predictor:
            self._predictor.block_word(word)
            self._suggestions = [s for s in self._suggestions if fold(s["word"]) != fold(word)]
            self.suggestionsChanged.emit()
            self._after_words_change()

    @Slot(str)
    def unblockWord(self, word: str) -> None:
        if self._predictor:
            self._predictor.user.blocked.discard(word)
            self._after_words_change()

    @Slot()
    def clearLearning(self) -> None:
        if self._predictor:
            self._predictor.user.clear_learning()
            self._after_words_change()
            self.toast.emit(tr("Learned words were cleared."))

    def _after_words_change(self) -> None:
        self._save_user()
        self.wordsChanged.emit()

    # ------------------------------------------------------------------ speech / misc
    @Slot(str)
    def speak(self, text: str) -> None:
        self.speech.say(text)

    @Slot()
    def testVoice(self) -> None:
        """The "Test voice" button: a sentence in the language the voice reads (the writing language)."""
        self.speech.say(sample_sentence(self._raw.get("language")))

    @Slot(str)
    def copyText(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self.toast.emit(tr("Copied - paste it anywhere with Ctrl+V."))

    @Slot(str)
    def openUrl(self, url: str) -> None:
        if url.startswith("https://"):
            QDesktopServices.openUrl(QUrl(url))

    @Slot(str, str)
    def notify(self, title: str, message: str) -> None:
        if not self._notify(title, message):
            self.toast.emit(message)

    def _notify(self, title: str, message: str, url: str = "") -> bool:
        """System notification; clicking it opens *url* where the system allows."""
        self._notify_url = url
        return notify(self.tray, title, message)

    def _clickable_notifications(self) -> bool:
        return (self.tray is not None and self.tray.isVisible()
                and QSystemTrayIcon.supportsMessages())

    def notification_clicked(self) -> None:
        if self._notify_url:
            self.openUrl(self._notify_url)

    @Slot()
    def showBar(self) -> None:
        self.requestShow.emit()

    @Slot()
    def openSettings(self) -> None:
        self.requestSettings.emit()

    @Slot()
    def quit(self) -> None:
        self._app.quit()

    def shutdown(self) -> None:
        self._save_user()
        self._settings.save_now()
        self._ai_cancel.set()
        if self._sw is not None:
            self._sw.stop()
        if self._ai.owns_server:
            self._ai.stop_if_owned()

    # ------------------------------------------------------------------ system-wide typing
    @Property(bool, constant=True)
    def systemWideSupported(self) -> bool:
        return self._sw_supported

    @Property(str, notify=appLanguageChanged)
    def systemWideReason(self) -> str:
        return tr(self._sw_reason)

    @Property(bool, notify=systemWideChanged)
    def systemWideActive(self) -> bool:
        return self._sw is not None and self._sw.active

    def _apply_typing_mode(self) -> None:
        want = self._raw.get("typing_mode") == "system_wide" and self._sw_supported
        if want and self._sw is None:
            from simpledislexic.textinput.hooks import SystemWideTyper
            self._sw = SystemWideTyper(lambda kind, payload: self._sw_event.emit(kind, payload),
                                       self._inside_bar)
            try:
                self._sw.start()
            except Exception as exc:  # noqa: BLE001
                log.warning("system-wide typing failed: %s", exc)
                self._sw = None
                self.toast.emit(tr("System-wide typing could not start: {error}", error=exc))
        elif not want and self._sw is not None:
            self._sw.stop()
            self._sw = None
        self.systemWideChanged.emit()

    @Slot(float, float, float, float, float)
    def setBarGeometry(self, x: float, y: float, w: float, h: float, dpr: float) -> None:
        """Called by QML whenever the word bar moves or resizes."""
        self._bar_rect = (int(x * dpr), int(y * dpr), int(w * dpr), int(h * dpr))

    def _inside_bar(self, x: int, y: int) -> bool:
        # Runs on the hook thread: reads one immutable tuple, which is thread-safe.
        bx, by, bw, bh = self._bar_rect
        return bx <= x < bx + bw and by <= y < by + bh

    @Slot(str, str)
    def _on_sw_event(self, kind: str, payload: str) -> None:
        if self._sw is None:
            return
        t = self._sw.tracker
        if kind == "char":
            t.char(payload)
        elif kind == "backspace":
            t.backspace()
        else:
            t.reset()
        self.predict(t.text)

    @Slot(str)
    def insertSystemWide(self, word: str) -> None:
        if self._sw is None or self._predictor is None:
            return
        text = self._sw.tracker.text
        before = text[: len(text) - len(self._fragment)] if self._fragment else text
        self.accepted(word, before)
        self._sw.insert(self._fragment, word)
        self.predict(self._sw.tracker.text)

    # ------------------------------------------------------------------ AI
    def _policy(self):
        return effective_policy(self._raw.get("device_tier"), self._raw.get("ai_mode"),
                                self._raw.get("exam_mode"))

    def _model(self) -> str:
        return self._raw.get("ai_model") or config.DEFAULT_AI_MODEL

    def _apply_ai_policy(self) -> None:
        policy = self._policy()
        if policy.mode == "on" and OllamaClient.installed():
            self._warm_up()
        if not policy.enabled:
            self._ai_cancel.set()
            self._ai_idle.stop()
            if self._ai_open and self._raw.get("exam_mode"):
                self._ai_open = False
            model, client = self._model(), self._ai
            self.run_async(lambda: (client.running() and client.unload(model),
                                    client.stop_if_owned()), lambda _: None, lambda _: None)
        self.aiChanged.emit()

    @Property(str, notify=aiChanged)
    def aiMode(self) -> str:
        return self._policy().mode

    @Property(str, notify=aiChanged)
    def aiBlockedReason(self) -> str:
        return tr(self._policy().reason) if self._policy().reason else ""

    @Property(bool, notify=aiChanged)
    def aiPanelOpen(self) -> bool:
        return self._ai_open

    @Property(bool, notify=aiChanged)
    def aiBusy(self) -> bool:
        return self._ai_busy

    @Property(str, notify=aiChanged)
    def aiTitle(self) -> str:
        return self._ai_title

    @Property(str, notify=aiChanged)
    def aiText(self) -> str:
        return self._ai_text

    @Property(str, notify=aiChanged)
    def aiError(self) -> str:
        return self._ai_error

    @Property(bool, notify=aiChanged)
    def aiNeedsModel(self) -> bool:
        return self._ai_needs_model

    @Property(float, notify=aiChanged)
    def aiProgress(self) -> float:
        return self._ai_progress

    @Property(bool, constant=True)
    def aiInstalled(self) -> bool:
        return OllamaClient.installed()

    @Property(str, notify=aiChanged)
    def aiModelName(self) -> str:
        return self._model()

    @Slot()
    def closeAiPanel(self) -> None:
        self._ai_open = False
        self._ai_cancel.set()
        self.aiChanged.emit()

    @Slot(str, str, result=bool)
    def runAi(self, task: str, text: str) -> bool:
        """Start an AI task. Returns False (and explains why) when AI is not allowed."""
        policy = self._policy()
        if self._raw.get("exam_mode"):
            self.notify(config.APP_NAME, tr(EXAM_BLOCK_MESSAGE))
            return False
        if not policy.enabled:
            self.toast.emit(tr(policy.reason))
            return False
        text = text.strip()
        if not text:
            self.toast.emit(tr("Type or select some text first."))
            return False
        if task in ("define", "translate") and not ai_tasks.is_single_word(text):
            self.toast.emit(tr("Select a single word to define.") if task == "define" else
                            tr("Translation works one word at a time: select a single word."))
            return False
        target = ai_tasks.LANGUAGE_NAMES.get(self._raw.get("ai_translate_target"), "")
        titles = {"improve": tr("Improved sentence"), "define": tr("Meaning of “{word}”", word=text),
                  "translate": (tr("“{word}” in {language}", word=text, language=tr(target))
                                if target else tr("Translation"))}
        self._ai_title = titles.get(task, task)
        self._ai_open = True
        self._ai_busy = True
        self._ai_text = ""
        self._ai_error = ""
        self._ai_needs_model = False
        self._ai_progress = -1.0
        self._ai_cancel = threading.Event()
        self.aiChanged.emit()
        self._ai_idle.stop()

        model = self._model()
        system, prompt = ai_tasks.build(task, text, self._raw.get("language"),
                                        self._raw.get("ai_translate_target"))
        keep = policy.keep_alive(self._raw.get("ai_idle_minutes"))
        client, cancel = self._ai, self._ai_cancel

        def work() -> str:
            client.start()
            if cancel.is_set():
                raise AIError(tr("Cancelled."))
            if not client.has_model(model):
                raise _NeedsModel(model)
            return ai_tasks.clean(client.generate(model, prompt, system, keep_alive=keep))

        def done(result: str) -> None:
            if cancel.is_set():
                return
            self._ai_busy = False
            self._ai_text = result
            self.aiChanged.emit()
            self._after_ai_use()

        def failed(msg: str) -> None:
            self._ai_busy = False
            if msg.startswith(_NeedsModel.PREFIX):
                self._ai_needs_model = True
                self._ai_error = tr("The AI model “{model}” needs to be downloaded once "
                                    "(about 1 GB). After that it works offline.", model=model)
            elif not cancel.is_set():
                self._ai_error = msg
            self.aiChanged.emit()
            self._after_ai_use()

        self.run_async(work, done, failed)
        return True

    def _warm_up(self) -> None:
        """High-end / AI "On": load the model in the background so it is ready;
        it unloads itself after the idle time."""
        client, model = self._ai, self._model()
        keep = self._policy().keep_alive(self._raw.get("ai_idle_minutes"))

        def work() -> None:
            client.start()
            if client.has_model(model):
                client.preload(model, keep)

        self.run_async(work, lambda _: None, lambda _: None)
        self._ai_idle.start(self._raw.get("ai_idle_minutes") * 60_000)

    def _after_ai_use(self) -> None:
        policy = self._policy()
        if policy.mode == "partial":
            # mid-end: turn the AI off again right after use (model already unloaded
            # by keep_alive=0; stop the server too if we started it)
            client = self._ai
            self.run_async(client.stop_if_owned, lambda _: None, lambda _: None)
        elif policy.mode == "on":
            self._ai_idle.start(self._raw.get("ai_idle_minutes") * 60_000)

    def _ai_went_idle(self) -> None:
        client, model = self._ai, self._model()
        self.run_async(lambda: (client.unload(model), client.stop_if_owned()),
                       lambda _: None, lambda _: None)

    @Slot()
    def downloadAiModel(self) -> None:
        if self._raw.get("exam_mode") or not self._policy().enabled:
            self.notify(config.APP_NAME, tr(self._policy().reason or EXAM_BLOCK_MESSAGE))
            return
        model, client, cancel = self._model(), self._ai, self._ai_cancel
        self._ai_busy = True
        self._ai_needs_model = False
        self._ai_error = ""
        self._ai_progress = 0.0
        self.aiChanged.emit()

        def progress(frac: float, _status: str) -> None:
            def upd() -> None:
                self._ai_progress = frac
                self.aiChanged.emit()
            self._dispatch.call.emit(upd)

        def work() -> None:
            client.start()
            client.pull(model, progress, cancel.is_set)

        def done(_: Any) -> None:
            self._ai_busy = False
            self._ai_progress = -1.0
            self._ai_text = "The AI model is ready. Choose an AI action again."
            self.aiChanged.emit()
            self._after_ai_use()

        def failed(msg: str) -> None:
            self._ai_busy = False
            self._ai_progress = -1.0
            self._ai_error = msg
            self.aiChanged.emit()

        self.run_async(work, done, failed)

    # ------------------------------------------------------------------ exam mode
    @Property(bool, notify=examLockChanged)
    def examPasswordSet(self) -> bool:
        return self._exam_lock.is_set()

    @Slot(str, result=str)
    def enableExamMode(self, password: str) -> str:
        """Turn exam mode on, locked with *password*. Returns an error message, or ""."""
        try:
            self._exam_lock.set(password)
        except ValueError as exc:
            return str(exc)
        except OSError as exc:
            log.warning("Could not save the exam mode password: %s", exc)
            return tr("Could not save the password, so exam mode is still off.")
        self.examLockChanged.emit()
        self._settings.apply("exam_mode", True)
        return ""

    @Slot(str, result=str)
    def disableExamMode(self, password: str) -> str:
        """Turn exam mode off if *password* is right. Returns an error message, or ""."""
        if self._exam_lock.is_set():
            wait = self._exam_lock.wait_seconds()
            if wait:
                return tr("Too many wrong passwords. Try again in {seconds} seconds.", seconds=wait)
            if not self._exam_lock.verify(password):
                return tr("Wrong password.")
            try:
                self._exam_lock.clear()
            except OSError as exc:
                log.warning("Could not delete the exam mode password: %s", exc)
                return tr("Could not remove the password, so exam mode is still on.")
            self.examLockChanged.emit()
        self._settings.apply("exam_mode", False)
        return ""

    @Slot(str)
    def aiTryUse(self, _reason: str = "") -> None:
        """Called when a disabled AI control is touched (exam mode notification)."""
        if self._raw.get("exam_mode"):
            self.notify(config.APP_NAME, tr(EXAM_BLOCK_MESSAGE))
        else:
            self.toast.emit(tr(self._policy().reason))

    # ------------------------------------------------------------------ updates
    @Property(str, notify=updateStateChanged)
    def updateState(self) -> str:
        return self._update_state

    @Property(str, notify=updateStateChanged)
    def updateMessage(self) -> str:
        return self._update_message

    @Property(str, notify=updateStateChanged)
    def updateVersion(self) -> str:
        return self._update_info.latest if self._update_info else ""

    @Slot()
    def checkForUpdates(self) -> None:
        """The "Check for updates" button: the result is a system notification.
        When a new version is out, the "Download update" dialog opens too; when
        no notification can be shown, the result is shown in a dialog instead."""
        if self._update_state == "checking":
            return
        self._update_state = "checking"
        self._update_message = tr("Checking for updates…")
        self.updateStateChanged.emit()

        def finish(state: str, title: str, message: str, url: str = "") -> None:
            shown = self._notify(title, message, url)
            self._update_message = message
            self._update_state = state if state == "available" or not shown else "idle"
            self.updateStateChanged.emit()

        def done(info: updates.UpdateInfo) -> None:
            self._update_info = info
            self._settings.apply("update_last_check", int(time.time()))
            if info.available:
                self._settings.apply("update_announced", info.latest)  # no daily reminder too
                finish("available", tr("Update available"),
                       tr("Version {version} is available.", version=info.latest), info.url)
            else:
                finish("current", tr("No updates"),
                       tr("You have the latest version ({version}).", version=config.VERSION))

        def failed(msg: str) -> None:
            finish("error", tr("Update check failed"), msg)

        self.run_async(updates.check, done, failed)

    def auto_check_updates(self) -> None:
        """The daily check behind "Tell me when an update is available".

        Runs 30 s after start-up and then every hour, but only asks GitHub once
        a day. A new version is announced once, with a system notification;
        nothing is shown when there is no update or the check fails.
        """
        self._update_timer.start(3_600_000)
        if (not self._raw.get("update_notify") or self._auto_checking
                or self._update_state == "checking"
                or time.time() - self._raw.get("update_last_check") < 86_400):
            return
        self._auto_checking = True

        def done(info: updates.UpdateInfo) -> None:
            self._auto_checking = False
            self._settings.apply("update_last_check", int(time.time()))
            if not info.available or info.latest == self._raw.get("update_announced"):
                return
            self._settings.apply("update_announced", info.latest)
            self._update_info = info
            how = (tr("Click here to download it.") if self._clickable_notifications()
                   else tr("Choose “Check for updates” in the ⋮ menu to download it."))
            self._notify(tr("Update available"),
                         tr("{app} {version} is available.", app=config.APP_NAME, version=info.latest)
                         + " " + how, info.url)

        def failed(_msg: str) -> None:
            self._auto_checking = False  # stay quiet; the hourly tick tries again

        self.run_async(updates.check, done, failed)

    @Slot()
    def downloadUpdate(self) -> None:
        if self._update_info and self._update_info.url:
            self.openUrl(self._update_info.url)
        self.dismissUpdate()

    @Slot()
    def dismissUpdate(self) -> None:
        self._update_state = "idle"
        self.updateStateChanged.emit()


class _NeedsModel(AIError):
    PREFIX = "needs-model:"

    def __init__(self, model: str):
        super().__init__(f"{self.PREFIX}{model}")


# --------------------------------------------------------------------------- startup
def _setup_tray(app: QApplication, backend: Backend, icon: QIcon) -> QSystemTrayIcon | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip(config.APP_NAME)
    menu = QMenu()
    show = QAction(menu)
    show.triggered.connect(backend.requestShow.emit)
    settings = QAction(menu)
    settings.triggered.connect(backend.requestSettings.emit)
    quit_ = QAction(menu)
    quit_.triggered.connect(app.quit)
    menu.addActions([show, settings])
    menu.addSeparator()
    menu.addAction(quit_)
    tray.setContextMenu(menu)
    tray._actions = (show, settings, quit_)
    _translate_tray(tray)
    tray.activated.connect(lambda reason: backend.requestShow.emit()
                           if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
    tray.messageClicked.connect(backend.notification_clicked)
    tray._menu = menu  # keep a reference
    tray.show()
    return tray


def _translate_tray(tray: QSystemTrayIcon) -> None:
    show, settings, quit_ = tray._actions
    show.setText(tr("Show word bar"))
    settings.setText(tr("Settings"))
    quit_.setText(tr("Quit"))


class AppContext:
    """Everything that must stay alive while the app runs."""

    def __init__(self, app, engine, backend, settings):
        self.app, self.engine, self.backend, self.settings = app, engine, backend, settings


def create_app(argv: list[str] | None = None) -> AppContext:
    logging.basicConfig(level=os.environ.get("SIMPLEDISLEXIC_LOG", "WARNING"),
                        format="%(levelname)s %(name)s: %(message)s")
    QQuickStyle.setStyle("Fusion")
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setOrganizationName(config.ORG_NAME)
    app.setApplicationVersion(config.VERSION)
    app.setDesktopFileName("simpledislexic")
    app.setQuitOnLastWindowClosed(False)
    icon = app_icon()
    app.setWindowIcon(icon)

    raw = Settings(config.config_dir() / "settings.json")
    i18n.apply(raw.get("app_language"))
    if not raw.get("first_run_done"):
        raw.set("device_tier", device.detect().recommended_tier)
    exam_lock = ExamLock(config.config_dir() / "exam_lock.json")
    enforce_exam_lock(raw, exam_lock)  # the password file wins over settings.json
    settings = SettingsMap(raw, exam_lock)
    backend = Backend(settings, raw, app, exam_lock)
    backend.tray = _setup_tray(app, backend, icon)
    backend.hasTrayChanged.emit()

    qmlRegisterSingletonInstance(SettingsMap, "SimpleDislexic", 1, 0, "Settings", settings)
    qmlRegisterSingletonInstance(Backend, "SimpleDislexic", 1, 0, "Backend", backend)
    qmlRegisterSingletonInstance(Speech, "SimpleDislexic", 1, 0, "Speech", backend.speech)

    engine = QQmlApplicationEngine()
    backend.engine = engine
    engine.addImageProvider("icons", IconProvider())
    engine.addImportPath(str(config.QML_DIR))
    engine.load(QUrl.fromLocalFile(str(config.QML_DIR / "Main.qml")))
    if engine.rootObjects():
        backend.finish_startup()
        app.aboutToQuit.connect(backend.shutdown)
    return AppContext(app, engine, backend, settings)


def main(argv: list[str] | None = None) -> int:
    ctx = create_app(argv)
    if not ctx.engine.rootObjects():
        log.error("Failed to load the user interface.")
        return 1
    # Quit cleanly (saving settings and words) on Ctrl+C / SIGTERM. The timer
    # lets the Python interpreter run its signal handlers during the Qt loop.
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: ctx.app.quit())
    ticker = QTimer()
    ticker.start(500)
    ticker.timeout.connect(lambda: None)
    return ctx.app.exec()
