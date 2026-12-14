"""Natural (Piper) read-aloud: neural speech made on this computer, played with Qt.

Text is synthesised one sentence at a time in a worker thread, so reading
starts as soon as the first sentence is ready. A short pause is added after
each sentence, which makes longer text sound far less mechanical.
"""
from __future__ import annotations

import logging
import threading
from collections import deque
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QObject, QTimer, Qt, Signal

from simpledislexic.i18n import tr

log = logging.getLogger(__name__)

SENTENCE_PAUSE_S = 0.25
IDLE_UNLOAD_MS = 10 * 60 * 1000  # free the model's memory after 10 minutes unused
PUMP_MS = 20


def length_scale(rate: float) -> float:
    """Read-aloud speed (-1 slow .. 1 fast) as Piper's length scale (2.0 .. 0.5)."""
    return 2.0 ** -max(-1.0, min(1.0, rate))


def _name(enum_value: Any) -> str:
    # Qt 6 renamed QAudio to QtAudio and PySide treats the two as different
    # types, so compare audio states and errors by name.
    return getattr(enum_value, "name", str(enum_value))


def audio_format(sample_rate: int, channels: int) -> Any:
    """16-bit PCM format that says how its channels are laid out. Without the
    channel config a mono stream reaches PipeWire/PulseAudio as "aux0" and is
    played in the left ear only."""
    from PySide6.QtMultimedia import QAudioFormat

    fmt = QAudioFormat()
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    fmt.setSampleRate(sample_rate)
    fmt.setChannelConfig(QAudioFormat.ChannelConfig.ChannelConfigMono if channels == 1
                         else QAudioFormat.ChannelConfig.ChannelConfigStereo)
    return fmt


def silence(seconds: float, sample_rate: int) -> bytes:
    return b"\0\0" * int(sample_rate * seconds)


def resample(pcm: bytes, src_rate: int, dst_rate: int, channels: int) -> bytes:
    """16-bit mono PCM at *src_rate* as 16-bit PCM at *dst_rate* with *channels*."""
    import numpy as np

    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if src_rate != dst_rate and len(x):
        n = int(round(len(x) * dst_rate / src_rate))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
    if channels > 1:
        x = np.repeat(x, channels)
    return np.clip(np.round(x), -32768, 32767).astype(np.int16).tobytes()


class PcmQueue:
    """Audio waiting to be played, as a queue of byte chunks."""

    def __init__(self) -> None:
        self._chunks: deque[bytes] = deque()
        self.size = 0

    def push(self, data: bytes) -> None:
        if data:
            self._chunks.append(data)
            self.size += len(data)

    def take(self, maxlen: int, frame: int = 2) -> bytes:
        """Up to *maxlen* bytes, always a whole number of *frame*-byte frames."""
        want = min(maxlen, self.size)
        want -= want % frame
        out = bytearray()
        while len(out) < want:
            chunk = self._chunks.popleft()
            need = want - len(out)
            if len(chunk) > need:
                self._chunks.appendleft(chunk[need:])
                chunk = chunk[:need]
            out += chunk
        self.size -= len(out)
        return bytes(out)

    def clear(self) -> None:
        self._chunks.clear()
        self.size = 0


class AudioPlayer(QObject):
    """Plays 16-bit mono PCM handed to it in pieces, through the default output."""

    failed = Signal(str)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._queue = PcmQueue()
        self._sink: Any = None
        self._io: Any = None
        self._rate = 0  # sample rate of the audio we are given
        self._out_rate = 0
        self._channels = 1
        self._convert = False
        self._ending = False
        self._timer = QTimer(self, interval=PUMP_MS)
        self._timer.timeout.connect(self._pump)

    def play(self, sample_rate: int, data: bytes) -> None:
        if self._sink is None or sample_rate != self._rate:
            if not self._open(sample_rate):
                return
        if self._io is None:
            self._io = self._sink.start()
        if self._convert:
            data = resample(data, sample_rate, self._out_rate, self._channels)
        self._queue.push(data)
        self._ending = False
        self._pump()
        self._timer.start()

    def end(self) -> None:
        """Nothing more is coming: stop once what is queued has been heard."""
        self._ending = True
        if self._io is not None:
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self._queue.clear()
        self._ending = False
        if self._sink is not None:
            self._sink.stop()
        self._io = None

    def _open(self, sample_rate: int) -> bool:
        from PySide6.QtMultimedia import QAudioSink, QMediaDevices

        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            self.failed.emit(tr("No sound output device was found."))
            return False
        fmt = audio_format(sample_rate, 1)
        self._convert, self._out_rate, self._channels = False, sample_rate, 1
        if not device.isFormatSupported(fmt):
            preferred = device.preferredFormat()
            fmt = audio_format(preferred.sampleRate(), 1 if preferred.channelCount() == 1 else 2)
            if not device.isFormatSupported(fmt):
                self.failed.emit(tr("The sound output does not support 16-bit audio."))
                return False
            self._convert = True
            self._out_rate, self._channels = fmt.sampleRate(), fmt.channelCount()
        self.stop()
        if self._sink is not None:
            self._sink.deleteLater()
        # Not connected to stateChanged: PySide can't convert its QAudio::State
        # argument. _pump() checks the state and errors instead.
        self._sink = QAudioSink(device, fmt, self)
        self._rate = sample_rate
        return True

    def _pump(self) -> None:
        if self._io is None:
            self._timer.stop()
            return
        error = _name(self._sink.error())
        if error not in ("NoError", "UnderrunError"):
            log.warning("Audio output error: %s", error)
            self.stop()
            self.failed.emit(tr("The sound output stopped working."))
            return
        free = self._sink.bytesFree()
        if free > 0 and self._queue.size:
            data = self._queue.take(free, 2 * self._channels)
            if data:
                self._io.write(data)
        if self._ending and not self._queue.size and _name(self._sink.state()) == "IdleState":
            self.stop()  # everything has been played


def _load_piper(path: str | Path) -> Any:
    from piper_tts import PiperVoice

    return PiperVoice.load(str(path))


def _piper_config(**kwargs: Any) -> Any:
    from piper_tts import SynthesisConfig

    return SynthesisConfig(**kwargs)


class NaturalVoice(QObject):
    """Reads text aloud with a Piper voice model."""

    failed = Signal(str)
    _chunk = Signal(int, int, object)  # generation, sample rate, PCM bytes
    _done = Signal(int)
    _error = Signal(int, str)

    def __init__(self, parent: QObject | None = None,
                 loader: Callable[[Any], Any] | None = None, player: Any = None,
                 config: Callable[..., Any] | None = None):
        super().__init__(parent)
        self._loader = loader or _load_piper
        self._config = config or _piper_config
        self._player = player if player is not None else AudioPlayer(self)
        self._player.failed.connect(self._on_player_failed)
        self._model: Any = None
        self._speaker: int | None = None
        self._lock = threading.Lock()
        self._loaded: Any = None
        self._loaded_path: Any = None
        self._gen = 0  # bumped to cancel whatever is being read
        q = Qt.ConnectionType.QueuedConnection
        self._chunk.connect(self._on_chunk, q)
        self._done.connect(self._on_done, q)
        self._error.connect(self._on_error, q)
        self._idle = QTimer(self, singleShot=True, interval=IDLE_UNLOAD_MS)
        self._idle.timeout.connect(self.unload)

    def set_model(self, path: Any, speaker: int | None) -> None:
        if (path, speaker) == (self._model, self._speaker):
            return
        self.stop()
        self._model, self._speaker = path, speaker
        if path != self._loaded_path:
            self.unload()

    def unload(self) -> None:
        with self._lock:
            self._loaded = self._loaded_path = None

    def say(self, text: str, rate: float) -> None:
        self.stop()
        if self._model is None or not text.strip():
            return
        self._idle.stop()
        config = self._config(speaker_id=self._speaker, length_scale=length_scale(rate))
        threading.Thread(target=self._work, args=(self._gen, self._model, text, config),
                         daemon=True, name="natural-voice").start()

    def stop(self) -> None:
        self._gen += 1
        self._player.stop()

    # -- worker thread
    def _voice(self, path: Any) -> Any:
        with self._lock:
            if self._loaded is None or self._loaded_path != path:
                self._loaded = self._loader(path)
                self._loaded_path = path
            return self._loaded

    def _work(self, gen: int, path: Any, text: str, config: Any) -> None:
        try:
            voice = self._voice(path)
            for chunk in voice.synthesize(text, config):
                if gen != self._gen:
                    return
                rate = chunk.sample_rate
                self._chunk.emit(gen, rate, chunk.audio_int16_bytes + silence(SENTENCE_PAUSE_S, rate))
            if gen == self._gen:
                self._done.emit(gen)
        except Exception as exc:  # noqa: BLE001 - reported to the user, never crash
            log.warning("Natural voice failed: %s", exc, exc_info=True)
            self._error.emit(gen, str(exc) or exc.__class__.__name__)

    # -- main thread
    def _on_chunk(self, gen: int, rate: int, data: bytes) -> None:
        if gen == self._gen:
            self._player.play(rate, data)

    def _on_done(self, gen: int) -> None:
        if gen == self._gen:
            self._player.end()
            self._idle.start()

    def _on_error(self, gen: int, message: str) -> None:
        if gen == self._gen:
            self.failed.emit(tr("The natural voice could not be used ({error}).", error=message))

    def _on_player_failed(self, message: str) -> None:
        self.failed.emit(message)
