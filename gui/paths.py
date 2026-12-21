"""gui/paths.py: where the program's files are.

Two kinds of places. They are the same folder while the program runs from a
source checkout (``python gui.py``), and fall apart once it is the released exe:

resource_dir()  files that ship with the program and never change:
                chatbot.ja.md, and in the exe everything PyInstaller bundled
data_dir()      what the user makes: timing_charts/ with its .cache/, and
                gui_error.log

Standard library only. gui/launch.py needs this before it knows whether it is
the window or a worker, i.e. before anything from Qt is imported.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

WORKER_FLAG = "--chartworker"   # the exe starts itself again with this (gui/store.py)
SMOKE_FLAG = "--smoke-test"     # run the whole program once and report (the release build)
CHART_DIR_NAME = "timing_charts"
LOG_NAME = "gui_error.log"
APP_DIR_NAME = "TimingCharts"

_SOURCE_ROOT = Path(__file__).resolve().parent.parent


def is_frozen():
    """True in the released exe (PyInstaller sets sys.frozen)."""
    return bool(getattr(sys, "frozen", False))


def resource_dir():
    """Where read-only files that ship with the program are."""
    if is_frozen():
        # PyInstaller unpacked the program next to the exe (its sys._MEIPASS)
        return Path(sys._MEIPASS)
    return _SOURCE_ROOT


def program_dir():
    """The folder the program was started from: next to the exe when frozen,
    the repository root otherwise."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return _SOURCE_ROOT


def _user_data_root():
    """Per-user application data, the conventional place on each system."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return Path(base) / APP_DIR_NAME


def data_dir():
    """Where the user's charts, the cache and the log live (timing_charts/ is
    made inside it by the store).

    From source: the repository root, as it always was. In the exe: next to it
    when a timing_charts folder is already there (a portable copy, e.g. one
    prepared with sample charts), otherwise per user. Per user is the default
    on purpose: a new version is unpacked into a new folder, and the charts
    must not look as if they vanished with the old one.
    """
    if not is_frozen():
        return _SOURCE_ROOT
    beside = program_dir()
    if (beside / CHART_DIR_NAME).is_dir():
        return beside
    return _user_data_root()


def log_path():
    """gui_error.log: where tracebacks go when there is no console to show them."""
    override = os.environ.get("TC_GUI_LOG")   # lets a test send it somewhere else
    return Path(override) if override else data_dir() / LOG_NAME
