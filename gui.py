#!/usr/bin/env python
"""gui.py: launch the timing chart GUI (a window, in Japanese).

Run:  python gui.py          (trainees use the desktop shortcut / start_gui.bat)

This file stays usable even when things are broken: it needs no Qt to report a
missing setup, and when started without a console (pythonw) it sends tracebacks
to gui_error.log instead of nowhere.
"""

import os
import sys
import traceback
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# TC_GUI_LOG lets a test send the log somewhere else than the app folder
LOG = os.environ.get("TC_GUI_LOG") or os.path.join(HERE, "gui_error.log")


class _LazyLog:
    """A log file that is only created once something is actually written to it.

    When started without a console (pythonw), stdout and stderr point here, so
    tracebacks land in gui_error.log instead of nowhere. A launch that prints
    nothing leaves no empty file behind.
    """

    def __init__(self, path):
        self._path = path
        self._file = None

    def _stream(self):
        if self._file is None:
            self._file = open(self._path, "a", encoding="utf-8", buffering=1)
            self._file.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S} =====\n")
        return self._file

    def write(self, text):
        return self._stream().write(text)

    def flush(self):
        if self._file is not None:
            self._file.flush()

    def isatty(self):
        return False


def _message_box(title, text):
    """A plain Windows message box: works without Qt, so it can report a broken setup."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)  # MB_ICONERROR
    except Exception:   # not on Windows: the terminal will do
        print(f"{title}\n{text}", file=sys.__stderr__)


def _fail(title, text, detail=""):
    """Explain a startup failure to the user, and keep the details for whoever set the PC up."""
    try:
        with open(LOG, "w", encoding="utf-8") as f:
            f.write(text + (f"\n\n{detail}" if detail else ""))
    except OSError:
        pass
    _message_box(title, text)
    return 1


def main():
    if sys.platform == "win32" and (sys.stdout is None or sys.stderr is None):
        # started with pythonw: there is no console, so tracebacks would vanish
        log = _LazyLog(LOG)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log

    from gui import strings as S   # plain text only: no Qt needed

    try:
        from gui.app import run
    except ImportError as exc:
        return _fail(S.SETUP_ERROR_TITLE, f"{S.SETUP_ERROR_TEXT}\n\n({exc})")
    except Exception:
        # a library that is there but does not work (too old, broken install)
        return _fail(S.STARTUP_ERROR_TITLE, S.STARTUP_ERROR_TEXT.format(folder=HERE),
                     traceback.format_exc())
    try:
        return run()
    except Exception:
        return _fail(S.STARTUP_ERROR_TITLE, S.STARTUP_ERROR_TEXT.format(folder=HERE),
                     traceback.format_exc())


if __name__ == "__main__":
    sys.exit(main())
