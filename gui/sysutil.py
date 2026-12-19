"""gui/sysutil.py: the few things that differ between Windows and elsewhere.

Opening a file in its default program (Excel for a CSV) and showing a file in
Explorer / the file manager.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def open_path(path):
    """Open a file with its default program (Excel for a .csv on Windows)."""
    path = Path(path)
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606  (Windows only)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def reveal(path):
    """Show a file in the file manager, with the file selected if possible."""
    path = Path(path)
    if not path.exists():
        return
    if sys.platform == "win32":
        # Explorer only accepts this exact quoting, so pass a command line string
        subprocess.Popen(f'explorer /select,"{path}"')
    else:
        open_path(path.parent)
