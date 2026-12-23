"""The store: which charts exist, their state, and the cache between launches."""

import json
import os
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QThread

from chart_samples import BROKEN_INVALID, FOREVER, JP, OFF_GRID, SINE, write_chart
from conftest import ROOT, settled, wait_until

NEW = "timingchart_new"
SLOW = "import time\ntime.sleep(3)\n" + SINE   # keeps its check in flight for a few seconds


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
