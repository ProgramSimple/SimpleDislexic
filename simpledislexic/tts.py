"""Read-aloud using the operating system's speech engine (Qt TextToSpeech)."""
from __future__ import annotations

import logging

from PySide6.QtCore import QLocale, QObject, Signal, Slot, Property
from PySide6.QtTextToSpeech import QTextToSpeech

log = logging.getLogger(__name__)

PREFERRED_ENGINES = ("winrt", "sapi", "darwin", "speechd", "flite")


class Speech(QObject):
    availableChanged = Signal()
    voicesChanged = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._tts: QTextToSpeech | None = None
        self._rate = 0.0
        self._voice = ""
        self._language = "en"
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

    @Property(bool, notify=availableChanged)
    def available(self) -> bool:
        return self._tts is not None and self._tts.state() != QTextToSpeech.State.Error

    @Property("QStringList", notify=voicesChanged)
    def voices(self) -> list[str]:
        if self._tts is None:
            return []
        return [v.name() for v in self._tts.availableVoices()]

    def configure(self, rate: float, voice: str, language: str) -> None:
        self._rate, self._voice = max(-1.0, min(1.0, rate)), voice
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

    @Slot(str)
    def say(self, text: str) -> None:
        if self._tts is None or not text.strip():
            return
        self._tts.stop()
        self._tts.say(text)

    @Slot()
    def stop(self) -> None:
        if self._tts is not None:
            self._tts.stop()
