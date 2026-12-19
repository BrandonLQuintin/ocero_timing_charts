"""gui/draft.py: remember an unfinished wizard between launches.

A plain JSON file, no Qt. The trainee can close the window in the middle of
pasting code and pick up where they left off from the list.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

KIND_NEW, KIND_FIX, KIND_CHANGE = "new", "fix", "change"


@dataclass
class Draft:
    kind: str = KIND_NEW      # new chart, or fixing / changing an existing one
    target: str = ""          # file stem of the chart being redone (fix / change)
    stem: str = ""            # file stem already chosen for a new chart (2nd attempt)
    description: str = ""
    name: str = ""
    request: str = ""
    code: str = ""

    def is_empty(self):
        return not (self.description.strip() or self.request.strip() or self.code.strip())


def load(path):
    """Return the saved Draft, or an empty one if there is none or it is unreadable."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return Draft()
        fields = {f: str(data[f]) for f in Draft.__dataclass_fields__ if f in data}
        return Draft(**fields)
    except (OSError, ValueError, TypeError):
        return Draft()


def save(path, draft):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(draft), ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def clear(path):
    try:
        Path(path).unlink()
    except OSError:
        pass
