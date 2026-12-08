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
    import simpledislexic.app as appmod
    notes = []
    appmod.notify = lambda tray, title, msg: notes.append(msg) or True
    messages = []
    qInstallMessageHandler(lambda mode, ctx, msg: messages.append(msg))
    ctx = appmod.create_app(["test"])
    pump(500)
    yield ctx, messages, notes
    ctx.backend.shutdown()
    qInstallMessageHandler(None)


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
