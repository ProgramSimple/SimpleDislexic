import time

import pytest

from simpledislexic.predictor.engine import split_context
from simpledislexic.predictor.fuzzy import distance, phonetic_key, prefix_distance


def words(pred):
    return [s.word for s in pred.suggestions]


# ---------- context parsing ----------
@pytest.mark.parametrize("text,fragment,previous", [
    ("", "", None),
    ("hello wor", "wor", "hello"),
    ("hello ", "", "hello"),
    ("I don'", "don'", "i"),
    ("End. Ne", "Ne", None),
    ("well-kno", "well-kno", None),
    ("number 42 ab", "ab", "number"),
])
def test_split_context(text, fragment, previous):
    assert split_context(text) == (fragment, previous)


def test_french_elision():
    frag, _ = split_context("Je pense qu'i", "fr")
    assert frag == "i"
    frag, _ = split_context("aujourd'h", "fr")
    assert frag == "aujourd'h"  # long first part is not an elision


# ---------- metric ----------
def test_distance_confusables_are_cheap():
    assert distance("dog", "bog") == 0.5
    assert distance("dog", "fog") == 1.0
    assert distance("form", "from") == 0.5  # transposition
    assert distance("adress", "address") == 0.5  # doubled letter
    assert distance("dont", "don't") == 0.5  # missing apostrophe
    assert distance("abc", "xyzxyz", limit=1) > 1


def test_prefix_distance():
    assert prefix_distance("becua", "because") <= 0.5
    assert prefix_distance("xyz", "because", limit=1) > 1


def test_phonetic_key_sound_alikes():
    assert phonetic_key("fone") == phonetic_key("phone")
    assert phonetic_key("kat") == phonetic_key("cat")
    assert phonetic_key("knight")[0] == "n"


# ---------- predictions (real English lexicon) ----------
@pytest.mark.parametrize("typed,expected", [
    ("th", "the"), ("beca", "because"), ("becuase", "because"), ("thier", "their"),
    ("freind", "friend"), ("definatly", "definitely"), ("beutiful", "beautiful"),
    ("necesary", "necessary"), ("diffrent", "different"), ("enuf", "enough"),
    ("wuz", "was"), ("fone", "phone"), ("choclate", "chocolate"), ("exsept", "except"),
])
def test_top_suggestion(predictor, typed, expected):
    assert words(predictor.predict(typed))[0] == expected


@pytest.mark.parametrize("typed,expected", [("peple", "people"), ("wether", "whether"),
                                            ("sudenly", "suddenly"), ("dinasor", "dinosaur")])
def test_in_top_three(predictor, typed, expected):
    assert expected in words(predictor.predict(typed))[:3]


def test_misspellings_never_suggested(predictor):
    for typed in ("beca", "defin", "thie"):
        for w in words(predictor.predict(typed, limit=12)):
            assert w not in {"becuase", "definately", "thier"}


def test_case_matching(predictor):
    assert words(predictor.predict("Hel"))[0][0] == "H"
    assert words(predictor.predict("THE"))[0] == "THE"
    assert "I" in words(predictor.predict("i"))
    assert words(predictor.predict("i'm"))[0] == "I'm"
    assert "Paris" in words(predictor.predict("pari"))


def test_typed_real_word_stays_visible(predictor):
    assert "bog" in words(predictor.predict("bog"))[:2]


def test_sensitive_words_never_guessed(predictor):
    for typed in ("f", "fu", "fuc", "fuk", "shi", "bit"):
        assert not any(w.lower().startswith(("fuck", "shit", "bitch"))
                       for w in words(predictor.predict(typed, limit=12))), typed
    assert words(predictor.predict("fuck"))[0] == "fuck"  # typed explicitly: allowed


def test_speed(predictor):
    samples = ["t", "th", "the", "becuase", "definatly", "choclate", "necesary", "zzzz"]
    predictor.predict("warmup")
    start = time.perf_counter()
    for s in samples * 5:
        predictor.predict(s)
    avg_ms = (time.perf_counter() - start) * 1000 / (len(samples) * 5)
    assert avg_ms < 60, avg_ms


def test_similar_words(predictor):
    sim = [s.word for s in predictor.similar("their")]
    assert "there" in sim and "they're" in sim
    assert "bear" not in sim
    assert [s.word for s in predictor.similar("becuase")][0] == "because"
    assert predictor.similar("") == []


# ---------- personalisation ----------
def test_learning_and_bigrams(tiny_predictor):
    p = tiny_predictor
    assert words(p.predict("the"))[0] == "the"
    for _ in range(5):
        p.accept("there", "over")
    assert words(p.predict("over the"))[0] == "there"
    assert words(p.predict("over "))[0] == "there"  # next-word prediction


def test_favorites(tiny_predictor):
    p = tiny_predictor
    p.set_favorite("dogs", True)
    assert words(p.predict("do"))[0] == "dogs"
    p.set_favorite("zorblax", True)  # unknown word becomes a custom word
    assert "zorblax" in words(p.predict("zor"))


def test_block_word(tiny_predictor):
    p = tiny_predictor
    p.block_word("their")
    assert "their" not in words(p.predict("the", limit=12))


def test_user_dictionary_persists(tiny_predictor):
    p = tiny_predictor
    p.add_custom_word("Zelda")
    p.set_favorite("dog", True)
    p.accept("dog", "the")
    p.user.save()
    from simpledislexic.predictor.user_dict import UserDictionary
    again = UserDictionary(p.user.path)
    assert "Zelda" in again.custom_words and "dog" in again.favorites
    assert again.bigrams["the\tdog"] == 1


def test_corrupt_user_dictionary(tmp_path):
    from simpledislexic.predictor.user_dict import UserDictionary
    path = tmp_path / "u.json"
    path.write_text("{not json")
    ud = UserDictionary(path)
    assert ud.favorites == set()
