"""Loads the real QML UI offscreen and drives it like a user would."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402


def pump(ms=250):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


@pytest.fixture(scope="module")
def ui(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    os.environ["SIMPLEDISLEXIC_HOME"] = str(home)
    os.environ["LANGUAGE"] = os.environ["LC_ALL"] = "C"  # "System" app language = English
    import simpledislexic.app as appmod
    from simpledislexic import updates
    notes = []
    appmod.notify = lambda tray, title, msg: notes.append(msg) or True
    real_check = updates.check

    def offline_check(*_a, **_k):  # never reach GitHub from the tests
        raise updates.UpdateError("offline (tests)")

    updates.check = offline_check
    messages = []
    qInstallMessageHandler(lambda mode, ctx, msg: messages.append(msg))
    ctx = appmod.create_app(["test"])
    ctx.backend._update_timer.stop()  # the tests start the daily update check themselves
    pump(500)
    yield ctx, messages, notes
    ctx.backend.shutdown()
    qInstallMessageHandler(None)
    updates.check = real_check


def qml_errors(messages):
    return [m for m in messages if ("qml" in m.lower() or "Error" in m) and "raise()" not in m]


def windows():
    return {w.title(): w for w in QGuiApplication.topLevelWindows()
            if isinstance(w, QQuickWindow) and w.isVisible()}


def test_first_run_wizard_shows(ui):
    ctx, messages, _ = ui
    assert any(t.startswith("Welcome") for t in windows())
    assert not ctx.engine.rootObjects()[0].isVisible()  # bar waits for setup
    assert qml_errors(messages) == []


def test_wizard_finish_shows_bar(ui):
    ctx, messages, _ = ui
    wiz = next(w for t, w in windows().items() if t.startswith("Welcome"))
    wiz.setProperty("step", 4)
    from PySide6.QtCore import QMetaObject
    QMetaObject.invokeMethod(wiz, "finish")
    pump()
    assert ctx.settings.value("first_run_done") is True
    assert ctx.engine.rootObjects()[0].isVisible()
    assert qml_errors(messages) == []


def test_typing_and_choosing(ui):
    ctx, messages, _ = ui
    bar = ctx.engine.rootObjects()[0]
    editor = bar.findChild(object, "editor")
    editor.setProperty("text", "my freind")
    editor.setProperty("cursorPosition", 9)
    pump()
    words = [s["word"] for s in ctx.backend.suggestions]
    assert words[0] == "friend"
    from PySide6.QtCore import QMetaObject, Q_ARG
    QMetaObject.invokeMethod(bar, "choose", Q_ARG("QVariant", "friend"))
    pump()
    assert editor.property("text") == "my friend "
    assert qml_errors(messages) == []


def test_settings_window_and_qml_writes(ui):
    ctx, messages, _ = ui
    ctx.backend.openSettings()
    pump()
    sw = next(w for t, w in windows().items() if "Settings" in t)
    for page in range(7):
        sw.setProperty("page", page)
        pump(80)
    # write a setting from QML, like a control would
    from PySide6.QtQml import QQmlExpression
    from PySide6.QtQml import QQmlEngine
    expr = QQmlExpression(QQmlEngine.contextForObject(sw), sw, "Settings.font_size = 20")
    expr.evaluate()
    pump(600)
    assert ctx.settings.value("font_size") == 20
    assert qml_errors(messages) == []


def test_exam_mode_blocks_ai(ui):
    ctx, _, notes = ui
    ctx.settings.apply("device_tier", "mid")
    ctx.settings.apply("ai_mode", "partial")
    ctx.settings.apply("exam_mode", True)
    assert ctx.backend.runAi("improve", "some text") is False
    assert notes[-1] == "Exam mode is turned on. AI features are disabled."
    assert ctx.backend.aiMode == "off"
    ctx.settings.apply("exam_mode", False)
    assert ctx.backend.aiMode == "partial"


def _items(item):
    """Every item under *item*: Repeater rows are only in the visual tree."""
    for child in item.childItems():
        yield child
        yield from _items(child)


def _ticked(sw, prefix):
    return sorted(i.objectName()[len(prefix):] for i in _items(sw.contentItem())
                  if i.objectName().startswith(prefix) and i.property("checked"))


def _click(sw, name):
    from PySide6.QtCore import QMetaObject
    item = next(i for i in _items(sw.contentItem()) if i.objectName() == name)
    QMetaObject.invokeMethod(item, "click")


def _settings_window(ctx):
    ctx.backend.openSettings()
    pump()
    sw = next(w for t, w in windows().items() if "Settings" in t)
    sw.setProperty("page", 5)  # Exam mode
    pump(80)
    return sw


def _lock_file():
    from simpledislexic import config
    return config.config_dir() / "exam_lock.json"


def _reset_exam_mode(ctx):
    _lock_file().unlink(missing_ok=True)
    ctx.backend.examLockChanged.emit()
    ctx.settings.apply("exam_mode", False)


def test_exam_password_lock(ui):
    ctx, messages, _ = ui
    backend, settings = ctx.backend, ctx.settings
    lock_file = _lock_file()
    sw = _settings_window(ctx)
    try:
        assert backend.enableExamMode("ab") == "Use at least 4 characters."
        assert settings.value("exam_mode") is False and not lock_file.exists()

        assert backend.enableExamMode("secret1") == ""
        assert settings.value("exam_mode") is True
        assert backend.examPasswordSet is True and lock_file.exists()
        assert "secret1" not in lock_file.read_text(encoding="utf-8")
        assert backend.aiMode == "off"

        # a QML control writing the setting directly cannot turn exam mode off
        from PySide6.QtQml import QQmlEngine, QQmlExpression
        QQmlExpression(QQmlEngine.contextForObject(sw), sw, "Settings.exam_mode = false").evaluate()
        pump()
        assert settings.value("exam_mode") is True
        assert backend.aiMode == "off"

        assert backend.disableExamMode("nope") == "Wrong password."
        assert settings.value("exam_mode") is True and lock_file.exists()

        assert backend.disableExamMode("secret1") == ""
        assert settings.value("exam_mode") is False
        assert backend.examPasswordSet is False and not lock_file.exists()
    finally:
        _reset_exam_mode(ctx)
    assert qml_errors(messages) == []


def test_exam_mode_without_password_turns_off(ui):
    # exam mode turned on before passwords existed (no lock file)
    ctx, _, _ = ui
    try:
        ctx.settings.apply("exam_mode", True)
        assert ctx.backend.examPasswordSet is False
        assert ctx.backend.disableExamMode("") == ""
        assert ctx.settings.value("exam_mode") is False
    finally:
        _reset_exam_mode(ctx)


def test_exam_password_dialogs(ui):
    ctx, messages, _ = ui
    from PySide6.QtCore import QMetaObject, QObject
    sw = _settings_window(ctx)
    on = sw.findChild(QObject, "examOnDialog")
    off = sw.findChild(QObject, "examOffDialog")
    try:
        QMetaObject.invokeMethod(on, "open")
        pump()
        note = on.findChild(QObject, "examSaveNote")
        assert note is not None and note.property("visible") is True
        assert "Save the password" in note.property("text")
        new, repeat = on.findChild(QObject, "examNewPassword"), on.findChild(QObject, "examRepeatPassword")
        new.setProperty("text", "secret1")
        repeat.setProperty("text", "secret2")
        QMetaObject.invokeMethod(on, "confirmed")
        pump()
        assert ctx.settings.value("exam_mode") is False  # passwords differ
        assert on.property("opened") is True
        assert on.findChild(QObject, "examOnError").property("text") == "The passwords do not match."

        repeat.setProperty("text", "secret1")
        QMetaObject.invokeMethod(on, "confirmed")
        pump()
        assert ctx.settings.value("exam_mode") is True
        assert on.property("opened") is False

        QMetaObject.invokeMethod(off, "open")
        pump()
        field = off.findChild(QObject, "examPassword")
        assert field.property("visible") is True
        field.setProperty("text", "nope")
        QMetaObject.invokeMethod(off, "confirmed")
        pump()
        assert ctx.settings.value("exam_mode") is True
        assert off.property("opened") is True
        assert off.findChild(QObject, "examOffError").property("text") == "Wrong password."

        field.setProperty("text", "secret1")
        QMetaObject.invokeMethod(off, "confirmed")
        pump()
        assert ctx.settings.value("exam_mode") is False
        assert off.property("opened") is False
        assert not _lock_file().exists()
    finally:
        _reset_exam_mode(ctx)
    assert qml_errors(messages) == []


def test_choose_and_remove_natural_voice(ui, monkeypatch):
    ctx, messages, _ = ui
    from simpledislexic import voices
    backend, settings = ctx.backend, ctx.settings
    monkeypatch.setattr(voices, "supported", lambda: True)

    def fake_download(voice, progress=None, session=None, cancelled=lambda: False):
        for f in voice.files:  # sparse files of the right size: instant
            with open(voices.install_dir() / f.name, "wb") as fh:
                fh.truncate(f.size)
        if progress:
            progress(1.0)

    monkeypatch.setattr(voices, "download", fake_download)
    cori = "en_GB-cori-medium"
    try:
        options = {o["id"]: o for o in backend.voiceOptions}
        assert not any(o["current"] for o in options.values())  # none downloaded yet
        assert options[cori]["installed"] is False
        assert backend.speech.naturalActive is False

        backend.chooseVoice(cori)
        for _ in range(40):
            pump(50)
            if not backend.voiceBusy:
                break
        assert backend.voiceBusy is False and backend.voiceMessage == ""
        assert settings.value("natural_voices")["en"] == cori
        options = {o["id"]: o for o in backend.voiceOptions}
        assert options[cori]["installed"] and options[cori]["current"]
        assert backend.speech.naturalActive is True

        settings.apply("natural_voice", False)  # "Use the natural voice" off
        assert backend.speech.naturalActive is False
        settings.apply("natural_voice", True)
        assert backend.speech.naturalActive is True

        backend.removeVoice(cori)
        assert not {o["id"]: o for o in backend.voiceOptions}[cori]["installed"]
        assert backend.speech.naturalActive is False
    finally:
        for f in voices.get("en", cori).files:
            (voices.install_dir() / f.name).unlink(missing_ok=True)
        settings.apply("natural_voices", {"en": "", "es": "", "fr": ""})
        backend._configure_speech()
    assert qml_errors(messages) == []


def test_voice_radios_follow_the_voice_in_use(ui, monkeypatch):
    ctx, messages, _ = ui
    import threading
    from simpledislexic import langpacks, voices
    monkeypatch.setattr(voices, "supported", lambda: True)
    gate = threading.Event()

    def failing_download(voice, progress=None, session=None, cancelled=lambda: False):
        gate.wait(3)
        raise langpacks.LangPackError("Network error: offline")

    monkeypatch.setattr(voices, "download", failing_download)
    joe, cori, norman = "en_US-joe-medium", "en_GB-cori-medium", "en_US-norman-medium"
    for vid in (joe, cori):
        for f in voices.get("en", vid).files:
            with open(voices.install_dir() / f.name, "wb") as fh:
                fh.truncate(f.size)
    ctx.backend.voiceOptionsChanged.emit()
    sw = _settings_window(ctx)
    sw.setProperty("page", 3)  # Read aloud
    pump(200)
    try:
        assert _ticked(sw, "voice-") == [joe]
        _click(sw, f"voice-{cori}")
        pump(200)
        assert ctx.settings.value("natural_voices")["en"] == cori
        assert _ticked(sw, "voice-") == [cori]
        _click(sw, f"voice-{norman}")  # starts a download...
        pump(100)
        assert _ticked(sw, "voice-") == [norman]  # ...shown as the choice meanwhile
        gate.set()  # ...which fails
        for _ in range(40):
            pump(50)
            if not ctx.backend.voiceBusy:
                break
        assert "offline" in ctx.backend.voiceMessage
        assert _ticked(sw, "voice-") == [cori]  # back to the voice in use
    finally:
        gate.set()
        for vid in (joe, cori):
            for f in voices.get("en", vid).files:
                (voices.install_dir() / f.name).unlink(missing_ok=True)
        ctx.settings.apply("natural_voices", {"en": "", "es": "", "fr": ""})
        ctx.backend._voice_message = ""
        ctx.backend.voiceOptionsChanged.emit()
        ctx.backend._configure_speech()
    assert qml_errors(messages) == []


def test_language_radios_follow_the_language_in_use(ui, monkeypatch):
    ctx, messages, _ = ui
    import shutil
    import threading
    from simpledislexic import config, langpacks
    packs = config.PACKAGE_DIR.parent / "dist" / "lang"
    gate = threading.Event()

    def fake_download(code, progress=None, session=None, cancelled=lambda: False):
        if code == "es":
            gate.wait(3)
            raise langpacks.LangPackError("Network error: offline")
        for name in (f"{code}.tsv.gz", f"{code}.fixes.tsv.gz"):
            shutil.copy(packs / name, langpacks.install_dir() / name)

    monkeypatch.setattr(langpacks, "download", fake_download)
    sw = _settings_window(ctx)
    sw.setProperty("page", 1)  # Typing & language
    pump(200)

    def settle():
        for _ in range(60):
            pump(50)
            if not ctx.backend.languageBusy:
                return

    try:
        assert _ticked(sw, "language-") == ["en"]
        _click(sw, "language-fr")  # downloads, then switches
        settle()
        assert ctx.settings.value("language") == "fr"
        assert _ticked(sw, "language-") == ["fr"]
        _click(sw, "language-en")  # already installed
        settle()
        assert ctx.settings.value("language") == "en"
        assert _ticked(sw, "language-") == ["en"]  # French must not stay ticked
        _click(sw, "language-fr")  # installed now: no download, no list rebuild
        settle()
        assert _ticked(sw, "language-") == ["fr"]  # English must not stay ticked
        _click(sw, "language-en")
        settle()
        assert _ticked(sw, "language-") == ["en"]
        _click(sw, "language-es")  # starts a download...
        pump(100)
        assert _ticked(sw, "language-") == ["es"]  # ...shown as the choice meanwhile
        gate.set()  # ...which fails
        settle()
        assert "offline" in ctx.backend.languageMessage
        assert ctx.settings.value("language") == "en"
        assert _ticked(sw, "language-") == ["en"]  # the previous language again
    finally:
        gate.set()
        ctx.settings.apply("language", "en")
        settle()
        langpacks.remove("fr")
        ctx.backend._lang_message = ""
        ctx.backend.languagesChanged.emit()
        ctx.backend.languageStateChanged.emit()
    assert qml_errors(messages) == []


def test_translate_is_one_word_at_a_time(ui):
    ctx, _, _ = ui
    ctx.settings.apply("device_tier", "mid")
    ctx.settings.apply("ai_mode", "partial")
    toasts = []
    ctx.backend.toast.connect(toasts.append)
    try:
        assert ctx.backend.runAi("translate", "the big dog") is False
        assert "one word at a time" in toasts[-1]
        assert ctx.backend.aiPanelOpen is False
    finally:
        ctx.backend.toast.disconnect(toasts.append)


def test_translate_picks_one_word_from_the_writing_box(ui):
    from PySide6.QtCore import QMetaObject, Q_ARG, Q_RETURN_ARG
    ctx, messages, _ = ui
    bar = ctx.engine.rootObjects()[0]
    editor = bar.findChild(object, "editor")

    def word_range():
        r = QMetaObject.invokeMethod(bar, "currentWordRange", Q_RETURN_ARG("QVariant"))
        r = r.toVariant() if hasattr(r, "toVariant") else r
        return r["text"], int(r["start"]), int(r["end"])

    editor.setProperty("text", "I like dogs. ")
    editor.setProperty("cursorPosition", 13)
    assert word_range() == ("dogs", 7, 11)
    QMetaObject.invokeMethod(editor, "select", Q_ARG("int", 2), Q_ARG("int", 6))   # "like"
    assert word_range() == ("like", 2, 6)
    QMetaObject.invokeMethod(editor, "select", Q_ARG("int", 1), Q_ARG("int", 7))   # " like " -> trimmed
    assert word_range() == ("like", 2, 6)
    editor.setProperty("text", "")
    assert qml_errors(messages) == []


def test_setting_changes_reach_backend(ui, tmp_path):
    """Regression: setting changes must reach Python (language reload etc.)."""
    ctx, messages, _ = ui
    seen = []
    ctx.settings.listeners.append(seen.append)
    ctx.settings.apply("read_rate", 0.5)
    assert seen == ["read_rate"]
    # switching to an installed language reloads the predictor
    import shutil
    from simpledislexic import langpacks
    src = langpacks.lexicon_paths("en")[0]
    shutil.copy(src, langpacks.install_dir() / "xx.tsv.gz")  # fake pack
    ctx.settings.apply("language", "xx")
    for _ in range(20):
        pump(100)
        if ctx.backend._predictor.language == "xx":
            break
    assert ctx.backend._predictor.language == "xx"
    ctx.settings.apply("language", "en")
    for _ in range(20):
        pump(100)
        if ctx.backend._predictor.language == "en":
            break
    assert ctx.backend._predictor.language == "en"
    (langpacks.install_dir() / "xx.tsv.gz").unlink()


# --------------------------------------------------------------------------- updates
def _fake_check(info=None, error=None, calls=None):
    from simpledislexic import updates

    def check(*_a, **_k):
        if calls is not None:
            calls.append(1)
        if error:
            raise updates.UpdateError(error)
        return info
    return check


def _info(available, latest="9.9.9"):
    from simpledislexic import updates
    return updates.UpdateInfo(available, latest, "https://github.com/x/y/releases/tag/v" + latest, "")


def _settle_updates(backend):
    for _ in range(40):
        pump(50)
        if backend.updateState != "checking" and not backend._auto_checking:
            return


def test_manual_update_check_notifies_when_up_to_date(ui, monkeypatch):
    ctx, messages, notes = ui
    from simpledislexic import config, updates
    monkeypatch.setattr(updates, "check", _fake_check(_info(False, config.VERSION)))
    ctx.backend.checkForUpdates()
    _settle_updates(ctx.backend)
    assert notes[-1] == f"You have the latest version ({config.VERSION})."
    assert ctx.backend.updateState == "idle"  # no in-app dialog as well
    assert qml_errors(messages) == []


def test_manual_update_check_notifies_and_offers_download(ui, monkeypatch):
    ctx, messages, notes = ui
    from simpledislexic import updates
    monkeypatch.setattr(updates, "check", _fake_check(_info(True)))
    try:
        ctx.backend.checkForUpdates()
        _settle_updates(ctx.backend)
        assert notes[-1] == "Version 9.9.9 is available."
        assert ctx.backend.updateState == "available"  # the "Download update" dialog
    finally:
        ctx.backend.dismissUpdate()
    assert qml_errors(messages) == []


def test_manual_update_check_failure_notifies(ui, monkeypatch):
    ctx, _, notes = ui
    from simpledislexic import updates
    monkeypatch.setattr(updates, "check", _fake_check(error="No internet"))
    ctx.backend.checkForUpdates()
    _settle_updates(ctx.backend)
    assert notes[-1] == "No internet"
    assert ctx.backend.updateState == "idle"


def test_manual_update_check_uses_a_dialog_without_notifications(ui, monkeypatch):
    ctx, _, _ = ui
    import simpledislexic.app as appmod
    from simpledislexic import config, updates
    monkeypatch.setattr(updates, "check", _fake_check(_info(False, config.VERSION)))
    monkeypatch.setattr(appmod, "notify", lambda *_a: False)
    from PySide6.QtCore import QMetaObject, QObject
    bar = ctx.engine.rootObjects()[0]
    dialog = bar.findChild(QObject, "infoDialog")
    try:
        ctx.backend.checkForUpdates()
        _settle_updates(ctx.backend)
        pump(400)  # the dialog's opening animation
        assert dialog.property("visible") is True
        assert dialog.property("title") == "No updates"
        assert dialog.property("message") == "You have the latest version (%s)." % config.VERSION
    finally:
        QMetaObject.invokeMethod(dialog, "close")


def _auto_check(ctx, monkeypatch, info, **settings):
    from simpledislexic import updates
    calls = []
    monkeypatch.setattr(updates, "check", _fake_check(info, calls=calls))
    for key, value in {"update_notify": True, "update_last_check": 0,
                       "update_announced": "", **settings}.items():
        ctx.settings.apply(key, value)
    ctx.backend.auto_check_updates()
    _settle_updates(ctx.backend)
    return calls


def test_auto_update_check_announces_a_new_version_once(ui, monkeypatch):
    ctx, _, notes = ui
    before = len(notes)
    assert _auto_check(ctx, monkeypatch, _info(True)) == [1]
    assert len(notes) == before + 1 and notes[-1].startswith("SimpleDislexic 9.9.9 is available.")
    assert ctx.settings.value("update_announced") == "9.9.9"
    assert ctx.settings.value("update_last_check") > 0
    assert ctx.backend.updateState == "idle"  # no dialog: just the notification
    # a day later the same version is not announced again
    assert _auto_check(ctx, monkeypatch, _info(True), update_announced="9.9.9") == [1]
    assert len(notes) == before + 1


def test_auto_update_check_is_quiet_when_up_to_date(ui, monkeypatch):
    ctx, _, notes = ui
    before = len(notes)
    assert _auto_check(ctx, monkeypatch, _info(False, "0.0.1")) == [1]
    assert len(notes) == before


def test_auto_update_check_can_be_turned_off(ui, monkeypatch):
    ctx, _, notes = ui
    before = len(notes)
    try:
        assert _auto_check(ctx, monkeypatch, _info(True), update_notify=False) == []
    finally:
        ctx.settings.apply("update_notify", True)
    assert len(notes) == before


def test_auto_update_check_runs_at_most_once_a_day(ui, monkeypatch):
    import time
    ctx, _, _ = ui
    recent = int(time.time()) - 3600
    assert _auto_check(ctx, monkeypatch, _info(True), update_last_check=recent) == []


# --------------------------------------------------------------------------- sliders
def _find(sw, name):
    return next(i for i in _items(sw.contentItem()) if i.objectName() == name)


def test_sliders_show_their_value(ui):
    ctx, messages, _ = ui
    sw = _settings_window(ctx)
    sw.setProperty("page", 0)  # Appearance
    ctx.settings.apply("font_size", 18)
    ctx.settings.apply("ui_scale", 1.25)
    ctx.settings.apply("animation_speed", 0.5)  # animations take half as long: twice as fast
    pump(100)
    assert _find(sw, "sliderValue-font_size").property("text") == "18 px"
    assert _find(sw, "sliderValue-ui_scale").property("text") == "125%"
    assert _find(sw, "sliderValue-animation_speed").property("text") == "200%"
    sw.setProperty("page", 3)  # Read aloud
    ctx.settings.apply("read_rate", -1.0)  # half speed
    pump(100)
    assert _find(sw, "sliderValue-read_rate").property("text") == "50%"
    for key, value in (("font_size", 15), ("ui_scale", 1.0), ("animation_speed", 1.0),
                       ("read_rate", 0.0)):
        ctx.settings.apply(key, value)
    assert qml_errors(messages) == []


def test_slider_padlock_freezes_the_slider(ui):
    ctx, messages, _ = ui
    sw = _settings_window(ctx)
    sw.setProperty("page", 0)  # Appearance
    pump(100)
    slider = _find(sw, "slider-font_size")
    try:
        assert slider.property("enabled") is True
        _click(sw, "sliderLock-font_size")
        pump(100)
        assert ctx.settings.value("slider_locks") == ["font_size"]
        assert slider.property("enabled") is False
        _click(sw, "sliderLock-font_size")
        pump(100)
        assert ctx.settings.value("slider_locks") == []
        assert slider.property("enabled") is True
    finally:
        ctx.settings.apply("slider_locks", [])
    assert qml_errors(messages) == []


# --------------------------------------------------------------------------- settings search
def _search(sw, text):
    _find(sw, "settingsSearch").setProperty("text", text)
    pump(100)
    r = sw.property("searchResults")
    r = r.toVariant() if hasattr(r, "toVariant") else r
    return [(x["title"], int(x["page"])) for x in r]


def test_settings_search_finds_settings_on_every_page(ui):
    ctx, messages, _ = ui
    sw = _settings_window(ctx)
    try:
        assert ("Reading speed", 3) in _search(sw, "reading speed")
        assert ("Tell me when an update is available", 6) in _search(sw, "update")
        assert ("Favourite words", 2) in _search(sw, "favourite")
        assert _search(sw, "speed") == [("Animation speed", 0), ("Reading speed", 3)]
        assert _search(sw, "zzqx") == []
        assert _find(sw, "settingsSearchEmpty").property("visible") is True
    finally:
        _search(sw, "")
    assert qml_errors(messages) == []


def test_settings_search_forgives_spelling_mistakes(ui):
    ctx, _, _ = ui
    sw = _settings_window(ctx)
    try:
        assert ("Reading speed", 3) in _search(sw, "raeding sped")
        assert ("Theme", 0) in _search(sw, "THEME")
    finally:
        _search(sw, "")


def test_settings_search_result_opens_its_page(ui):
    from PySide6.QtCore import QMetaObject, Q_ARG
    ctx, messages, _ = ui
    sw = _settings_window(ctx)
    sw.setProperty("page", 0)
    try:
        results = _search(sw, "read a word when I select it")
        assert results == [("Read a word when I select it", 3)]
        QMetaObject.invokeMethod(sw, "openSearchResult", Q_ARG("QVariant", 0))
        pump(300)
        assert sw.property("page") == 3
        assert _find(sw, "searchFlash-3").property("opacity") > 0  # the setting lights up
        assert _find(sw, "navList").property("visible") is False  # results stay listed
    finally:
        _search(sw, "")
    assert _find(sw, "navList").property("visible") is True
    assert qml_errors(messages) == []


# --------------------------------------------------------------------------- app language
def test_app_language_changes_the_whole_app_at_once(ui):
    ctx, messages, _ = ui
    sw = _settings_window(ctx)
    sw.setProperty("page", 0)
    pump(100)

    def page_title():
        return [i.property("text") for i in _items(sw.contentItem())
                if i.objectName() == "pageTitle" and i.property("visible")][0]

    try:
        assert page_title() == "Appearance"
        ctx.settings.apply("app_language", "fr")
        pump(200)
        assert page_title() == "Apparence"
        assert ctx.backend.aiWarning.startswith("Le mode IA")
        assert ("Thème", 0) in _search(sw, "theme")
        ctx.settings.apply("app_language", "es")
        pump(200)
        assert page_title() == "Apariencia"
    finally:
        ctx.settings.apply("app_language", "system")  # English in the tests
        _search(sw, "")
        pump(200)
    assert page_title() == "Appearance"
    assert qml_errors(messages) == []


def _type_value(sw, key, text, finish="editingFinished"):
    """Click the value beside a slider, type *text*, then press Enter (or Escape)."""
    from PySide6.QtCore import QMetaObject
    field = _find(sw, "sliderValue-" + key)
    QMetaObject.invokeMethod(field, "forceActiveFocus")
    pump(50)
    shown = field.property("text")
    field.setProperty("text", text)
    if finish == "escape":
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.keyClick(sw, Qt.Key.Key_Escape)
    else:
        QMetaObject.invokeMethod(field, finish)
    pump(100)
    return shown, field.property("text")


def test_slider_value_can_be_typed(ui):
    ctx, messages, _ = ui
    sw = _settings_window(ctx)
    sw.setProperty("page", 0)  # Appearance
    pump(100)
    try:
        assert _type_value(sw, "font_size", "20") == ("15", "20 px")  # the bare number to edit
        assert ctx.settings.value("font_size") == 20
        _type_value(sw, "ui_scale", "150 %")
        assert ctx.settings.value("ui_scale") == 1.5
        _type_value(sw, "ui_scale", "1,23")  # a decimal comma; snapped to the slider's steps
        assert ctx.settings.value("ui_scale") == 0.75  # 1.23 % is below the range: smallest
        _type_value(sw, "ui_scale", "123,4")
        assert ctx.settings.value("ui_scale") == 1.25
        _type_value(sw, "animation_speed", "200")  # twice as fast
        assert ctx.settings.value("animation_speed") == 0.5
        _type_value(sw, "font_size", "99")  # above the range: largest
        assert ctx.settings.value("font_size") == 32
        assert _type_value(sw, "font_size", "big")[1] == "32 px"  # not a number: unchanged
        assert ctx.settings.value("font_size") == 32
        assert _type_value(sw, "font_size", "12", finish="escape")[1] == "32 px"  # Escape: unchanged
        assert ctx.settings.value("font_size") == 32
        sw.setProperty("page", 3)  # Read aloud
        pump(100)
        _type_value(sw, "read_rate", "50")  # half speed
        assert ctx.settings.value("read_rate") == -1.0
    finally:
        for key, value in (("font_size", 15), ("ui_scale", 1.0), ("animation_speed", 1.0),
                           ("read_rate", 0.0)):
            ctx.settings.apply(key, value)
    assert qml_errors(messages) == []


def test_locked_slider_value_cannot_be_typed(ui):
    ctx, _, _ = ui
    sw = _settings_window(ctx)
    sw.setProperty("page", 0)
    ctx.settings.apply("slider_locks", ["font_size"])
    pump(100)
    try:
        assert _find(sw, "sliderValue-font_size").property("enabled") is False
    finally:
        ctx.settings.apply("slider_locks", [])


# --------------------------------------------------------------------------- test voice
def test_test_voice_speaks_the_language_you_write_in(ui, monkeypatch):
    """The voice follows the writing language, so its sample must too, whatever
    the app language is (a French voice reading English sounds wrong)."""
    ctx, _, _ = ui
    from simpledislexic import tts
    said = []
    monkeypatch.setattr(ctx.backend.speech, "say", said.append)
    try:
        ctx.backend._raw.set("language", "fr")  # the French voice, without reloading words
        ctx.backend.testVoice()
        ctx.settings.apply("app_language", "es")
        ctx.backend.testVoice()
        ctx.backend._raw.set("language", "en")
        ctx.backend.testVoice()
    finally:
        ctx.backend._raw.set("language", "en")
        ctx.settings.apply("app_language", "system")
    assert said == [tts.sample_sentence("fr"), tts.sample_sentence("fr"), tts.sample_sentence("en")]
