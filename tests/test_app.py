"""Starting the app: the startup check and the entry point.

The window only needs Qt, but checking charts needs matplotlib in the worker
process. A half-finished setup must be explained in Japanese at startup, not
show up later as a confusing error on every chart.
"""

import os
import subprocess
import sys

import pytest
from PySide6.QtWidgets import QApplication

from conftest import ROOT, stop_watching
from gui import strings as S


def test_run_refuses_to_open_when_charts_cannot_be_checked(qapp, monkeypatch, tmp_path):
    import gui.app as app_module
    import gui.dialogs as dialogs
    shown = []
    monkeypatch.setattr(app_module, "run_worker", lambda args, timeout=0: {
        "ok": False, "error": "ModuleNotFoundError: No module named 'matplotlib'"})
    monkeypatch.setattr(dialogs, "warn", lambda parent, title, text: shown.append((title, text)))
    monkeypatch.setattr(QApplication, "exec",
                        lambda self: pytest.fail("the window must not open"))

    assert app_module.run(tmp_path) == 1
    assert shown == [(S.WORKER_TITLE, S.WORKER_TEXT
                      + f"\n\n{S.DETAIL_LABEL}\nModuleNotFoundError: No module named 'matplotlib'")]


def test_run_opens_the_window_on_the_given_folder_when_the_worker_is_ready(qapp, monkeypatch, tmp_path):
    import gui.app as app_module
    opened = []
    monkeypatch.setattr(app_module, "run_worker", lambda args, timeout=0: {"ok": True})
    monkeypatch.setattr(QApplication, "exec", lambda self: 0)
    monkeypatch.setattr(app_module.MainWindow, "show", lambda self: opened.append(self))
    assert app_module.run(tmp_path) == 0
    assert len(opened) == 1 and opened[0].store.dir == tmp_path
    stop_watching(opened[0].store)
    opened[0].close()


def test_entry_point_explains_a_missing_setup_without_qt(tmp_path):
    """gui.py must still report a missing PySide6 when there is no Qt and no console."""
    stub = tmp_path / "stub" / "PySide6.py"
    stub.parent.mkdir()
    stub.write_text("raise ImportError('No module named PySide6 (simulated)')\n", encoding="utf-8")
    log = tmp_path / "gui_error.log"
    env = {
        **os.environ,
        "PYTHONPATH": str(stub.parent) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        "QT_QPA_PLATFORM": "offscreen",
        "TC_GUI_LOG": str(log),
    }
    proc = subprocess.run(
        [sys.executable, str(ROOT / "gui.py")], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60, env=env, cwd=ROOT,
    )
    assert proc.returncode == 1
    assert S.SETUP_ERROR_TITLE in proc.stderr            # no message box off Windows: the terminal
    assert "pip install -r requirements.txt" in log.read_text(encoding="utf-8")


def test_run_keeps_the_window_alive_while_the_startup_check_runs(qapp, monkeypatch, tmp_path):
    """The first launch can spend a long time in the check. It must run without
    blocking the GUI thread, or the splash turns into "not responding"."""
    import threading
    from PySide6.QtCore import QTimer
    import gui.app as app_module

    released, fired = threading.Event(), []

    def slow_worker(args, timeout=0):
        released.wait(5)                 # only a running event loop lets the timer below fire
        return {"ok": released.is_set()}

    monkeypatch.setattr(app_module, "run_worker", slow_worker)
    QTimer.singleShot(100, lambda: (fired.append(True), released.set()))
    monkeypatch.setattr(QApplication, "exec", lambda self: 0)
    opened = []
    monkeypatch.setattr(app_module.MainWindow, "show", lambda self: opened.append(self))

    assert app_module.run(tmp_path) == 0
    assert fired == [True] and len(opened) == 1
    stop_watching(opened[0].store)
    opened[0].close()


def test_the_log_is_only_created_when_something_is_written_to_it(tmp_path):
    """Started without a console, stderr goes to a log file. A launch that prints
    nothing must not leave an empty gui_error.log in the app folder."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("gui_entry", ROOT / "gui.py")
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    path = tmp_path / "gui_error.log"
    log = entry._LazyLog(path)
    log.flush()
    assert not path.exists()
    log.write("Traceback (most recent call last)\n")
    log.flush()
    log.write("more\n")
    text = path.read_text(encoding="utf-8")
    assert "Traceback" in text and "more" in text
    assert text.count("\n===== ") == 1     # one header line per launch


def test_entry_point_reports_a_library_that_is_present_but_broken(tmp_path):
    """Not just a missing one: an install that raises something else on import
    used to make a windowless app disappear without a word."""
    stub = tmp_path / "stub" / "PySide6.py"
    stub.parent.mkdir()
    stub.write_text("raise RuntimeError('simulated broken install')\n", encoding="utf-8")
    log = tmp_path / "gui_error.log"
    env = {
        **os.environ,
        "PYTHONPATH": str(stub.parent) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        "QT_QPA_PLATFORM": "offscreen",
        "TC_GUI_LOG": str(log),
    }
    proc = subprocess.run(
        [sys.executable, str(ROOT / "gui.py")], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60, env=env, cwd=ROOT,
    )
    assert proc.returncode == 1
    assert S.STARTUP_ERROR_TITLE in proc.stderr
    text = log.read_text(encoding="utf-8")
    assert "simulated broken install" in text
    assert "RuntimeError" in text and "gui_error.log" in text
