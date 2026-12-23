"""Natural voice: speed mapping, audio queue, resampling, and the synthesis
pipeline with a fake Piper voice and a fake audio player (no sound device)."""
import os
import threading
import time
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from simpledislexic import natural_voice as nv  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


def wait_for(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return cond()


# ---------- pure helpers ----------
@pytest.mark.parametrize("rate,scale", [(0.0, 1.0), (-1.0, 2.0), (1.0, 0.5), (-5, 2.0), (5, 0.5)])
def test_length_scale(rate, scale):
    assert nv.length_scale(rate) == pytest.approx(scale)


def test_silence_is_whole_samples():
    assert nv.silence(0.25, 22050) == b"\0\0" * 5512


def test_pcm_queue():
    q = nv.PcmQueue()
    assert q.size == 0 and q.take(10) == b""
    q.push(b"abcd")
    q.push(b"efgh")
    assert q.size == 8
    assert q.take(3) == b"ab"  # whole 16-bit samples only
    assert q.take(100) == b"cdefgh"
    assert q.size == 0
    q.push(b"wxyz")
    q.clear()
    assert q.size == 0 and q.take(4) == b""


def test_resample():
    np = pytest.importorskip("numpy")
    src = np.arange(0, 1000, 10, dtype=np.int16).tobytes()  # 100 samples
    out = nv.resample(src, 22050, 44100, 1)
    assert len(out) == 200 * 2
    stereo = nv.resample(src, 22050, 22050, 2)
    samples = np.frombuffer(stereo, dtype=np.int16)
    assert len(samples) == 200 and samples[0] == samples[1] and samples[2] == samples[3] == 10


# ---------- the pipeline with fakes ----------
class FakePlayer(QObject):
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.played, self.ended, self.stopped = [], 0, 0

    def play(self, sample_rate, data):
        self.played.append((sample_rate, data))

    def end(self):
        self.ended += 1

    def stop(self):
        self.stopped += 1
        self.played.clear()


class FakeVoice:
    def __init__(self, gate=None):
        self.gate, self.configs = gate, []

    def synthesize(self, text, config):
        self.configs.append(config)
        for sentence in text.split("|"):
            if self.gate is not None:
                self.gate.wait(2)
            yield SimpleNamespace(sample_rate=1000, audio_int16_bytes=sentence.encode())


def make_voice(fake, loads=None):
    player = FakePlayer()

    def loader(path):
        if loads is not None:
            loads.append(path)
        return fake

    voice = nv.NaturalVoice(loader=loader, player=player, config=lambda **kw: kw)
    voice.set_model("/voices/test.onnx", 1)
    return voice, player


def test_say_streams_sentences_with_pauses():
    fake = FakeVoice()
    voice, player = make_voice(fake)
    voice.say("Hi.|There.", 1.0)
    assert wait_for(lambda: player.ended == 1)
    pause = nv.silence(nv.SENTENCE_PAUSE_S, 1000)
    assert player.played == [(1000, b"Hi." + pause), (1000, b"There." + pause)]
    assert fake.configs == [{"speaker_id": 1, "length_scale": 0.5}]


def test_model_loads_once_and_reloads_on_change():
    loads = []
    voice, player = make_voice(FakeVoice(), loads)
    voice.say("a", 0)
    assert wait_for(lambda: player.ended == 1)
    voice.say("b", 0)
    assert wait_for(lambda: player.ended == 2)
    assert loads == ["/voices/test.onnx"]
    voice.set_model("/voices/other.onnx", None)
    voice.say("c", 0)
    assert wait_for(lambda: player.ended == 3)
    assert loads == ["/voices/test.onnx", "/voices/other.onnx"]


def test_new_say_drops_the_old_one():
    gate = threading.Event()
    voice, player = make_voice(FakeVoice(gate))
    voice.say("old one|old two", 0)
    voice.say("new", 0)
    gate.set()
    assert wait_for(lambda: player.ended >= 1)
    QCoreApplication.processEvents()
    assert [d for _, d in player.played if d.startswith(b"old")] == []
    assert any(d.startswith(b"new") for _, d in player.played)


def test_stop_cancels():
    gate = threading.Event()
    voice, player = make_voice(FakeVoice(gate))
    voice.say("one|two", 0)
    voice.stop()
    gate.set()
    time.sleep(0.1)
    QCoreApplication.processEvents()
    assert player.played == [] and player.stopped >= 1


def test_load_error_is_reported():
    voice, player = make_voice(None)

    def broken(path):
        raise RuntimeError("model is damaged")

    voice._loader = broken
    errors = []
    voice.failed.connect(errors.append)
    voice.say("hello", 0)
    assert wait_for(lambda: errors)
    assert "damaged" in errors[0]


def test_player_errors_are_reported():
    voice, player = make_voice(FakeVoice())
    errors = []
    voice.failed.connect(errors.append)
    player.failed.emit("No sound output device found.")
    assert errors == ["No sound output device found."]


def test_idle_unload():
    loads = []
    voice, player = make_voice(FakeVoice(), loads)
    voice.say("a", 0)
    assert wait_for(lambda: player.ended == 1)
    voice.unload()
    voice.say("b", 0)
    assert wait_for(lambda: player.ended == 2)
    assert len(loads) == 2


def test_audio_format_declares_its_channel_layout():
    # regression: a 1-channel format without a channel config reached
    # PipeWire as "aux0" and played in the left ear only
    from PySide6.QtMultimedia import QAudioFormat
    mono = nv.audio_format(22050, 1)
    assert mono.channelConfig() == QAudioFormat.ChannelConfig.ChannelConfigMono
    assert mono.channelCount() == 1 and mono.sampleRate() == 22050
    assert mono.sampleFormat() == QAudioFormat.SampleFormat.Int16
    stereo = nv.audio_format(48000, 2)
    assert stereo.channelConfig() == QAudioFormat.ChannelConfig.ChannelConfigStereo
    assert stereo.channelCount() == 2
