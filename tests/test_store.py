"""The store: which charts exist, their state, and the cache between launches."""

import json
import os
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QThread

from chart_samples import (
    BROKEN_INVALID, BROKEN_SYNTAX, FOREVER, JP, LONG_AGO, OFF_GRID, SINE, SLOW, STEPPED, chart_named, write_chart,
    write_workbook,
)
from conftest import ROOT, settled, wait_until

NEW = "timingchart_new"


def test_scan_checks_every_chart(qapp, store, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    write_chart(charts_dir, "bad", BROKEN_INVALID)
    store.scan()
    assert set(store.entries) == {"timingchart_sine", "timingchart_bad"}
    assert not store.entries["timingchart_sine"].checked   # until the worker answers
    wait_until(qapp, lambda: settled(store))
    good, bad = store.entries["timingchart_sine"], store.entries["timingchart_bad"]
    assert good.ok is True and good.title == "Sine vs clock" and good.span == "0〜0.1"
    assert good.png is not None and good.png.exists()
    assert bad.ok is False and bad.kind == "invalid" and "period must be > 0" in bad.error
    assert bad.png is None


def test_only_chart_files_are_listed(qapp, store, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    (charts_dir / "notes.txt").write_text("x", encoding="utf-8")
    (charts_dir / "timingchart_data.csv").write_text("x", encoding="utf-8")
    (charts_dir / "timingchart_folder.py").mkdir()
    store.scan()
    assert set(store.entries) == {"timingchart_sine"}


def test_an_off_grid_time_reaches_the_list_as_an_explained_error(qapp, store, charts_dir):
    """What the trainee sees on the red card is what the chatbot has to fix."""
    write_chart(charts_dir, "offgrid", OFF_GRID)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    entry = store.entries["timingchart_offgrid"]
    assert entry.ok is False and entry.kind == "invalid"
    assert "signal 'cs': time is 0.0016 s" in entry.error
    assert "whole multiple of the chart's step (0.00025 s)" in entry.error


def test_a_japanese_title_survives_the_trip_through_the_worker(qapp, store, charts_dir):
    write_chart(charts_dir, "jp", JP)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    entry = store.entries["timingchart_jp"]
    assert entry.ok and entry.title == "アームレストECU 起動・操作" and entry.signals == 2


def test_results_are_cached_between_launches(qapp, charts_dir, store):
    write_chart(charts_dir, "sine", SINE)
    write_chart(charts_dir, "bad", BROKEN_INVALID)
    store.scan()
    wait_until(qapp, lambda: settled(store))

    from gui.store import ChartStore
    from conftest import stop_watching
    again = ChartStore(charts_dir)
    try:
        again.scan()
        # known immediately, straight from the cache: no worker has answered yet
        assert all(entry.checked for entry in again.entries.values())
        assert not again._pending
        assert again.entries["timingchart_sine"].ok is True
        assert again.entries["timingchart_bad"].kind == "invalid"
    finally:
        stop_watching(again)


def test_a_changed_file_is_checked_again(qapp, store, charts_dir):
    path = write_chart(charts_dir, "sine", SINE)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    assert store.entries["timingchart_sine"].ok is True

    path.write_text(BROKEN_INVALID, encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000_000))   # be sure it counts as changed
    store.scan()
    wait_until(qapp, lambda: settled(store))
    assert store.entries["timingchart_sine"].ok is False


def test_a_preview_cached_by_an_older_version_is_made_again(qapp, store, charts_dir, monkeypatch):
    """The cache used to know only the chart file. A new version draws the
    picture differently, so what it cached must not pass for the new picture."""
    write_chart(charts_dir, "sine", SINE)
    store.scan()
    wait_until(qapp, lambda: settled(store))

    import gui.store as store_module
    from conftest import stop_watching
    from gui.store import ChartStore
    current = store_module.CACHE_VERSION
    cache_file = store.cache_dir.joinpath("timingchart_sine.json")
    picture = store.cache_dir.joinpath("timingchart_sine.png")
    cached = json.loads(cache_file.read_text(encoding="utf-8"))
    assert cached["cache"] == current                             # written by this version
    assert picture.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    def launch():
        """A fresh store on the same folder, as at the next start of the program,
        with a picture that is obviously not the one the program draws."""
        picture.write_bytes(b"stale")
        value = ChartStore(charts_dir)
        value.scan()
        wait_until(qapp, lambda: settled(value))                  # never leave workers running
        entry = value.entries["timingchart_sine"]
        return value, entry, json.loads(cache_file.read_text(encoding="utf-8")), picture.read_bytes()

    monkeypatch.setattr(store_module, "CACHE_VERSION", current + 1)   # as after the next change to chartlib
    newer, entry, again, drawn = launch()
    stop_watching(newer)
    assert entry.ok is True and again["cache"] == current + 1
    assert drawn[:8] == b"\x89PNG\r\n\x1a\n"                      # and the picture was made again

    monkeypatch.setattr(store_module, "CACHE_VERSION", current)   # back to this version ...
    for left_behind in (dict(cached, cache=None), {k: v for k, v in cached.items() if k != "cache"}):
        cache_file.write_text(json.dumps(left_behind), encoding="utf-8")   # ... with a cache from before it existed
        previous, entry, rewritten, drawn = launch()
        stop_watching(previous)
        assert entry.ok is True and rewritten["cache"] == current
        assert drawn[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_chart_that_turns_bad_loses_its_picture(qapp, store, charts_dir):
    """Its card is red now; the picture of the good version must not linger in the cache."""
    path = write_chart(charts_dir, "sine", SINE)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    picture = store.cache_dir / "timingchart_sine.png"
    assert picture.exists()

    path.write_text(BROKEN_INVALID, encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000_000))
    store.scan()
    wait_until(qapp, lambda: settled(store))
    assert store.entries["timingchart_sine"].ok is False
    assert not picture.exists()


def test_check_calls_back_on_the_gui_thread(qapp, store):
    store.save_source("timingchart_new", SINE)
    seen = []
    store.scan()
    store.check(NEW, on_done=lambda entry: seen.append((entry, QThread.currentThread())))
    wait_until(qapp, lambda: seen)
    entry, thread = seen[0]
    assert entry.ok is True and entry.title == "Sine vs clock"
    assert thread == qapp.thread()   # the callback ran where the widgets live, not on the worker


def test_checking_an_unknown_chart_calls_back_with_none(qapp, store):
    seen = []
    store.check("timingchart_missing", on_done=seen.append)
    assert seen == [None]


def test_save_csv_writes_next_to_the_chart(qapp, store):
    store.save_source("timingchart_new", SINE)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    seen = []
    store.save_csv(NEW, seen.append)
    wait_until(qapp, lambda: seen)
    assert seen[0]["ok"] is True
    assert store.entries[NEW].csv_path.read_bytes().startswith(b"\xef\xbb\xbftime,clk,sin")


def test_save_csv_of_a_broken_chart_is_refused_without_a_worker(qapp, store, monkeypatch):
    store.save_source("timingchart_new", BROKEN_INVALID)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    import gui.store as store_module
    monkeypatch.setattr(store_module, "run_worker",
                        lambda *a, **k: pytest.fail("no worker should run for a broken chart"))
    seen = []
    store.save_csv(NEW, seen.append)
    assert seen[0]["kind"] == "unavailable"


def test_delete_removes_the_chart_its_csv_and_its_cache(qapp, store):
    store.save_source("timingchart_new", SINE)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    csv = store.entries[NEW].csv_path
    seen = []
    store.save_csv(NEW, seen.append)
    wait_until(qapp, lambda: seen)
    assert csv.exists()
    store.delete(NEW)
    assert NEW not in store.entries
    assert not store.dir.joinpath("timingchart_new.py").exists()
    assert not csv.exists()
    assert not store.cache_dir.joinpath("timingchart_new.json").exists()
    assert not store.cache_dir.joinpath("timingchart_new.png").exists()


def test_a_chart_that_never_ends_times_out_and_is_not_cached(qapp, charts_dir):
    from gui.store import ChartStore
    from conftest import stop_watching
    write_chart(charts_dir, "forever", FOREVER)
    store = ChartStore(charts_dir, worker_timeout=2)
    try:
        store.scan()
        wait_until(qapp, lambda: settled(store), timeout=15)
        entry = store.entries["timingchart_forever"]
        assert entry.ok is False and entry.kind == "timeout"
        assert "did not finish within 2 s" in entry.error
        assert not store.cache_dir.joinpath("timingchart_forever.json").exists()
    finally:
        stop_watching(store)


def test_run_worker_reports_a_worker_that_cannot_start(qapp, monkeypatch, tmp_path):
    """The checking program itself dying is an environment problem (kind
    "worker"), not something a chatbot could fix in the chart."""
    import gui.store as store_module
    dying = tmp_path / "dying_worker.py"
    dying.write_text("import sys\nsys.exit(1)\n", encoding="utf-8")
    monkeypatch.setattr(store_module, "WORKER", dying)
    result = store_module.run_worker(["check", "x.py"], timeout=10)
    assert result["ok"] is False and result["kind"] == "worker"
    assert "1" in result["error"]


def test_the_worker_is_the_script_from_source_and_the_program_itself_in_the_exe(monkeypatch, tmp_path):
    """The exe has no Python to run a script with (sys.executable IS the exe), so
    it starts itself again with --chartworker, which gui/launch.py routes."""
    import gui.store as store_module
    started = []

    class Finished:
        def wait(self, timeout=None):
            return 0

    def popen(cmd, **kwargs):
        started.append((cmd, kwargs["cwd"]))
        Path(cmd[cmd.index("--result") + 1]).write_text('{"ok": true}', encoding="utf-8")
        return Finished()

    monkeypatch.setattr(store_module.subprocess, "Popen", popen)
    assert store_module.run_worker(["selftest"]) == {"ok": True}
    assert started[-1][0][:3] == [sys.executable, str(ROOT / "chartworker.py"), "selftest"]
    assert started[-1][1] == str(ROOT)

    monkeypatch.setattr(store_module.paths, "is_frozen", lambda: True)
    monkeypatch.setattr(store_module.paths, "program_dir", lambda: tmp_path)
    assert store_module.run_worker(["check", "x.py", "--png", "p.png"]) == {"ok": True}
    assert started[-1][0][:6] == [sys.executable, "--chartworker", "check", "x.py", "--png", "p.png"]
    assert started[-1][0][6] == "--result" and len(started[-1][0]) == 8
    assert started[-1][1] == str(tmp_path)


def test_a_chart_that_reads_stdin_fails_at_once_instead_of_waiting(qapp, store, charts_dir):
    """The worker gets no stdin, so a chart calling input() cannot hang until the time limit."""
    write_chart(charts_dir, "ask", 'name = input("name? ")\n' + SINE)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    entry = store.entries["timingchart_ask"]
    assert entry.ok is False and entry.kind == "invalid"
    assert "EOFError" in entry.error


def test_a_result_for_old_content_is_discarded_and_the_file_is_checked_again(qapp, store, charts_dir):
    """The file's identity must be captured before the worker runs, not after.

    scan() updates the entry in place, so a version read afterwards would label
    an old answer with the new file's identity: wrong result, then cached.
    """
    import json
    old = SLOW.replace('Chart("Sine vs clock")', 'Chart("OLD TITLE")')
    new = SINE.replace('Chart("Sine vs clock")', 'Chart("NEW TITLE")')
    path = charts_dir / "timingchart_slow.py"
    path.write_text(old, encoding="utf-8")
    store.scan()
    time.sleep(1.5)                 # the worker has read the old file and is busy in chart()
    path.write_text(new, encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000_000))
    store.scan()
    wait_until(qapp, lambda: settled(store), timeout=20)
    entry = store.entries["timingchart_slow"]
    assert entry.title == "NEW TITLE"
    cached = json.loads(store.cache_dir.joinpath("timingchart_slow.json").read_text(encoding="utf-8"))
    assert cached["title"] == "NEW TITLE" and cached["mtime"] == entry.mtime


def test_cache_files_of_deleted_charts_are_pruned_but_the_draft_survives(qapp, store, charts_dir):
    from gui import draft
    write_chart(charts_dir, "sine", SINE)
    write_chart(charts_dir, "jp", JP)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    sine_cache = [store.cache_dir / f"timingchart_sine{ext}" for ext in (".json", ".png")]
    assert all(p.exists() for p in sine_cache)
    store.save_draft(draft.Draft(description=" unfinished work"))

    (charts_dir / "timingchart_sine.py").unlink()   # e.g. deleted in Explorer
    store.scan()
    assert not any(p.exists() for p in sine_cache)
    assert store.cache_dir.joinpath("timingchart_jp.json").exists()
    assert store.draft_path.exists() and store.draft.description == " unfinished work"


def test_a_draft_is_kept_in_the_cache_folder(store):
    from gui import draft
    store.save_draft(draft.Draft(kind=draft.KIND_CHANGE, target="timingchart_x", request="変える"))
    assert store.draft_path.exists()
    store.clear_draft()
    assert store.draft.is_empty() and not store.draft_path.exists()


# -- the order of the list --------------------------------------------------------


def stems_of(store):
    return [entry.stem for entry in store.sorted_entries()]


def test_the_list_starts_with_the_newest_chart_and_sorts_by_time_or_name(qapp, store, charts_dir):
    from gui.store import SORT_NAME, SORT_TIME
    chart_named(charts_dir, "zeta", "Zebra chart", age=0)
    chart_named(charts_dir, "middle", "chart2", age=25)
    chart_named(charts_dir, "alpha", "chart10", age=50)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    assert stems_of(store) == ["timingchart_zeta", "timingchart_middle", "timingchart_alpha"]   # newest first
    store.set_sort(SORT_TIME, False)
    assert stems_of(store) == ["timingchart_alpha", "timingchart_middle", "timingchart_zeta"]  # oldest first
    store.set_sort(SORT_NAME, False)
    assert stems_of(store) == ["timingchart_middle", "timingchart_alpha", "timingchart_zeta"]  # chart2, chart10, Zebra
    store.set_sort(SORT_NAME, True)
    assert stems_of(store) == ["timingchart_zeta", "timingchart_alpha", "timingchart_middle"]
    with pytest.raises(ValueError):
        store.set_sort("size", True)
    assert (store.sort_key, store.sort_descending) == (SORT_NAME, True)     # a bad request changes nothing


def test_sorting_by_name_ignores_case_and_reads_numbers_as_numbers(qapp, store, charts_dir):
    from gui.store import SORT_NAME, _natural_key
    for stem, title, age in (("a", "fan v10", 0), ("b", "Fan v2", 10), ("c", "fan v1", 20), ("d", "FAN", 30)):
        chart_named(charts_dir, stem, title, age)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    store.set_sort(SORT_NAME, False)
    assert [e.display_title for e in store.sorted_entries()] == ["FAN", "fan v1", "Fan v2", "fan v10"]
    assert _natural_key("b2") > _natural_key("a10") and _natural_key("b") > _natural_key("a10")   # always comparable


def test_setting_the_sort_that_is_already_set_tells_nobody(qapp, store):
    changes = []
    store.changed.connect(lambda: changes.append(store.sort_key))
    store.set_sort("time", True)
    assert changes == []
    store.set_sort("name", False)
    store.set_sort("name", False)
    assert changes == ["name"]


def test_a_broken_chart_is_sorted_by_the_file_name_its_card_shows(qapp, store, charts_dir):
    from gui.store import SORT_NAME
    write_chart(charts_dir, "zzz", BROKEN_SYNTAX)
    chart_named(charts_dir, "aaa", "Aardvark", age=5)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    store.set_sort(SORT_NAME, False)
    assert stems_of(store) == ["timingchart_aaa", "timingchart_zzz"]          # "Aardvark" before "timingchart_zzz"


# -- charts kept in an Excel file --------------------------------------------------


def import_now(qapp, store, path):
    """Import a workbook and return the result, once the GUI thread has it."""
    seen = []
    store.import_workbook(str(path), lambda result: seen.append((result, QThread.currentThread())))
    wait_until(qapp, lambda: seen)
    return seen[0]


def test_a_workbook_becomes_one_chart_file_per_sheet(qapp, store, charts_dir):
    write_chart(charts_dir, "sine", JP)                 # the sheet "sine" replaces this one
    write_chart(charts_dir, "zzz", SINE)
    result, thread = import_now(qapp, store, write_workbook(charts_dir.parent / "book.xlsx"))
    assert thread == qapp.thread()
    assert result["ok"] and result["new"] == 2 and result["replaced"] == 1
    assert result["skipped"] == [] and result["failed"] == []
    assert [(chart["sheet"], chart["stem"]) for chart in result["imported"]] == [
        ("sine", "timingchart_sine"), ("ファン ON-OFF", "timingchart_ファン_on-off"), ("broken", "timingchart_broken"),
    ]
    assert store.source_path("timingchart_sine").read_text(encoding="utf-8") == SINE           # replaced, no question asked
    assert store.source_path("timingchart_ファン_on-off").read_text(encoding="utf-8") == STEPPED  # prose and fence left out
    assert store.source_path("timingchart_zzz").read_text(encoding="utf-8") == SINE             # not in the workbook: untouched
    assert sorted(path.name for path in charts_dir.glob("timingchart_*.py")) == [
        "timingchart_broken.py", "timingchart_sine.py", "timingchart_zzz.py", "timingchart_ファン_on-off.py",
    ]
    wait_until(qapp, lambda: settled(store))                # the new charts are checked like any other
    assert store.entries["timingchart_sine"].ok is True and store.entries["timingchart_sine"].title == "Sine vs clock"
    assert store.entries["timingchart_ファン_on-off"].ok is True
    assert store.entries["timingchart_broken"].ok is False


def test_a_second_sheet_with_the_same_file_name_is_skipped_and_no_other_chart_is_touched(qapp, store, charts_dir):
    """Excel keeps sheet names apart itself (not even "CLK" and "clk"), but two
    of them can still differ only where file names do not. The second used to
    get a made-up name of its own, which could land on an unrelated chart."""
    unrelated = write_chart(charts_dir, "fan_on_2", JP)
    book = write_workbook(charts_dir.parent / "book.xlsx", {"fan on": STEPPED, "fan_on": SINE, "third": JP})
    result, _ = import_now(qapp, store, book)
    assert [(chart["sheet"], chart["stem"]) for chart in result["imported"]] == [
        ("fan on", "timingchart_fan_on"), ("third", "timingchart_third"),
    ]
    assert result["skipped"] == [{"sheet": "fan_on", "reason": "same_name", "other": "fan on"}]
    assert result["new"] == 2 and result["failed"] == []
    assert store.source_path("timingchart_fan_on").read_text(encoding="utf-8") == STEPPED
    assert unrelated.read_text(encoding="utf-8") == JP                # nothing to do with the workbook
    assert sorted(path.name for path in charts_dir.glob("timingchart_*.py")) == [
        "timingchart_fan_on.py", "timingchart_fan_on_2.py", "timingchart_third.py",
    ]


def test_importing_the_same_workbook_again_gives_the_same_files(qapp, store, charts_dir):
    book = write_workbook(charts_dir.parent / "book.xlsx")
    first, _ = import_now(qapp, store, book)
    wait_until(qapp, lambda: settled(store))
    again, _ = import_now(qapp, store, book)
    assert [chart["stem"] for chart in again["imported"]] == [chart["stem"] for chart in first["imported"]]
    assert again["new"] == 0 and again["replaced"] == len(again["imported"])
    assert all(chart["replaced"] for chart in again["imported"])
    assert again["skipped"] == first["skipped"] == []


def test_a_sheet_whose_name_cannot_be_a_file_name_is_skipped_and_reported(qapp, store, charts_dir):
    book = write_workbook(charts_dir.parent / "book.xlsx", {"good": SINE, "___": STEPPED})
    result, _ = import_now(qapp, store, book)
    assert result["ok"] and result["skipped"] == [{"sheet": "___", "reason": "name"}]
    assert [chart["sheet"] for chart in result["imported"]] == ["good"]
    assert [path.name for path in charts_dir.glob("timingchart_*.py")] == ["timingchart_good.py"]


def test_a_chart_file_that_cannot_be_written_does_not_stop_the_others(qapp, store, charts_dir, monkeypatch):
    real = store.save_source

    def locked(stem, code):
        if stem == "timingchart_sine":
            raise PermissionError(13, "used by another process")
        real(stem, code)

    monkeypatch.setattr(store, "save_source", locked)
    result, _ = import_now(qapp, store, write_workbook(charts_dir.parent / "book.xlsx", {"sine": SINE, "other": JP}))
    assert result["ok"] and result["replaced"] == 0 and result["new"] == 1
    assert result["failed"] == [{"sheet": "sine", "error": "used by another process", "when": "save"}]
    assert [chart["sheet"] for chart in result["imported"]] == ["other"]


def test_a_sheet_that_cannot_be_read_is_one_failure_not_the_whole_file(qapp, store, charts_dir, monkeypatch):
    import gui.excel_import as excel_import

    def with_a_broken_sheet(path, cell=excel_import.CELL):
        return [excel_import.SheetChart("good", SINE)], [excel_import.SheetProblem("bad", "AttributeError: boom")]

    monkeypatch.setattr(excel_import, "read_workbook", with_a_broken_sheet)
    result, _ = import_now(qapp, store, charts_dir.parent / "book.xlsx")
    assert result["ok"] and result["new"] == 1
    assert result["failed"] == [{"sheet": "bad", "error": "AttributeError: boom", "when": "read"}]
    assert [chart["sheet"] for chart in result["imported"]] == ["good"]


def test_a_missing_excel_reader_is_reported_as_a_broken_installation(qapp, store, charts_dir, monkeypatch):
    import gui.excel_import as excel_import

    def no_library(path, cell=excel_import.CELL):
        raise ImportError("No module named 'openpyxl'")

    monkeypatch.setattr(excel_import, "read_workbook", no_library)
    result, _ = import_now(qapp, store, charts_dir.parent / "book.xlsx")
    assert result == {"ok": False, "kind": "excel", "reason": "library", "error": "No module named 'openpyxl'"}


def test_two_imports_at_once_do_not_trip_over_each_other(qapp, store, charts_dir):
    """Each save writes through a temp file of its own; one shared name made
    the two lose each other's file."""
    book = write_workbook(charts_dir.parent / "book.xlsx", {"a": SINE, "b": STEPPED, "c": JP})
    seen = []
    for _ in range(3):
        store.import_workbook(str(book), seen.append)
    wait_until(qapp, lambda: len(seen) == 3)
    assert all(result["ok"] and result["failed"] == [] for result in seen), seen
    assert all(len(result["imported"]) == 3 for result in seen)
    assert not [path.name for path in charts_dir.glob("*.tmp")]


def test_a_workbook_with_nothing_in_the_cells_imports_nothing(qapp, store, charts_dir):
    book = write_workbook(charts_dir.parent / "book.xlsx", {"a": None, "b": "  \n"})
    result, _ = import_now(qapp, store, book)
    assert result == {"ok": True, "imported": [], "new": 0, "replaced": 0, "skipped": [], "failed": []}
    assert not list(charts_dir.glob("timingchart_*.py"))


def test_a_file_that_cannot_be_read_is_reported_not_raised(qapp, store, tmp_path):
    """Whatever is wrong with the file, the answer is a result with a reason,
    never an exception (which would leave the trainee with a vanished button)."""
    import zipfile

    old = tmp_path / "book.xls"
    old.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    other = tmp_path / "document.xlsx"                   # a zip, but a Word document
    with zipfile.ZipFile(other, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    cut = tmp_path / "cut.xlsx"                          # the start of a zip, nothing more
    cut.write_bytes(b"PK\x03\x04" + bytes(40))
    cases = [(old, "not_xlsx"), (tmp_path / "nowhere.xlsx", "file"), (other, "not_workbook"), (cut, "not_xlsx")]
    if sys.platform != "win32":                          # chmod(0) only clears the write flag on Windows
        denied = write_workbook(tmp_path / "denied.xlsx")    # a fine workbook this process may not open
        denied.chmod(0)
        cases.append((denied, "file"))
    for path, reason in cases:
        result, _ = import_now(qapp, store, path)
        assert result["ok"] is False and result["kind"] == "excel" and result["reason"] == reason, path
        assert result["error"]


def test_charts_with_the_same_time_keep_the_file_name_order_whichever_way_the_list_goes(qapp, store, charts_dir):
    from gui.store import SORT_TIME
    sine = write_chart(charts_dir, "sine", SINE)
    jp = write_chart(charts_dir, "jp", JP)
    for path in (sine, jp):
        os.utime(path, (LONG_AGO, LONG_AGO))              # as when two files are written within one file-clock tick
    store.scan()
    wait_until(qapp, lambda: settled(store))
    assert stems_of(store) == ["timingchart_jp", "timingchart_sine"]       # newest first: A to Z among equals
    store.set_sort(SORT_TIME, False)
    assert stems_of(store) == ["timingchart_jp", "timingchart_sine"]      # and oldest first: the same


def test_names_that_read_as_one_number_are_still_told_apart(qapp, store, charts_dir):
    from gui.store import SORT_NAME, SORT_TIME
    chart_named(charts_dir, "a", "fan v01", age=0)
    chart_named(charts_dir, "b", "fan v1", age=10)
    chart_named(charts_dir, "c", "1.5 V", age=20)
    chart_named(charts_dir, "d", "1.05 V", age=30)
    chart_named(charts_dir, "e", "v" + "1" * 5000 + " end", age=40)     # text a chatbot might write: must not raise
    chart_named(charts_dir, "fan", "Fan", age=50)                       # a name that is the start of another one,
    chart_named(charts_dir, "fan2", "Fan2", age=60)                     # plus a number: the list used to not build at all
    store.scan()
    wait_until(qapp, lambda: settled(store))
    store.set_sort(SORT_NAME, False)
    assert [entry.display_title[:9] for entry in store.sorted_entries()] == [
        "1.05 V", "1.5 V", "Fan", "Fan2", "fan v01", "fan v1", "v11111111",   # the last: v + 8 of the ones
    ]
    store.set_sort(SORT_TIME, True)
    order = stems_of(store)
    assert order.index("timingchart_fan") < order.index("timingchart_fan2")   # newest first, as with any other names


def test_japanese_titles_come_after_the_latin_ones_in_the_usual_japanese_order(qapp, store, charts_dir):
    from gui.store import SORT_NAME
    for stem, title in (("kanji", "漢字"), ("kata", "カタカナ"), ("hira", "ひらがな"),
                        ("latin", "Zebra"), ("wide", "ＺＥＢＲＡ")):
        chart_named(charts_dir, stem, title, age=0)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    store.set_sort(SORT_NAME, False)
    assert [entry.display_title for entry in store.sorted_entries()] == [
        "Zebra", "ひらがな", "カタカナ", "漢字", "ＺＥＢＲＡ",        # half-width Latin, then kana, kanji, full-width
    ]


def test_the_import_report_arrives_even_when_the_folder_cannot_be_listed_afterwards(
        qapp, store, charts_dir, monkeypatch, capfd):
    """The list's buttons wait for that report: it must come whatever else goes wrong."""
    def exploding():
        raise RuntimeError("folder gone")

    monkeypatch.setattr(store, "scan", exploding)
    seen = []
    store.import_workbook(str(write_workbook(charts_dir.parent / "book.xlsx", {"a": SINE})), seen.append)
    wait_until(qapp, lambda: seen)
    assert seen[0]["ok"] and [chart["sheet"] for chart in seen[0]["imported"]] == ["a"]
    capfd.readouterr()                    # the error is reported on stderr, as every error in a slot is


def test_a_temp_file_left_by_an_interrupted_save_is_removed_on_a_later_scan(qapp, store, charts_dir):
    stale = charts_dir / "timingchart_x.py.1234abcd.tmp"      # a save cut off an hour or more ago
    stale.write_text("half a chart", encoding="utf-8")
    fresh = charts_dir / "timingchart_y.py.5678ef90.tmp"      # a save going on right now
    fresh.write_text("being written", encoding="utf-8")
    other = charts_dir / "notes.tmp"                          # not this program's
    other.write_text("x", encoding="utf-8")
    from gui.store import TEMP_AGE

    old = time.time() - 2 * TEMP_AGE
    os.utime(stale, (old, old))
    write_chart(charts_dir, "z", SINE)
    store.scan()
    wait_until(qapp, lambda: settled(store))
    assert not stale.exists()
    assert fresh.exists() and other.exists()
    assert stems_of(store) == ["timingchart_z"]                # a temp file is never a chart


def test_any_two_names_can_be_compared():
    """One pair that could not be compared once made the list of every chart
    disappear: the sort raised inside a slot."""
    import itertools
    import random
    import string

    from gui.store import _natural_key

    random.seed(0)
    alphabet = string.ascii_letters + string.digits + "._- あア漢＋"
    names = ["".join(random.choice(alphabet) for _ in range(random.randint(0, 8))) for _ in range(400)]
    names += ["fan", "fan2", "Clock", "clock", "Clock2", "v01", "v1", "1.05", "1.5", "", "a" * 3000, "２"]
    keys = {name: _natural_key(name) for name in names}
    for a, b in itertools.combinations(names, 2):
        assert (keys[a] < keys[b]) or (keys[a] > keys[b]) or keys[a] == keys[b], (a, b)
