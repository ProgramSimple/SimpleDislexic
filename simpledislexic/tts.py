"""Read-aloud: a downloaded natural voice (Piper) when one is ready, otherwise
the operating system's speech engine (Qt TextToSpeech)."""
from __future__ import annotations

import logging
from typing import Any

from PySide6.QtCore import QLocale, QObject, Signal, Slot, Property
from PySide6.QtTextToSpeech import QTextToSpeech

from simpledislexic.natural_voice import NaturalVoice

log = logging.getLogger(__name__)

PREFERRED_ENGINES = ("winrt", "sapi", "darwin", "speechd", "flite")

# What "Test voice" reads. It is in the voice's language (the language you write
# in), not the app language: a French voice reading English sounds wrong.
SAMPLE_SENTENCES = {
    "en": "This is how words will sound.",
    "fr": "Voici comment les mots vont sonner.",
    "es": "Así es como sonarán las palabras.",
}


def sample_sentence(lang: str) -> str:
    return SAMPLE_SENTENCES.get(lang, SAMPLE_SENTENCES["en"])


class Speech(QObject):
    availableChanged = Signal()
    voicesChanged = Signal()
    naturalChanged = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._tts: QTextToSpeech | None = None
        self._rate = 0.0
        self._voice = ""
        self._language = "en"
        self._natural: NaturalVoice | None = None  # created when first needed
        self._natural_model: Any = None
        self._natural_speaker: int | None = None
        self._natural_error = ""
        self._last_text = ""
        engines = QTextToSpeech.availableEngines()
        log.info("Speech engines: %s", engines)
        # Prefer the operating system's own speech service; never the "mock"
        # test engine, which is silent.
        preferred = [e for e in PREFERRED_ENGINES if e in engines]
        usable = [e for e in engines if e != "mock"]
        if preferred or usable:
            self._tts = QTextToSpeech((preferred or usable)[0], self)
            self._tts.stateChanged.connect(lambda *_: self.availableChanged.emit())
        self.availableChanged.emit()

    def _system_ok(self) -> bool:
        return self._tts is not None and self._tts.state() != QTextToSpeech.State.Error

    @Property(bool, notify=availableChanged)
    def available(self) -> bool:
        return self._natural_model is not None or self._system_ok()

    @Property(bool, notify=naturalChanged)
    def naturalActive(self) -> bool:
        return self._natural_model is not None

    @Property(str, notify=naturalChanged)
    def naturalError(self) -> str:
        return self._natural_error

    @Property("QStringList", notify=voicesChanged)
    def voices(self) -> list[str]:
        if self._tts is None:
            return []
        return [v.name() for v in self._tts.availableVoices()]

    def configure(self, rate: float, voice: str, language: str,
                  natural_model: Any = None, natural_speaker: int | None = None) -> None:
        self._rate, self._voice = max(-1.0, min(1.0, rate)), voice
        if (natural_model, natural_speaker) != (self._natural_model, self._natural_speaker):
            self._natural_model, self._natural_speaker = natural_model, natural_speaker
            self._natural_error = ""
            if natural_model is None:
                if self._natural is not None:
                    self._natural.stop()
                    self._natural.unload()
            else:
                self._natural_voice().set_model(natural_model, natural_speaker)
            self.naturalChanged.emit()
            self.availableChanged.emit()
        if self._tts is None:
            return
        if language != self._language:
            self._language = language
            self._tts.setLocale(QLocale(language))
            self.voicesChanged.emit()
        self._tts.setRate(self._rate)
        if voice:
            for v in self._tts.availableVoices():
                if v.name() == voice:
                    self._tts.setVoice(v)
                    break

    def _natural_voice(self) -> NaturalVoice:
        if self._natural is None:
            self._natural = NaturalVoice(self)
            self._natural.failed.connect(self._on_natural_failed)
        return self._natural

    def _on_natural_failed(self, message: str) -> None:
        log.warning("Natural voice failed, using the system voice: %s", message)
        self._natural_error = message
        self.naturalChanged.emit()
        if self._system_ok() and self._last_text:
            self._tts.say(self._last_text)  # so the person still hears it
        self._last_text = ""

    @Slot(str)
    def say(self, text: str) -> None:
        if not text.strip():
            return
        self._last_text = text
        if self._natural_model is not None:
            if self._tts is not None:
                self._tts.stop()
            self._natural_voice().say(text, self._rate)
            return
        if self._tts is None:
            return
        self._tts.stop()
        self._tts.say(text)

    @Slot()
    def stop(self) -> None:
        if self._natural is not None:
            self._natural.stop()
        if self._tts is not None:
            self._tts.stop()
