"""Speech picks the natural voice when one is ready, and falls back to the
system voice otherwise (fakes for both engines: no sound is made)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from simpledislexic import tts  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


class FakeNatural(QObject):
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.said, self.model, self.stopped = [], None, 0

    def set_model(self, path, speaker):
        self.model = (path, speaker)

    def say(self, text, rate):
        self.said.append((text, rate))

    def stop(self):
        self.stopped += 1


class FakeSystem:
    def __init__(self):
        self.said, self.stopped = [], 0

    def say(self, text):
        self.said.append(text)

    def stop(self):
        self.stopped += 1

    def state(self):
        return tts.QTextToSpeech.State.Ready

    def setRate(self, rate):
        pass

    def setLocale(self, locale):
        pass

    def availableVoices(self):
        return []


@pytest.fixture
def speech(monkeypatch):
    monkeypatch.setattr(tts, "NaturalVoice", FakeNatural)
    monkeypatch.setattr(tts.QTextToSpeech, "availableEngines", staticmethod(lambda: []))
    s = tts.Speech()
    s._tts = FakeSystem()
    return s


def test_system_voice_without_a_natural_model(speech):
    speech.configure(0.0, "", "en")
    assert speech.naturalActive is False and speech.available is True
    speech.say("hello")
    assert speech._tts.said == ["hello"]


def test_natural_voice_when_configured(speech):
    speech.configure(0.5, "", "en", "/v/joe.onnx", None)
    assert speech.naturalActive is True
    speech.say("hello")
    assert speech._natural.said == [("hello", 0.5)]
    assert speech._natural.model == ("/v/joe.onnx", None)
    assert speech._tts.said == []


def test_falls_back_to_system_voice_on_failure(speech):
    errors = []
    speech.naturalChanged.connect(lambda: errors.append(speech.naturalError))
    speech.configure(0.0, "", "en", "/v/joe.onnx", None)
    speech.say("hello")
    speech._natural.failed.emit("model is damaged")
    assert speech._tts.said == ["hello"]
    assert speech.naturalError == "model is damaged" and errors[-1] == "model is damaged"
    speech.configure(0.0, "", "en", "/v/cori.onnx", None)
    assert speech.naturalError == ""  # a new voice gets a fresh start


def test_available_with_only_the_natural_voice(speech):
    speech._tts = None
    speech.configure(0.0, "", "en")
    assert speech.available is False
    speech.configure(0.0, "", "en", "/v/joe.onnx", None)
    assert speech.available is True


def test_stop_stops_both(speech):
    speech.configure(0.0, "", "en", "/v/joe.onnx", None)
    speech.say("hello")
    speech.stop()
    assert speech._natural.stopped >= 1 and speech._tts.stopped >= 1


@pytest.mark.parametrize("lang,sentence", [
    ("en", "This is how words will sound."),
    ("fr", "Voici comment les mots vont sonner."),
    ("es", "Así es como sonarán las palabras."),
    ("xx", "This is how words will sound."),  # a language without its own sample
])
def test_sample_sentence_is_in_the_voice_language(lang, sentence):
    assert tts.sample_sentence(lang) == sentence
