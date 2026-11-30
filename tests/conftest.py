import pathlib

import pytest

from simpledislexic import config
from simpledislexic.predictor.engine import Predictor
from simpledislexic.predictor.lexicon import Lexicon
from simpledislexic.predictor.user_dict import UserDictionary


@pytest.fixture(scope="session")
def en_lexicon_path():
    return config.BUNDLED_LANG_DIR / "en.tsv.gz", config.BUNDLED_LANG_DIR / "en.fixes.tsv.gz"


@pytest.fixture
def predictor(en_lexicon_path, tmp_path):
    lex = Lexicon.load(*en_lexicon_path)
    return Predictor(lex, UserDictionary(tmp_path / "user.json"), "en")


@pytest.fixture
def tiny_predictor(tmp_path):
    lex = Lexicon({"the": 770, "their": 630, "there": 640, "they're": 520, "dog": 520,
                   "dogs": 480, "bog": 300, "phone": 520, "because": 600, "fuck": 500,
                   "function": 500, "Paris": 480, "par": 400},
                  sensitive={"fuck"}, fixes={"becuase": "because"})
    return Predictor(lex, UserDictionary(tmp_path / "user.json"), "en")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SIMPLEDISLEXIC_HOME", str(tmp_path))
    return pathlib.Path(tmp_path)
