"""The app's own language: every text in the app has a French and a Spanish translation."""
import ast
import json
import re

import pytest

from simpledislexic import config, i18n

QSTR = re.compile(r'qsTr\(\s*"((?:[^"\\]|\\.)*)"\s*\)')
PLACEHOLDER = re.compile(r"%\d|\{\w+\}")


def qml_files():
    return sorted((config.PACKAGE_DIR / "qml").rglob("*.qml"))


def python_files():
    return sorted(p for p in config.PACKAGE_DIR.rglob("*.py") if "__pycache__" not in p.parts)


def source_texts():
    texts = set()
    for path in qml_files():
        texts.update(json.loads(f'"{m}"') for m in QSTR.findall(path.read_text(encoding="utf-8")))
    for path in python_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("tr", "N_") and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                texts.add(node.args[0].value)
    return texts


def test_every_qsTr_is_a_single_literal():
    # qsTr("a" + b) cannot be translated: use qsTr("a %1").arg(b)
    for path in qml_files():
        text = path.read_text(encoding="utf-8")
        assert text.count("qsTr(") == len(QSTR.findall(text)), path.name


def test_the_app_has_texts_to_translate():
    texts = source_texts()
    assert len(texts) > 250
    assert {"Appearance", "Search settings", "App language", "Wrong password."} <= texts


@pytest.mark.parametrize("lang", ["fr", "es"])
def test_every_text_is_translated(lang):
    catalog = i18n.catalog(lang)
    assert sorted(source_texts() - set(catalog)) == []
    assert sorted(set(catalog) - source_texts()) == []  # nothing left over
    assert all(isinstance(v, str) and v.strip() for v in catalog.values())


@pytest.mark.parametrize("lang", ["fr", "es"])
def test_translations_keep_placeholders(lang):
    for source, text in i18n.catalog(lang).items():
        assert sorted(PLACEHOLDER.findall(text)) == sorted(PLACEHOLDER.findall(source)), source


@pytest.mark.parametrize("choice,system,expected", [
    ("system", "fr_FR", "fr"),
    ("system", "es_MX", "es"),
    ("system", "de_DE", "en"),
    ("system", "C", "en"),
    ("es", "fr_FR", "es"),
    ("en", "fr_FR", "en"),
])
def test_resolve_language(choice, system, expected):
    assert i18n.resolve(choice, system) == expected


def test_tr_fills_in_values():
    assert i18n.tr("Version {version} is available.", version="2.0") == "Version 2.0 is available."
