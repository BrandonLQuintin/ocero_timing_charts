"""gui/store.py: which charts exist, in what order, and what state each is in.

The store is the only place that talks to the worker (chartworker.py, or in
the released exe the program itself) and to the chart files. Worker calls and
imports run on background threads and their results come back to the GUI
thread through signals, so the window stays responsive and never runs chart
code or matplotlib itself. (That is also why this module must not import
chartlib.)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from . import draft, excel_import, paths
from .paste_import import PREFIX, SUFFIX

WORKER = paths.resource_dir() / "chartworker.py"   # from a source checkout
CACHE_DIR = ".cache"
# Bump whenever chartlib draws or checks a chart differently: a result cached by
# an older version, its preview picture included, must not be shown as current.
CACHE_VERSION = 2
WORKER_TIMEOUT = 20.0   # seconds per chart: one that loops forever only stalls itself
MAX_PARALLEL = 3        # charts checked at the same time
TEMP_AGE = 3600.0       # seconds: the temp file of a save older than this was left behind by one that died
SORT_TIME, SORT_NAME = "time", "name"   # what the list can be sorted by
# Windows: the worker must not flash a console window
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_DIGITS = re.compile(r"(\d+)")
_DIGITS_IN_KEY = 30     # Python will not make an int of a much longer run, and no title means it


def _natural_key(text):
    """"chart2" before "chart10": runs of digits compare as numbers, and letters
    ignore their case.

    A key is (the key proper, the text itself). Inside the key proper, even
    positions are always text and odd ones always numbers, so any two can be
    compared: the text must stay OUT of it, where it would land on a position
    of the other kind ("fan" next to "fan2" is ('fan') next to ('fan', 2, ''),
    and a tuple element after that would be a string against a number). The
    text comes second so that names that read as one number ("v01" and "v1",
    "1.05" and "1.5") are still told apart.
    """
    key = []
    for index, part in enumerate(_DIGITS.split(text)):
        if index % 2:
            key.append(int(part[:_DIGITS_IN_KEY]))
        else:
            key.append(part.casefold())
    return tuple(key), text


@dataclass
class ChartEntry:
    """One chart file and everything the last check learned about it."""

    path: Path
    mtime: float = 0.0
    size: int = 0
    checked: bool = False       # a result is available (good or bad)
    ok: bool | None = None
    title: str = ""
    signals: int = 0
    span: str = ""
    error: str = ""
    kind: str = ""              # for failures: invalid / timeout / render / crash / worker
    png: Path | None = None     # preview picture in the cache

    @property
    def stem(self):
        return self.path.stem

    @property
    def version(self):
        """Identifies the content of the file this state describes."""
        return (self.mtime, self.size)

    @property
    def display_title(self):
        return self.title or self.stem

    @property
    def date_text(self):
        try:
            d = datetime.fromtimestamp(self.mtime)
        except (OverflowError, OSError, ValueError):
            return "?"
        return f"{d.year}/{d.month}/{d.day} {d:%H:%M}"

    @property
    def csv_path(self):
        return self.path.with_suffix(".csv")


def _worker_command():
    """How the worker is started: the script in a checkout, the program itself
    when it is the exe.

    The exe has no chartworker.py to run: sys.executable is the exe, not a
    Python that takes a script. So the exe is started again with
    paths.WORKER_FLAG, and gui/launch.py hands the rest of the command line to
    chartworker. The time limit and the killed process then cover the whole
    worker: in a one-folder build (packaging/TimingCharts.spec) the exe *is*
    the worker process.
    """
    if paths.is_frozen():
        return [sys.executable, paths.WORKER_FLAG]
    return [sys.executable, str(WORKER)]


def run_worker(args, timeout=WORKER_TIMEOUT):
    """Run the worker with args and return its result dict. Never raises.

    The time limit is a hard bound: the worker gets no stdin (a chart that
    calls input() fails at once instead of waiting), its output goes to a file
    rather than a pipe (so nothing a chart spawns can keep us waiting), and
    after the limit the process is killed.
    """
    fd, name = tempfile.mkstemp(prefix="timingchart-", suffix=".json")
    os.close(fd)
    result_file = Path(name)
    cmd = [*_worker_command(), *map(str, args), "--result", str(result_file)]
    env = {**os.environ, "MPLBACKEND": "Agg", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as diagnostics:
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(paths.program_dir()), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=diagnostics, env=env, creationflags=_NO_WINDOW,
            )
        except OSError as exc:
            result_file.unlink(missing_ok=True)
            return {"ok": False, "kind": "worker", "error": f"{type(exc).__name__}: {exc}"}
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
            result_file.unlink(missing_ok=True)
            return {"ok": False, "kind": "timeout",
                    "error": f"TimeoutError: did not finish within {timeout:g} s"}

        tail = []
        try:
            result = json.loads(result_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # no usable result: the worker itself died (or could not even import matplotlib)
            diagnostics.seek(0)
            tail = [line for line in diagnostics.read().splitlines() if line.strip()][-3:]
            result = {"ok": False, "kind": "worker",
                      "error": "\n".join(tail) or f"worker exited with code {proc.returncode}"}
    result_file.unlink(missing_ok=True)
    return result


class _Bridge(QObject):
    """Carries a background result back to the GUI thread."""

    done = Signal(object)


class ChartStore(QObject):
    changed = Signal()      # the list must be rebuilt: charts were added, removed or renamed, or the sort changed
    updated = Signal(str)   # a check result arrived for this file stem

    def __init__(self, charts_dir, worker_timeout=WORKER_TIMEOUT, parent=None):
        super().__init__(parent)
        self.dir = Path(charts_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir = self.dir / CACHE_DIR
        self.cache_dir.mkdir(exist_ok=True)
        self.draft_path = self.cache_dir / "draft.json"
        self.draft = draft.load(self.draft_path)
        self.worker_timeout = worker_timeout
        self.entries = {}
        self.sort_key = SORT_TIME            # the list starts with the newest chart
        self.sort_descending = True
        self._pending = set()      # stems with a check in flight
        self._waiters = {}         # stem -> callbacks for the next result
        self._bridges = set()
        self._slots = threading.BoundedSemaphore(MAX_PARALLEL)
        self._rescan = QTimer(self)
        self._rescan.setSingleShot(True)
        self._rescan.setInterval(300)   # a save touches several files: react once
        self._rescan.timeout.connect(self.scan)
        self._watcher = QFileSystemWatcher(self)
        # The folder watcher reports charts being added, removed or renamed. A
        # file edited in place outside the app is only noticed on the next scan
        # (returning to the list, or saving a chart).
        self._watcher.directoryChanged.connect(lambda _path: self._rescan.start())
        self._watcher.addPath(str(self.dir))

    # -- what exists ----------------------------------------------------------

    def sorted_entries(self):
        """The charts in the order the list shows them (see set_sort).

        Charts that are equal in that order keep the file-name order, A to Z,
        whichever way the list goes: the sorts below are stable on a list that
        starts out in that order.
        """
        entries = sorted(self.entries.values(), key=lambda e: _natural_key(e.stem))
        if self.sort_key == SORT_NAME:
            # what the card shows: the chart's title, or the file name when it has none
            entries.sort(key=lambda e: _natural_key(e.display_title), reverse=self.sort_descending)
        else:
            entries.sort(key=lambda e: e.mtime, reverse=self.sort_descending)
        return entries

    def set_sort(self, key, descending):
        """Sort the list by "time" (when the file last changed) or by "name".
        Lasts for as long as the window is open."""
        if key not in (SORT_TIME, SORT_NAME):
            raise ValueError(f"cannot sort by {key!r}")
        if (key, descending) == (self.sort_key, self.sort_descending):
            return
        self.sort_key, self.sort_descending = key, descending
        self.changed.emit()

    def stop_watching(self):
        """Forget the folder, so no check can be started from here on. For a
        store that is about to go away, or whose folder is about to be removed."""
        for path in self._watcher.directories():
            self._watcher.removePath(path)
        self._rescan.stop()

    def scan(self):
        """List the folder and (re)check the charts whose files changed."""
        found = {}
        try:
            paths = list(self.dir.iterdir())
        except OSError:
            paths = []
        for path in paths:
            self._drop_stale_temp(path)
        for path in paths:
            lower = path.name.lower()
            if not (lower.startswith(PREFIX) and lower.endswith(SUFFIX)):
                continue
            if not path.is_file():
                continue
            try:
                st = path.stat()
            except OSError:
                continue
            entry = self.entries.get(path.stem)
            if entry is None or entry.path != path:
                entry = ChartEntry(path=path)
            if entry.checked and entry.version != (st.st_mtime, st.st_size):
                self._clear(entry)   # the file changed: what we knew is stale
            entry.mtime, entry.size = st.st_mtime, st.st_size
            if not entry.checked:
                cached = self._read_cache(path.stem)
                if (cached and cached.get("cache") == CACHE_VERSION
                        and (cached.get("mtime"), cached.get("size")) == entry.version):
                    self._apply(entry, cached)
                    entry.checked = True
            found[path.stem] = entry
        self.entries = found
        self._prune_cache(set(found))
        self.changed.emit()
        for stem, entry in found.items():
            if not entry.checked:
                self.check(stem)

    @staticmethod
    def _drop_stale_temp(path):
        """Remove the temp file of a save that was cut off before it could
        rename its file (each save writes through one of its own). One that is
        an hour old belongs to no save that is still running."""
        lower = path.name.lower()
        if not (lower.startswith(PREFIX) and ".py." in lower and lower.endswith(".tmp")):
            return
        try:
            if time.time() - path.stat().st_mtime > TEMP_AGE:
                path.unlink()
        except OSError:
            pass

    def check(self, stem, on_done=None):
        """(Re)check a chart; on_done(entry_or_None) runs later on the GUI thread."""
        entry = self.entries.get(stem)
        if entry is None:
            if on_done is not None:
                on_done(None)
            return
        if on_done is not None:
            self._waiters.setdefault(stem, []).append(on_done)
        if stem in self._pending:
            return
        self._pending.add(stem)
        # Capture the file's identity NOW. The entry is updated in place by
        # scan(), so reading it after the worker returned would tag an old
        # answer with the new file's identity.
        version = entry.version
        chart, png = entry.path, self.cache_dir / f"{stem}.png"
        self._spawn(
            lambda: run_worker(["check", str(chart), "--png", str(png)], self.worker_timeout)
            | {"mtime": version[0], "size": version[1], "cache": CACHE_VERSION},
            lambda result: self._on_result(stem, result),
        )

    # -- files ----------------------------------------------------------------

    def source_path(self, stem):
        return self.dir / f"{stem}{SUFFIX}"

    def save_source(self, stem, code):
        """Write a chart file (atomically, UTF-8) and return its path.

        Raises OSError when the file cannot be written (open in an editor,
        locked by Excel, OneDrive or antivirus); the caller tells the user.
        """
        path = self.source_path(stem)
        # A temp file of its own for each save: the wizard and an import, or two
        # imports, can write at the same time, and must not write through one name.
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            tmp.write_text(code, encoding="utf-8", newline="\n")
            os.replace(tmp, path)
        except OSError:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise
        return path

    def read_source(self, stem):
        try:
            return self.source_path(stem).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def delete(self, stem):
        entry = self.entries.pop(stem, None)
        if entry is None:
            return
        for path in self._cache_files(stem) + [entry.path, entry.csv_path]:
            try:
                path.unlink()
            except OSError:
                pass
        self.changed.emit()

    def save_draft(self, value):
        self.draft = value
        draft.save(self.draft_path, value)

    def clear_draft(self):
        self.draft = draft.Draft()
        draft.clear(self.draft_path)

    # -- charts kept in an Excel file -----------------------------------------

    def import_workbook(self, path, on_done):
        """Read cell Q10 of every sheet of an Excel file and write each as a
        chart file named after its sheet (timingchart_<sheet name>.py).

        A chart with that name is replaced, without asking: the workbook is
        the newer version, which is what the import is for. A chart is never
        touched unless a sheet is named after it. The result says, sheet by
        sheet, what came in, what it replaced and what did not work. The file
        is read on a background thread; on_done(result) runs on the GUI
        thread, after the folder has been scanned so that the new charts are
        being checked.
        """
        def done(result):
            try:
                if result.get("ok"):
                    self.scan()
            except Exception:             # never let a background error vanish
                traceback.print_exc()
            finally:
                # whatever went on above, the list must hear that the import is over
                on_done(result)

        self._spawn(lambda: self._import_sheets(path), done)

    def _import_sheets(self, path):
        """The import itself. Runs on a background thread: it touches files,
        never the entries."""
        try:
            sheets, problems = excel_import.read_workbook(path)
        except OSError as exc:
            return {"ok": False, "kind": "excel", "reason": "file", "error": exc.strerror or str(exc)}
        except excel_import.NotExcel as exc:
            return {"ok": False, "kind": "excel", "reason": exc.reason, "error": str(exc)}
        except ImportError as exc:         # the Excel reader is part of the program: a broken installation
            return {"ok": False, "kind": "excel", "reason": "library", "error": str(exc)}
        report = {"ok": True, "imported": [], "new": 0, "replaced": 0, "skipped": [], "failed": []}
        claimed = {}       # file stem, as Windows compares it -> the sheet it belongs to
        for sheet in sheets:
            stem = excel_import.sheet_stem(sheet.sheet)
            if not stem:
                report["skipped"].append({"sheet": sheet.sheet, "reason": "name"})
                continue
            other = claimed.get(stem.upper())    # "fan on" and "fan_on" are one file. Upper case is
            if other is not None:                # how Windows tells file names apart ("ı" from "I" too)
                # The second sheet must not replace the first, and a made-up name
                # of its own could land on a chart that has nothing to do with it.
                report["skipped"].append({"sheet": sheet.sheet, "reason": "same_name", "other": other})
                continue
            claimed[stem.upper()] = sheet.sheet
            replaced = self.source_path(stem).exists()
            try:
                self.save_source(stem, sheet.code)
            except OSError as exc:             # locked by an editor: the others still go in
                report["failed"].append({"sheet": sheet.sheet, "error": exc.strerror or str(exc), "when": "save"})
                continue
            report["imported"].append({"sheet": sheet.sheet, "stem": stem, "replaced": replaced})
            report["replaced" if replaced else "new"] += 1
        for problem in problems:
            report["failed"].append({"sheet": problem.sheet, "error": problem.error, "when": "read"})
        return report

    # -- worker jobs ----------------------------------------------------------

    def save_csv(self, stem, on_done):
        entry = self.entries.get(stem)
        if entry is None or not entry.ok:
            on_done({"ok": False, "kind": "unavailable", "error": ""})
            return
        out = entry.csv_path
        self._spawn(
            lambda: run_worker(["csv", str(entry.path), str(out)], self.worker_timeout),
            on_done,
        )

    def export_png(self, stem, out, on_done):
        entry = self.entries.get(stem)
        if entry is None or not entry.ok:
            on_done({"ok": False, "kind": "unavailable", "error": ""})
            return
        self._spawn(
            lambda: run_worker(["png", str(entry.path), str(out), "--dpi", "200"],
                               self.worker_timeout),
            on_done,
        )

    def _on_result(self, stem, result):
        self._pending.discard(stem)
        entry = self.entries.get(stem)
        if entry is None:
            # the chart is gone; a picture the worker may just have written is too
            self._forget_cache(stem)
            for callback in self._waiters.pop(stem, []):
                callback(None)
        elif entry.version == (result.get("mtime"), result.get("size")):
            self._apply(entry, result)
            entry.checked = True
            if not entry.ok:
                # A picture of an earlier, good version is not shown any more: do not keep it either.
                self._forget_picture(stem)
            if entry.ok or entry.kind == "invalid":
                self._write_cache(stem, result)   # both are stable; timeouts and crashes are not
            for callback in self._waiters.pop(stem, []):
                callback(entry)
        else:
            # The file changed while it was being checked, so this answer
            # describes content that no longer exists. Throw it away and ask
            # again; whoever is waiting keeps waiting for the fresh answer.
            self.updated.emit(stem)
            self.check(stem)
            return
        self.updated.emit(stem)

    @staticmethod
    def _apply(entry, result):
        entry.ok = bool(result.get("ok"))
        entry.title = str(result.get("title") or "")
        entry.signals = int(result.get("signals") or 0)
        entry.span = str(result.get("span") or "")
        picture = entry.path.parent / CACHE_DIR / result["png"] if result.get("png") else None
        entry.png = picture if picture is not None and picture.exists() else None
        if not entry.ok:
            entry.error = str(result.get("error") or "")
            entry.kind = str(result.get("kind") or "invalid")

    @staticmethod
    def _clear(entry):
        fresh = ChartEntry(path=entry.path)
        for name in fresh.__dataclass_fields__:
            setattr(entry, name, getattr(fresh, name))

    # -- the cache folder -----------------------------------------------------

    def _cache_files(self, stem):
        return [self.cache_dir / f"{stem}.json", self.cache_dir / f"{stem}.png"]

    def _forget_picture(self, stem):
        try:
            (self.cache_dir / f"{stem}.png").unlink()
        except OSError:
            pass

    def _forget_cache(self, stem):
        for path in self._cache_files(stem):
            try:
                path.unlink()
            except OSError:
                pass

    def _prune_cache(self, live_stems):
        """Drop cached results of charts that are no longer in the folder.

        Leaves the draft alone, and anything still being written (the worker
        writes "<name>.tmp.png" first and renames it when it is complete).
        """
        live = {f"{stem}{ext}" for stem in live_stems for ext in (".json", ".png")}
        live.add(self.draft_path.name)
        try:
            paths = list(self.cache_dir.iterdir())
        except OSError:
            return
        for path in paths:
            if not path.is_file() or path.name in live or path.suffix not in (".json", ".png"):
                continue
            if ".tmp" in path.stem:
                continue
            try:
                path.unlink()
            except OSError:
                pass

    def _cache_file(self, stem):
        return self.cache_dir / f"{stem}.json"

    def _read_cache(self, stem):
        try:
            return json.loads(self._cache_file(stem).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _write_cache(self, stem, result):
        try:
            self._cache_file(stem).write_text(
                json.dumps(result, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def _spawn(self, job, on_done):
        """Run job() on a background thread; on_done(result) runs on the GUI thread."""
        bridge = _Bridge(self)
        self._bridges.add(bridge)

        def runner():
            with self._slots:   # daemon threads: a slow worker never holds the app open at exit
                try:
                    result = job()
                except Exception as exc:   # never let a background error vanish
                    result = {"ok": False, "kind": "worker", "error": f"{type(exc).__name__}: {exc}"}
                bridge.done.emit(result)

        def finish(result):
            self._bridges.discard(bridge)
            bridge.deleteLater()
            on_done(result)

        bridge.done.connect(finish)
        threading.Thread(target=runner, daemon=True, name="chartworker").start()
