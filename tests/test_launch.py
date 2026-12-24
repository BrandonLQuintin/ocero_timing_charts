"""Starting the program: the worker flag, the smoke test, the log, and what a
broken setup tells the trainee — from a source checkout and in the exe.

The frozen exe itself is built and tested by .github/workflows/release.yml;
here the same code paths run from source (the smoke test through the real
worker process).
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from conftest import ROOT
from gui import __version__, launch, strings as S
from gui import paths


# -- what a broken setup says ---------------------------------------------------


def test_the_version_looks_like_a_release_tag():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__), "release.yml requires v<major.minor.patch>"
    assert S.WINDOW_TITLE == f"{S.APP_NAME} {__version__}"


def test_from_source_a_broken_setup_explains_how_to_install():
    assert not S.FROZEN
    assert S.WORKER_TEXT is S.WORKER_TEXT_SOURCE
    assert S.SETUP_ERROR_TITLE == S.SETUP_ERROR_TITLE_SOURCE
    assert S.SETUP_ERROR_TEXT is S.SETUP_ERROR_TEXT_SOURCE
    assert S.FIX_COMMAND in S.WORKER_TEXT
    assert S.FIX_COMMAND in S.SETUP_ERROR_TEXT


def test_the_exe_never_tells_a_trainee_to_pip_install():
    """There is no venv in the exe: the libraries are part of it, and a missing
    one means the zip was not unpacked completely or a file was taken away."""
    for text in (S.WORKER_TEXT_EXE, S.SETUP_ERROR_TEXT_EXE):
        assert "pip" not in text
        assert "requirements.txt" not in text
        assert "zip" in text
        assert S.WHO_TO_ASK in text
    assert S.SETUP_ERROR_TITLE_EXE == S.STARTUP_ERROR_TITLE


def test_the_exe_is_never_told_to_delete_its_own_folder():
    """The folder the program is in may be a portable copy holding the charts."""
    assert "削除" not in S.REEXTRACT_TEXT
    assert "新しいフォルダ" in S.REEXTRACT_TEXT


# -- the worker flag (the exe is started again with it) -------------------------


def test_the_worker_flag_runs_chartworker(tmp_path):
    result = tmp_path / "r.json"
    code = launch.main(["TimingCharts.exe", paths.WORKER_FLAG, "selftest", "--result", str(result)])
    assert code == 0
    assert json.loads(result.read_text(encoding="utf-8"))["ok"] is True


def test_the_rest_of_the_command_line_reaches_chartworker(tmp_path):
    result = tmp_path / "r.json"
    code = launch.main(["TimingCharts.exe", paths.WORKER_FLAG, "check",
                        str(tmp_path / "no_such_chart.py"), "--result", str(result)])
    assert code == 0   # the worker ran and reported: its result is the answer, not the exit code
    report = json.loads(result.read_text(encoding="utf-8"))
    assert report["ok"] is False and report["kind"] == "invalid"
    assert "no_such_chart.py" in report["error"]


def test_a_worker_that_cannot_even_be_imported_says_so_on_stderr(monkeypatch, capfd, tmp_path):
    """In the windowed exe an escaping exception opens PyInstaller's own error
    dialog and waits for a click nobody gives. A broken bundle must not get that
    far: the worker reports on stderr (the GUI shows the tail of it) and quits."""
    monkeypatch.setitem(sys.modules, "chartworker", None)   # makes "import chartworker" fail
    code = launch.main(["TimingCharts.exe", paths.WORKER_FLAG, "selftest", "--result",
                        str(tmp_path / "r.json")])
    assert code == 2
    err = capfd.readouterr().err   # read here: the traceback is the point, not a silent error
    assert "Traceback (most recent call last)" in err and "chartworker" in err
    assert not (tmp_path / "r.json").exists()


# -- the smoke test -------------------------------------------------------------


def smoke(tmp_path):
    result = tmp_path / "smoke.json"
    code = launch.main(["TimingCharts.exe", paths.SMOKE_FLAG, "--result", str(result)])
    return code, json.loads(result.read_text(encoding="utf-8"))


def test_the_smoke_test_checks_a_chart_from_start_to_finish(qapp, tmp_path):
    """Window up, one chart checked by the real worker process, CSV saved."""
    code, report = smoke(tmp_path)
    assert code == 0, report
    assert report["ok"] is True and report["kind"] == "smoke"
    assert report["title"] == "Smoke test" and report["signals"] == 2
    assert report["span"] == "0〜0.1"
    assert report["csv"] == "timingchart_smoke.csv" and report["png"] == "timingchart_smoke.png"
    assert report["excel"] == "timingchart_imported.py"     # a chart brought in from an Excel file, and checked
    assert report["version"] == __version__ and report["frozen"] is False


def test_the_smoke_test_leaves_no_temporary_folder_behind(qapp, tmp_path):
    def leftovers():
        return set(Path(tempfile.gettempdir()).glob("timingchart-smoke-*"))
    before = leftovers()
    code, report = smoke(tmp_path)
    assert code == 0, report
    assert leftovers() == before


def test_a_smoke_report_that_cannot_be_written_is_a_failure(qapp, tmp_path):
    """The release build reads the report: a run whose report vanished must not
    look like a pass."""
    code = launch.main(["TimingCharts.exe", paths.SMOKE_FLAG, "--result",
                        str(tmp_path / "no_such_folder" / "smoke.json")])
    assert code == 1
    assert not (tmp_path / "no_such_folder").exists()


def test_the_smoke_test_reports_a_worker_that_cannot_start(qapp, monkeypatch, tmp_path):
    import gui.store as store_module   # the store starts chart checks; gui.app only the startup probe
    monkeypatch.setattr(store_module, "run_worker",
                        lambda args, timeout=0: {"ok": False, "kind": "worker", "error": "no matplotlib"})
    code, report = smoke(tmp_path)
    assert code == 1
    assert report["ok"] is False and report["kind"] == "worker" and "no matplotlib" in report["error"]


def test_the_smoke_test_reports_a_window_that_cannot_be_built(qapp, monkeypatch, tmp_path):
    import gui.app as app_module

    def broken(argv=None):
        raise RuntimeError("Qt is broken")

    monkeypatch.setattr(app_module, "create_app", broken)
    code, report = smoke(tmp_path)
    assert code == 1
    assert report["ok"] is False and "Qt is broken" in report["error"]


def test_the_smoke_test_fails_when_openpyxl_is_missing_from_the_program(tmp_path, monkeypatch):
    """Reading Excel is the only part of the program that needs openpyxl. If the
    copy inside the exe is missing, the release build must notice it here."""
    monkeypatch.setitem(sys.modules, "openpyxl", None)       # as when the library was not bundled
    code, report = smoke(tmp_path)
    assert code == 1 and report["ok"] is False and report["kind"] == "excel"
    assert "openpyxl" in report["error"]


def test_the_smoke_test_fails_when_the_excel_import_does_not_work(qapp, monkeypatch, tmp_path):
    import gui.excel_import as excel_import

    def unreadable(path, cell=excel_import.CELL):
        raise OSError("disk error")

    monkeypatch.setattr(excel_import, "read_workbook", unreadable)
    code, report = smoke(tmp_path)
    assert code == 1 and report["ok"] is False and report["kind"] == "excel"
    assert "Excel import failed" in report["error"] and "disk error" in report["error"]


# -- the log of a launch without a console --------------------------------------


def test_a_log_written_by_the_exe_names_the_version_and_the_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    path = tmp_path / "not" / "there" / "gui_error.log"   # the data folder may not exist yet
    log = launch._LazyLog(path)
    log.flush()
    assert not path.exists()      # nothing written: no file
    log.write("Traceback\n")
    log.flush()
    log.write("more\n")
    text = path.read_text(encoding="utf-8")
    assert "Traceback" in text and "more" in text
    assert text.count("\n===== ") == 1     # one header line per launch
    assert __version__ in text and "(exe)" in text


def test_a_failed_start_keeps_the_details_where_it_says(tmp_path, monkeypatch, capfd):
    log = tmp_path / "deep" / "gui_error.log"
    monkeypatch.setenv("TC_GUI_LOG", str(log))
    assert launch._fail("起動できません", "説明", "Traceback: the details") == 1
    assert log.read_text(encoding="utf-8") == "説明\n\nTraceback: the details"
    shown = S.STARTUP_ERROR_TEXT.format(folder=launch._log_folder())
    assert str(log.parent) in shown
    out = capfd.readouterr()
    assert "起動できません" in out.err and "説明" in out.err   # there is a terminal here: it gets the text


def test_without_a_terminal_a_failed_start_is_a_message_box(tmp_path, monkeypatch, capfd):
    """pythonw and the exe have no terminal (sys.__stderr__ is None): there the
    text goes into a message box, which needs no Qt."""
    import ctypes
    from types import SimpleNamespace
    monkeypatch.setenv("TC_GUI_LOG", str(tmp_path / "gui_error.log"))
    boxes = []
    fake = SimpleNamespace(MessageBoxW=lambda owner, text, title, kind: boxes.append((title, text, kind)))
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=fake), raising=False)
    monkeypatch.setattr(sys, "__stderr__", None)
    assert launch._fail("タイトル", "本文") == 1
    assert boxes == [("タイトル", "本文", 0x10)]      # 0x10 = MB_ICONERROR
    assert capfd.readouterr().err == ""              # nothing was printed anywhere
    assert (tmp_path / "gui_error.log").read_text(encoding="utf-8") == "本文"   # the details are still kept


def test_the_exe_entry_script_starts_the_same_main(tmp_path):
    """packaging/timingcharts.py is what PyInstaller runs: from source it must
    start the very same main(), under the same command line."""
    result = tmp_path / "r.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "packaging" / "timingcharts.py"),
         paths.WORKER_FLAG, "selftest", "--result", str(result)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=tmp_path,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(result.read_text(encoding="utf-8"))["ok"] is True


def test_the_exe_shows_the_texts_written_for_the_exe(monkeypatch):
    """Which text is used is decided once, at import, from is_frozen(): check
    the decision itself, by importing the strings again as the exe would."""
    import importlib
    from gui import paths, strings
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    try:
        frozen = importlib.reload(strings)
        assert frozen.FROZEN is True
        assert frozen.WORKER_TEXT is frozen.WORKER_TEXT_EXE
        assert frozen.SETUP_ERROR_TEXT is frozen.SETUP_ERROR_TEXT_EXE
        assert frozen.SETUP_ERROR_TITLE is frozen.STARTUP_ERROR_TITLE
        assert frozen.RULES_MISSING is frozen.RULES_MISSING_EXE
    finally:
        monkeypatch.undo()
        importlib.reload(strings)
    assert strings.FROZEN is False and strings.WORKER_TEXT is strings.WORKER_TEXT_SOURCE
