"""Shared fixtures for the GUI tests.

Everything runs headlessly: Qt uses its "offscreen" platform, so no display is
needed (these tests pass with the screen locked). Sample charts are written to
a temporary folder and checked by the real worker process.
"""

import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chart_samples import (  # noqa: E402  (re-exported for the tests)
    BROKEN_INVALID, BROKEN_SYNTAX, FENCED, FOREVER, JP, LETTERS, NOT_A_CHART, OFF_GRID, SINE,
    STEPPED, TOO_FINE, WITH_PROSE, write_chart,
)


def spin(app, seconds=0.05):
    """Process Qt events for a while (worker results arrive as events)."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def wait_until(app, condition, timeout=30.0):
    """Return once condition() is true; raise AssertionError if it never is."""
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    raise AssertionError("timed out waiting for the GUI")


def settled(store_or_window):
    """True once every chart in the store has a check result and none is in flight."""
    store = getattr(store_or_window, "store", store_or_window)
    return bool(store.entries) and not store._pending and all(e.checked for e in store.entries.values())


def stop_watching(store):
    """Detach a store from its folder so it cannot fire after the test."""
    if store._watcher.directories():
        store._watcher.removePaths(store._watcher.directories())
    store._rescan.stop()


@pytest.fixture(autouse=True)
def no_silent_tracebacks(capfd):
    """Qt prints an error raised inside a slot and then carries on, so a broken
    slot would not fail a test by itself. Any traceback during a test is a failure."""
    yield
    err = capfd.readouterr().err
    assert "Traceback (most recent call last)" not in err, f"silent error in a Qt slot:\n{err}"


@pytest.fixture(scope="session")
def qapp():
    from gui.app import create_app
    return create_app([])


@pytest.fixture
def charts_dir(tmp_path):
    folder = tmp_path / "timing_charts"
    folder.mkdir()
    return folder


@pytest.fixture
def store(qapp, charts_dir):
    from gui.store import ChartStore
    value = ChartStore(charts_dir)
    yield value
    stop_watching(value)


@pytest.fixture
def answers_yes(monkeypatch):
    """Every confirmation dialog answers yes, without opening one."""
    import gui.dialogs as dialogs
    monkeypatch.setattr(dialogs, "confirm", lambda *args, **kwargs: True)


@pytest.fixture
def window(qapp, charts_dir, answers_yes):
    from gui.app import MainWindow
    win = MainWindow(charts_dir)
    win.show()
    qapp.processEvents()
    yield win
    stop_watching(win.store)
    win.close()
    win.deleteLater()
    spin(qapp, 0.05)


@pytest.fixture
def no_file_opening(monkeypatch):
    """'Open in Excel' and 'open folder' must not launch anything in a test."""
    import gui.sysutil as sysutil
    opened = []
    monkeypatch.setattr(sysutil, "open_path", opened.append)
    monkeypatch.setattr(sysutil, "reveal", lambda path: opened.append(path))
    return opened
