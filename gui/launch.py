"""gui/launch.py: start the timing chart GUI, and explain a broken setup without Qt.

Started from gui.py (a source checkout) and from the released TimingCharts.exe
(packaging/timingcharts.py). This module stays usable even when things are
broken: it needs no Qt to report a missing setup, and when started without a
console (pythonw, or the exe, which has none) it sends tracebacks to
gui_error.log instead of nowhere.

The exe has no chartworker.py to start, so gui/store.py starts the exe again
with ``--chartworker`` followed by chartworker's own command line; that arrives
here. ``--smoke-test`` runs the whole program once and reports, for the release
build.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from datetime import datetime

from . import __version__, paths


class _LazyLog:
    """A log file that is only created once something is actually written to it.

    When started without a console (pythonw, or the exe), stdout and stderr
    point here, so tracebacks land in gui_error.log instead of nowhere. A
    launch that prints nothing leaves no empty file behind.
    """

    def __init__(self, path):
        self._path = path
        self._file = None

    def _stream(self):
        if self._file is None:
            _ensure_parent(self._path)
            self._file = open(self._path, "a", encoding="utf-8", buffering=1)
            mode = "exe" if paths.is_frozen() else "source"
            self._file.write(f"\n===== {datetime.now():%Y-%m-%d %H:%M:%S}  "
                             f"{paths.APP_DIR_NAME} {__version__} ({mode}) =====\n")
        return self._file

    def write(self, text):
        return self._stream().write(text)

    def flush(self):
        if self._file is not None:
            self._file.flush()

    def isatty(self):
        return False


def _message_box(title, text):
    """Tell the user where they can see it: in the terminal when there is one,
    otherwise in a plain Windows message box (works without Qt, so it can
    report a broken setup). pythonw and the exe have no terminal: their
    sys.__stderr__ is None."""
    if sys.__stderr__ is not None:
        print(f"{title}\n{text}", file=sys.__stderr__)
        return
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)  # MB_ICONERROR
    except Exception:   # not on Windows, after all
        pass


def _ensure_parent(path):
    """The log lives in the data folder, which may not exist yet when things fail this early."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def _fail(title, text, detail=""):
    """Explain a startup failure to the user, and keep the details for whoever set the PC up."""
    path = paths.log_path()
    try:
        _ensure_parent(path)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text + (f"\n\n{detail}" if detail else ""))
    except OSError:
        pass
    _message_box(title, text)
    return 1


def _log_folder():
    return os.path.dirname(paths.log_path())


def _option(argv, name):
    """The value after `name` in argv, or None."""
    try:
        return argv[argv.index(name) + 1]
    except (ValueError, IndexError):
        return None


def _smoke_test(argv):
    """--smoke-test: run the whole program once without a person, then report.

    The release build runs this on the finished exe. The report goes to the
    --result file as JSON; the exit code is 0 only if everything worked, and
    that includes the report being written where it was asked for.
    """
    from .app import smoke_test
    try:
        result = smoke_test()
    except Exception as exc:   # e.g. Qt itself could not be loaded
        result = {"ok": False, "kind": "smoke", "error": f"{type(exc).__name__}: {exc}"}
    out = _option(argv, "--result")
    if out:
        try:
            with open(out, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False)
        except OSError as exc:   # no report for the release build to read: that is a failed run
            result = {**result, "ok": False, "error": f"could not write the report: {exc}"}
    return 0 if result.get("ok") else 1


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    if sys.platform == "win32" and (sys.stdout is None or sys.stderr is None):
        # started without a console: there is no terminal, so tracebacks would vanish
        log = _LazyLog(paths.log_path())
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    flag = argv[1] if len(argv) > 1 else ""
    if flag == paths.WORKER_FLAG:
        # In the windowed exe, an exception that escapes the entry script makes
        # PyInstaller open an error dialog of its own, in English, and wait for a
        # click. The worker has nobody to click: the GUI would only see a time
        # limit run out. So a worker that cannot even be imported says so on
        # stderr (the GUI shows the tail of it) and quits.
        try:
            import chartworker   # the exe is its own worker (see gui/store.py)
        except BaseException:
            try:
                traceback.print_exc()
            except Exception:   # nothing to print to: the missing result says enough
                pass
            return 2
        return chartworker.main(argv[2:])
    if flag == paths.SMOKE_FLAG:
        return _smoke_test(argv[2:])

    from . import strings as S   # plain text only: no Qt needed

    try:
        from .app import run
    except ImportError as exc:
        return _fail(S.SETUP_ERROR_TITLE, f"{S.SETUP_ERROR_TEXT}\n\n({exc})")
    except Exception:
        # a library that is there but does not work (too old, broken install)
        return _fail(S.STARTUP_ERROR_TITLE, S.STARTUP_ERROR_TEXT.format(folder=_log_folder()),
                     traceback.format_exc())
    try:
        return run()
    except Exception:
        return _fail(S.STARTUP_ERROR_TITLE, S.STARTUP_ERROR_TEXT.format(folder=_log_folder()),
                     traceback.format_exc())
