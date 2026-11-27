"""Builds the board page: one self-contained HTML file from the parts in assets/board.

board.html marks where the parts go:
  /*@include <file>*/   replaced by that file's content
  /*@i18n*/{}           replaced by the dictionary of the board's language, as JSON
  lang="@lang"          replaced by the language code
"""
import json
import re
from pathlib import Path

from . import i18n

ASSETS = Path(__file__).resolve().parent.parent.parent / "assets" / "board"
PARTS = ["core.js", "draw.js", "play.js", "link.js", "shell.js"]
_INCLUDE = re.compile(r"/\*@include ([\w.-]+)\*/")


def _part(match):
    return (ASSETS / match.group(1)).read_text(encoding="utf-8").strip()


def assemble(lang):
    """The whole board page for a language, as one string."""
    code = i18n.pick(lang)
    html = (ASSETS / "board.html").read_text(encoding="utf-8")
    html = _INCLUDE.sub(_part, html)
    # "</" inside a <script> could end it early, so it is written as "<\/".
    strings = json.dumps(i18n.load(code), ensure_ascii=False).replace("</", "<\\/")
    return html.replace("/*@i18n*/{}", strings).replace('lang="@lang"', 'lang="%s"' % code)
