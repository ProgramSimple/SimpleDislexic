"""Prompts for the local-AI writing helpers."""
from __future__ import annotations

import re

from simpledislexic.i18n import N_

# In English for the prompts; tr() them to show them.
LANGUAGE_NAMES = {
    "en": N_("English"), "fr": N_("French"), "es": N_("Spanish"), "de": N_("German"),
    "ru": N_("Russian"), "ja": N_("Japanese"), "it": N_("Italian"), "pt": N_("Portuguese"),
    "zh": N_("Chinese"), "ar": N_("Arabic"), "pl": N_("Polish"), "nl": N_("Dutch"),
    "uk": N_("Ukrainian"), "ko": N_("Korean"), "tr": N_("Turkish"),
}

TASKS = ("improve", "define", "translate")

_SYSTEM = ("You are a gentle writing helper for people with dyslexia. Answer briefly in "
           "plain, simple words. Never add greetings, notes or explanations unless asked.")


def build(task: str, text: str, language: str = "en", target: str = "en") -> tuple[str, str]:
    """Return (system, prompt) for *task*."""
    text = text.strip()
    lang = LANGUAGE_NAMES.get(language, "English")
    if task == "improve":
        return _SYSTEM, (
            f"Fix the spelling, grammar and punctuation of this {lang} text and make it read "
            f"clearly. Keep the writer's meaning and voice. Reply with ONLY the corrected "
            f"text.\n\nText:\n{text}")
    if task == "define":
        return _SYSTEM, (
            f"Give a short, simple definition of the {lang} word \"{text}\" in {lang}, "
            f"then one short example sentence. Format:\nMeaning: ...\nExample: ...")
    if task == "translate":
        # Translation is limited to one word at a time (app.py enforces it too).
        tgt = LANGUAGE_NAMES.get(target, target)
        return _SYSTEM, (
            f"Translate the {lang} word \"{text}\" into {tgt}. Reply with ONLY the "
            f"{tgt} word (or the shortest usual phrase if {tgt} has no single word for it).")
    raise ValueError(f"unknown AI task: {task}")


def clean(output: str) -> str:
    """Strip thinking blocks / code fences some models add."""
    out = re.sub(r"<think>.*?</think>", "", output, flags=re.S).strip()
    out = re.sub(r"^```\w*\n|\n```$", "", out).strip()
    return out


def is_single_word(text: str) -> bool:
    return bool(re.fullmatch(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", text.strip()))
