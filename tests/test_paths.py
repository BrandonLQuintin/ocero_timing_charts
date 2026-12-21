"""Where the program keeps its files: from a source checkout, and as the released exe.

The frozen case is simulated (sys.frozen, sys._MEIPASS and sys.executable are
what PyInstaller sets), so these run on any system.
"""

from types import SimpleNamespace

import pytest

from conftest import ROOT
from gui import paths


@pytest.fixture
def exe(tmp_path, monkeypatch):
    """Pretend to be the released exe, unpacked into a folder of its own."""
    folder = tmp_path / "TimingCharts"
    (folder / "_internal").mkdir(parents=True)
    fake = SimpleNamespace(frozen=True, _MEIPASS=str(folder / "_internal"),
                           executable=str(folder / "TimingCharts.exe"), platform="win32")
    monkeypatch.setattr(paths, "sys", fake)
    monkeypatch.delenv("TC_GUI_LOG", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    return folder


def test_from_source_everything_is_in_the_repository(monkeypatch):
    monkeypatch.delenv("TC_GUI_LOG", raising=False)
    assert not paths.is_frozen()
    assert paths.resource_dir() == ROOT
    assert paths.program_dir() == ROOT
    assert paths.data_dir() == ROOT
    assert paths.log_path() == ROOT / paths.LOG_NAME


def test_the_log_location_can_be_overridden(monkeypatch, tmp_path):
    monkeypatch.setenv("TC_GUI_LOG", str(tmp_path / "elsewhere.log"))
    assert paths.log_path() == tmp_path / "elsewhere.log"


# -- the released exe -----------------------------------------------------------


def test_the_exe_reads_bundled_files_from_next_to_itself(exe):
    assert paths.is_frozen()
    assert paths.resource_dir() == exe / "_internal"
    assert paths.program_dir() == exe


def test_the_exe_keeps_the_users_charts_per_user(exe, tmp_path):
    assert paths.data_dir() == tmp_path / "LocalAppData" / "TimingCharts"
    assert paths.log_path() == paths.data_dir() / paths.LOG_NAME


def test_a_charts_folder_next_to_the_exe_is_used_instead(exe):
    (exe / paths.CHART_DIR_NAME).mkdir()
    assert paths.data_dir() == exe
    assert paths.data_dir() / paths.CHART_DIR_NAME == exe / paths.CHART_DIR_NAME
    assert paths.log_path() == exe / paths.LOG_NAME


def test_only_a_folder_next_to_the_exe_counts_not_a_file(exe):
    (exe / paths.CHART_DIR_NAME).write_text("not a folder", encoding="utf-8")
    assert paths.data_dir() != exe


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder of our own. Every variable the home lookup may read is set
    the same way, because Windows looks at USERPROFILE and Linux at HOME."""
    folder = tmp_path / "home"
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(folder))
    for name in ("HOMEDRIVE", "HOMEPATH"):   # Windows prefers these over USERPROFILE
        monkeypatch.delenv(name, raising=False)
    return folder


def test_without_localappdata_the_users_home_is_used(exe, home, monkeypatch):
    monkeypatch.delenv("LOCALAPPDATA")
    assert paths.data_dir() == home / "AppData" / "Local" / "TimingCharts"


@pytest.mark.parametrize("platform, expected", [
    ("darwin", "Library/Application Support/TimingCharts"),
    ("linux", ".local/share/TimingCharts"),
])
def test_other_systems_use_their_own_place(exe, home, monkeypatch, platform, expected):
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(paths, "sys", SimpleNamespace(**{**vars(paths.sys), "platform": platform}))
    assert paths.data_dir() == home / expected


def test_linux_honours_xdg_data_home(exe, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    monkeypatch.setattr(paths, "sys", SimpleNamespace(**{**vars(paths.sys), "platform": "linux"}))
    assert paths.data_dir() == tmp_path / "xdg" / "TimingCharts"


def test_the_flags_are_plain_command_line_options():
    assert paths.WORKER_FLAG.startswith("--") and paths.SMOKE_FLAG.startswith("--")
    assert paths.WORKER_FLAG != paths.SMOKE_FLAG
