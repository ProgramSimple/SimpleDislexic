"""Natural (Piper) voice packs: manifest, choosing, verified download, removal."""
import hashlib
import re

import pytest

from simpledislexic import config, langpacks, voices
from test_network import FakeResp, FakeSession


# ---------- the real manifest ----------
def test_manifest_is_pinned_and_complete():
    assert re.fullmatch(r"[0-9a-f]{40}", voices.revision())
    seen = set()
    for lang in ("en", "es", "fr"):
        options = voices.voices_for(lang)
        assert len(options) >= 2
        assert sum(v.default for v in options) == 1
        for v in options:
            assert v.id not in seen
            seen.add(v.id)
            assert v.name and v.description and v.credit
            names = [f.name for f in v.files]
            assert names == [f"{v.model}.onnx", f"{v.model}.onnx.json", f"{v.model}.MODEL_CARD.txt"]
            for f in v.files:
                assert re.fullmatch(r"[0-9a-f]{64}", f.sha256) and f.size > 0


def test_get_falls_back_to_the_language_default():
    default = voices.get("en", "")
    assert default.default and default.id == "en_US-joe-medium"
    assert voices.get("en", "no-such-voice") == default
    assert voices.get("en", "en_GB-cori-medium").name == "Cori"
    assert voices.get("en", "fr_FR-siwis-medium") == default  # other language's voice
    assert voices.get("xx", "") is None


def test_multi_speaker_voices_pick_a_speaker():
    assert voices.get("es", "es_ES-sharvard-medium-F").speaker == 1
    assert voices.get("fr", "fr_FR-upmc-medium-pierre").speaker == 1
    assert voices.get("en", "").speaker is None


def test_urls_pinned_revision_then_release_mirror(monkeypatch):
    monkeypatch.setattr(config, "UPDATE_REPO", "someone/SimpleDislexic")
    v = voices.get("en", "")
    onnx = v.files[0]
    first, second = voices.urls(v, onnx)
    assert first == (f"https://huggingface.co/rhasspy/piper-voices/resolve/{voices.revision()}/"
                     "en/en_US/joe/medium/en_US-joe-medium.onnx")
    assert second == ("https://github.com/someone/SimpleDislexic/releases/download/"
                      f"{config.VOICE_TAG}/en_US-joe-medium.onnx")
    card = voices.urls(v, v.files[2])[0]
    assert card.endswith("/en/en_US/joe/medium/MODEL_CARD")


def test_no_mirror_when_repo_unconfigured(monkeypatch):
    monkeypatch.setattr(config, "UPDATE_REPO", "OWNER/SimpleDislexic")
    v = voices.get("en", "")
    assert len(voices.urls(v, v.files[0])) == 1


# ---------- download / install / remove, with a fake voice ----------
BODIES = {"tiny.onnx": b"onnx bytes", "tiny.onnx.json": b"{}", "tiny.MODEL_CARD.txt": b"card"}


@pytest.fixture
def tiny(home, monkeypatch):
    files = tuple(langpacks.PackFile(n, hashlib.sha256(b).hexdigest(), len(b)) for n, b in BODIES.items())
    voice = voices.Voice(id="tiny-a", lang="xx", model="tiny", name="Tiny", description="Test",
                         speaker=None, credit="test", default=True, files=files,
                         sources=("xx/tiny.onnx", "xx/tiny.onnx.json", "xx/MODEL_CARD"))
    monkeypatch.setattr(voices, "manifest", lambda: {"xx": [voice]})
    return voice


def test_download_install_remove(tiny):
    assert voices.model_path(tiny) is None
    session = FakeSession({"tiny.onnx": FakeResp(body=BODIES["tiny.onnx"]),
                           "tiny.onnx.json": FakeResp(body=BODIES["tiny.onnx.json"]),
                           "MODEL_CARD": FakeResp(body=BODIES["tiny.MODEL_CARD.txt"])})
    seen = []
    voices.download(tiny, seen.append, session=session)
    assert seen[-1] == 1.0
    assert voices.model_path(tiny) == voices.install_dir() / "tiny.onnx"
    assert voices.is_installed(tiny)
    assert (voices.install_dir() / "tiny.MODEL_CARD.txt").read_bytes() == b"card"
    voices.remove(tiny)
    assert not voices.is_installed(tiny)
    assert not any(voices.install_dir().iterdir())


def test_partly_installed_voice_is_not_used(tiny):
    voices.install_dir().joinpath("tiny.onnx").write_bytes(BODIES["tiny.onnx"])
    assert voices.model_path(tiny) is None


def test_tampered_download_is_rejected(tiny):
    session = FakeSession(FakeResp(body=b"tampered"))
    with pytest.raises(langpacks.LangPackError, match="checksum"):
        voices.download(tiny, session=session)
    assert voices.model_path(tiny) is None
    assert not list(voices.install_dir().glob("*"))


def test_listing_for_qml(tiny):
    [item] = voices.listing("xx", "")
    assert item == {"id": "tiny-a", "name": "Tiny", "description": "Test", "credit": "test",
                    "installed": False, "sizeMb": 0, "current": False}


# ---------- which voice reads aloud ----------
def test_active_needs_enabled_supported_and_installed(tiny, monkeypatch):
    monkeypatch.setattr(voices, "supported", lambda: True)
    assert voices.active("xx", "", True) is None  # not downloaded
    for f, body in zip(tiny.files, BODIES.values()):
        (voices.install_dir() / f.name).write_bytes(body)
    assert voices.active("xx", "", True) == (voices.install_dir() / "tiny.onnx", None)
    assert voices.active("xx", "", False) is None  # switched off
    monkeypatch.setattr(voices, "supported", lambda: False)
    assert voices.active("xx", "", True) is None  # this copy can't run Piper
    assert voices.active("zz", "", True) is None  # no voices for the language


def test_falls_back_to_another_downloaded_voice(home, monkeypatch):
    def voice(vid, default):
        files = (langpacks.PackFile(f"{vid}.onnx", "0" * 64, 1),)
        return voices.Voice(id=vid, lang="xx", model=vid, name=vid, description="", speaker=None,
                            credit="", default=default, files=files, sources=("x",))

    a, b, c = voice("a", True), voice("b", False), voice("c", False)
    monkeypatch.setattr(voices, "manifest", lambda: {"xx": [a, b, c]})
    monkeypatch.setattr(voices, "supported", lambda: True)

    def install(v):
        (voices.install_dir() / f"{v.id}.onnx").write_bytes(b"x")

    assert voices.in_use("xx", "b") is None
    install(c)
    assert voices.in_use("xx", "b") == c  # chosen b isn't downloaded: any downloaded one
    install(a)
    assert voices.in_use("xx", "b") == a  # ...the default first
    install(b)
    assert voices.in_use("xx", "b") == b  # the chosen one once it's there
    assert voices.active("xx", "b", True)[0].name == "b.onnx"
    assert [i["current"] for i in voices.listing("xx", "b")] == [False, True, False]


def test_chosen_voice_wins_with_the_real_manifest(home, monkeypatch):
    # regression: the chosen voice was matched by identity, but manifest()
    # builds new Voice objects on every call, so the default always won
    monkeypatch.setattr(voices, "supported", lambda: True)
    for vid in ("en_US-joe-medium", "en_GB-cori-medium"):
        for f in voices.get("en", vid).files:
            with open(voices.install_dir() / f.name, "wb") as fh:
                fh.truncate(f.size)
    assert voices.in_use("en", "en_GB-cori-medium").id == "en_GB-cori-medium"
    assert voices.in_use("en", "").id == "en_US-joe-medium"
    current = [i["id"] for i in voices.listing("en", "en_GB-cori-medium") if i["current"]]
    assert current == ["en_GB-cori-medium"]


def test_every_voice_description_can_be_translated():
    import json
    data = json.loads((voices.config.PACKAGE_DIR / "data" / "voices.json").read_text(encoding="utf-8"))
    found = set()

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("description"), str):
                found.add(node["description"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    assert found and found <= set(voices.DESCRIPTIONS)
