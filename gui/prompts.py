"""gui/prompts.py: build the complete messages the trainee pastes into a chatbot.

The rules are not stored here. They are read from chatbot.ja.md (everything
below the ``---`` line), so the prompt keeps a single home and stays in sync
with chartlib's builder API.

Every message is self-contained: it works in the chat the trainee just opened
and equally in a brand-new one the next day.
"""

from __future__ import annotations

from pathlib import Path

from . import paths

RULES_FILE = paths.resource_dir() / "chatbot.ja.md"   # ships with the program
RULES_MARKER = "---"

FIX_REQUEST = (
    "次のタイミングチャートのファイルにはエラーがあります。"
    "エラーを修正し、ファイル全体を1つのコードブロックで出力してください。"
)
CHANGE_REQUEST = (
    "次のタイミングチャートのファイルを変更してください。"
    "変更後のファイル全体を1つのコードブロックで出力してください。"
)
ERROR_LABEL = "エラー内容："
CODE_LABEL = "現在のコード："
REQUEST_LABEL = "変更内容："


def rules_from_text(text):
    """Return the paste-ready part of a chatbot*.md file: everything below the
    first line that is just ``---`` (the "how to use this file" part above it
    is for humans). Without the marker, the whole text is used."""
    lines = text.replace("\r\n", "\n").split("\n")
    for i, line in enumerate(lines):
        if line.strip() == RULES_MARKER:
            return "\n".join(lines[i + 1:]).strip() + "\n"
    return text.strip() + "\n"


def load_rules(path=None):
    """Read the rules from chatbot.ja.md. Raises OSError if it is missing."""
    return rules_from_text(Path(path or RULES_FILE).read_text(encoding="utf-8"))


def new_chart_message(description, rules):
    """First message of a new chart: what the trainee wants, then the rules."""
    return f"{description.strip()}\n\n{rules.strip()}\n"


def _with_code(request, rules, code, *labelled):
    parts = [rules.strip(), "", request, ""]
    for label, body in labelled:
        parts += [label, str(body).strip(), ""]
    parts += [CODE_LABEL, "```python", code.strip(), "```", ""]
    return "\n".join(parts)


def fix_message(code, error, rules):
    """Ask the chatbot to repair a chart file: rules, the error, the current code."""
    return _with_code(FIX_REQUEST, rules, code, (ERROR_LABEL, error))


def change_message(code, request, rules):
    """Ask the chatbot to change a chart file: rules, the request, the current code."""
    return _with_code(CHANGE_REQUEST, rules, code, (REQUEST_LABEL, request))
