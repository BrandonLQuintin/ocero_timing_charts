"""gui/paste_import.py: turn a pasted chatbot answer into a chart file.

Pure functions with no Qt, so they are easy to test headlessly. The GUI owns
file naming: the trainee never types ``timingchart_x.py`` into a save dialog,
which is where ``.py.txt`` mistakes used to come from.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime

PREFIX = "timingchart_"
SUFFIX = ".py"
_NAME_MAX = 40

# zero-width characters and the BOM that chat windows sometimes sprinkle in
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)
_CHART_DEF = re.compile(r"def\s+chart\s*\(")
# a fence line: ``` or ~~~, optionally followed by a language ("```python")
_FENCE_LINE = re.compile(r"[ \t]*(`{3,}|~{3,})[^\n]*$")


def clean_text(text):
    """Normalise text copied from a chat window.

    Uses plain newlines and removes zero-width characters, the BOM, and
    non-breaking spaces (a non-breaking space inside Python code is a
    SyntaxError).
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = text.translate(_INVISIBLE)
    return text.replace("\u00a0", " ").replace("\u2028", "\n").replace("\u2029", "\n")


def _fenced_blocks(text):
    """Return the bodies of fenced code blocks (``` or ~~~).

    A final block whose closing fence was lost in the copy is included too.
    """
    blocks, body, fence_char = [], [], None
    for line in text.split("\n"):
        stripped = line.strip()
        if fence_char is None:
            if stripped.startswith("```") or stripped.startswith("~~~"):
                fence_char, body = stripped[0], []
        elif stripped.startswith(fence_char * 3):
            blocks.append("\n".join(body))
            body, fence_char = [], None
        else:
            body.append(line)
    if fence_char is not None:
        blocks.append("\n".join(body))
    return blocks


def extract_code(text):
    """Return the chart code from a pasted chatbot answer, or None if there is none.

    Handles the usual shapes: bare code, one fenced block, chatbot prose around
    the block, several blocks (the one defining ``chart()`` wins), and a copy
    that starts or ends in the middle of the code block.
    """
    text = clean_text(text)
    if not _CHART_DEF.search(text):
        return None
    for block in _fenced_blocks(text):
        if _CHART_DEF.search(block):
            return block.strip() + "\n"
    # chart() is in the text but not inside a fence: take the text as is,
    # without a leading or trailing fence line that rode along in the copy
    lines = text.strip().split("\n")
    if _FENCE_LINE.fullmatch(lines[0]):
        lines = lines[1:]
    if lines and _FENCE_LINE.fullmatch(lines[-1]):
        lines = lines[:-1]
    return "\n".join(lines).strip() + "\n"


def safe_name_part(name):
    """The ``a-z0-9_`` part derived from the name field, or "" if nothing usable.

    Full-width letters and digits become half-width (NFKC); anything that is not
    ``a-z0-9_`` (Japanese text, spaces, symbols) becomes ``_``.
    """
    s = unicodedata.normalize("NFKC", name or "").lower()
    s = re.sub(r"[^a-z0-9_]+", "_", s)
    return re.sub(r"_{2,}", "_", s).strip("_")[:_NAME_MAX].rstrip("_")


def make_stem(name, now=None):
    """Turn the optional name field into a safe file stem ``timingchart_<name>``.

    Falls back to a timestamp when the name is empty or has no usable characters.
    """
    return PREFIX + (safe_name_part(name) or (now or datetime.now()).strftime("%Y%m%d_%H%M%S"))


def file_name_text(name):
    """The file name to show for a name field's content (placeholder if it is blank)."""
    return PREFIX + (safe_name_part(name) or "（日付と時刻）") + SUFFIX
