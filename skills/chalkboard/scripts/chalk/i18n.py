"""Dictionaries for the words chalkboard puts on a board.

One JSON file per language in assets/board/i18n. English is the base:
a language that lacks a key, or a language with no file, falls back to it.
"""
import json
from pathlib import Path

LANG_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "board" / "i18n"
BASE = "en"


def available():
    return sorted(p.stem for p in LANG_DIR.glob("*.json"))


def pick(lang):
    """The dictionary to use for a requested language tag ("ko-KR" -> "ko")."""
    code = str(lang or "").strip().lower().split("-")[0].split("_")[0]
    return code if code in available() else BASE


def _read(code):
    return json.loads((LANG_DIR / (code + ".json")).read_text(encoding="utf-8"))


def load(lang):
    """A flat {key: text} dictionary for the language, with English underneath."""
    strings = _read(BASE)
    code = pick(lang)
    if code != BASE:
        strings.update(_read(code))
    return strings
