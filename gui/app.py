"""gui/app.py: build the window and run the app.

One window, three pages (list, wizard, preview) that switch in place. Pages
never call each other: they emit ``nav(where, payload)`` and the window routes.

smoke_test() at the bottom runs the whole program once without a person: the
release build calls it on the finished exe (gui/launch.py, --smoke-test).
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPixmap
from PySide6.QtWidgets import QApplication, QMainWindow, QSplashScreen, QStackedWidget

from . import __version__, dialogs, paths, strings as S
from .pages.list_page import ListPage
from .pages.preview_page import PreviewPage
from .pages.wizard_page import WizardPage
from .store import ChartStore, run_worker
from .theme import FONT_FAMILIES, STYLE_SHEET, light_palette


def pick_font_family(available):
    """The first family of our list that is installed on this machine."""
    for name in FONT_FAMILIES:
        if name in available:
            return name
    return ""


def create_app(argv=None):
    """The QApplication with the app's own look: Fusion, a light palette, the
    Japanese font and the style sheet. Called again by tests; idempotent."""
    app = QApplication.instance() or QApplication(list(sys.argv if argv is None else argv))
    app.setApplicationName(S.APP_NAME)
    # One look on every PC, whatever the desktop theme is. Without this, a dark
    # theme gives widgets a light default text colour (white on white boxes).
    app.setStyle("Fusion")
    app.setPalette(light_palette())
    family = pick_font_family(set(QFontDatabase.families()))
    font = QFont(family) if family else QFont()
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(STYLE_SHEET)
    return app


# Qt 6.5+ tells widgets when the desktop switches between light and dark
_COLOR_SCHEME_CHANGE = getattr(QEvent.Type, "ColorSchemeChange", None)
_THEME_EVENTS = tuple(e for e in (QEvent.Type.ApplicationPaletteChange, _COLOR_SCHEME_CHANGE)
                      if e is not None)


class MainWindow(QMainWindow):
    def __init__(self, charts_dir=None, parent=None):
        super().__init__(parent)
        self.setPalette(light_palette())
        self.setWindowTitle(S.WINDOW_TITLE)
        self.resize(1040, 760)
        self.setMinimumSize(760, 560)
        self.store = ChartStore(charts_dir or paths.data_dir() / paths.CHART_DIR_NAME)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.list_page = ListPage(self.store)
        self.wizard_page = WizardPage(self.store)
        self.preview_page = PreviewPage(self.store)
        for page in (self.list_page, self.wizard_page, self.preview_page):
            self.stack.addWidget(page)
            page.nav.connect(self.route)
        self.stack.setCurrentWidget(self.list_page)
        QTimer.singleShot(0, self.store.scan)   # first look at the folder once the window is up

    @property
    def current_page(self):
        return self.stack.currentWidget()

    def event(self, event):
        """Stay light even if the desktop switches to a dark theme while we run."""
        if event.type() in _THEME_EVENTS:
            QApplication.setPalette(light_palette())
            self.setPalette(light_palette())
        return super().event(event)

    def route(self, where, payload):
        """Go to a page. `payload` is a file stem where it applies."""
        if where == "new":
            self.wizard_page.start_new()
            page = self.wizard_page
        elif where == "resume":
            self.wizard_page.resume()
            page = self.wizard_page
        elif where in ("fix", "change"):
            self.wizard_page.start_replace(payload, where)
            page = self.wizard_page
        elif where == "preview":
            entry = self.store.entries.get(payload)
            if entry is None:
                page = self.list_page
            else:
                self.preview_page.show_chart(entry)
                page = self.preview_page
        else:   # "list"
            self.store.scan()   # also refreshes the list and its draft card
            page = self.list_page
        self.stack.setCurrentWidget(page)


def _splash():
    """A plain '起動しています…' window: the first launch can take a while."""
    pixmap = QPixmap(520, 120)
    pixmap.fill(QColor("#F4F5F7"))
    splash = QSplashScreen(pixmap)
    splash.showMessage(S.STARTING, Qt.AlignmentFlag.AlignCenter, QColor("#111827"))
    splash.show()
    QApplication.processEvents()
    return splash


def _selftest():
    """Ask the worker whether charts can be checked, while keeping the window alive.

    The first launch can take a while (matplotlib builds its font cache). The
    question is asked on a thread and events are pumped while it runs, so the
    splash screen keeps repainting instead of turning into "not responding".
    """
    outcome, done = {}, threading.Event()

    def job():
        try:
            outcome["result"] = run_worker(["selftest"], timeout=120)
        except Exception as exc:   # never let a background error vanish
            outcome["result"] = {"ok": False, "kind": "worker",
                                 "error": f"{type(exc).__name__}: {exc}"}
        finally:
            done.set()

    threading.Thread(target=job, daemon=True, name="chartworker").start()
    while not done.wait(0.02):
        QApplication.processEvents()
    return outcome["result"]


def run(charts_dir=None):
    """Start the app. Returns the exit code (1 when charts cannot be checked)."""
    app = create_app()
    splash = _splash()
    # The window itself only needs Qt. Checking charts needs matplotlib, in the
    # worker. Find out now and say so in Japanese, instead of opening a window
    # in which every chart fails with a confusing error. This also warms up
    # matplotlib (its first import builds a font cache) before the first check.
    probe = _selftest()
    if not probe.get("ok"):
        splash.close()
        detail = (probe.get("error") or "").strip()
        dialogs.warn(None, S.WORKER_TITLE,
                     S.WORKER_TEXT + (f"\n\n{S.DETAIL_LABEL}\n{detail}" if detail else ""))
        return 1
    window = MainWindow(charts_dir)
    window.show()
    splash.finish(window)
    return app.exec()


# -- the smoke test (the release build runs it on the finished exe) ------------

SMOKE_STEM = "timingchart_smoke"
IMPORTED_STEM = "timingchart_imported"   # the chart the smoke test brings in from an Excel file
# In the form chatbot.md asks for (one time step for the whole chart), so the
# smoke test exercises the builder as the trainees' charts use it.
SMOKE_CHART = '''"""The chart the smoke test checks: a clock and an analog curve on one time step."""
import math
from chartlib import Chart

def chart():
    c = Chart("Smoke test", step=0.002, until=0.1)
    c.clock("clk", period=0.04)
    c.analog("sin", fn=lambda t: math.sin(2 * math.pi * t / 0.1))
    return c.build()
'''


def smoke_test(timeout=240.0):
    """Run the whole program once without a person, and report.

    The real window, on a temporary folder with one chart in it; the worker
    (the program started again as a separate process) checks the chart; a CSV
    is saved; a chart is brought in from an Excel file. Returns a small report
    whose ``ok`` is True only if all of that worked. Events are pumped by hand
    instead of app.exec(), so it ends by itself; the first launch on a PC is
    allowed its slow start (the worker builds matplotlib's font cache then).
    """
    result = {"ok": False, "kind": "smoke", "version": __version__,
              "frozen": paths.is_frozen(), "python": sys.version.split()[0]}
    folder = Path(tempfile.mkdtemp(prefix="timingchart-smoke-"))
    window = None
    try:
        app = create_app([])
        window = MainWindow(folder)
        # The first check on a PC pays for matplotlib's font cache and (on
        # Windows) the first-load virus scan: give it the same room as the startup check.
        window.store.worker_timeout = timeout
        (folder / f"{SMOKE_STEM}.py").write_text(SMOKE_CHART, encoding="utf-8")
        window.show()

        def wait_for(condition):
            end = time.monotonic() + timeout
            while not condition():
                if time.monotonic() > end:
                    return False
                app.processEvents()
                time.sleep(0.01)
            return True

        def import_a_workbook():
            """The last leg: a chart out of an Excel file. This is the only
            part of the program that needs openpyxl, so it is the one that
            proves the copy inside the exe works. None when all went well."""
            import openpyxl   # written with the same library that reads it

            from . import excel_import

            book = openpyxl.Workbook()
            book.active.title = "imported"
            book.active[excel_import.CELL] = SMOKE_CHART
            book_path = folder / "smoke.xlsx"
            book.save(book_path)
            reports = []
            window.store.import_workbook(str(book_path), reports.append)
            if not wait_for(lambda: bool(reports)):
                return "the Excel import did not answer in time"
            if not reports[0].get("ok"):
                return f"the Excel import failed: {reports[0]}"
            imported = window.store.entries.get(IMPORTED_STEM)
            if imported is None or not wait_for(lambda: imported.checked):
                return "the chart brought in from Excel was not checked in time"
            if not imported.ok:
                return f"the chart brought in from Excel failed its check: {imported.error}"
            if not window.store.source_path(IMPORTED_STEM).exists():
                return "the chart brought in from Excel is not in the folder"
            return None

        window.store.scan()
        entry = window.store.entries.get(SMOKE_STEM)
        if entry is None:
            result["error"] = "the chart was not found in the folder"
        elif not wait_for(lambda: entry.checked):
            result["error"] = "the worker did not answer in time"
        elif not entry.ok:
            result.update(kind=entry.kind, error=entry.error)
        elif entry.png is None or not entry.png.exists():
            result["error"] = "no preview picture was written"
        else:
            saved = []
            window.store.save_csv(entry.stem, saved.append)
            if not wait_for(lambda: bool(saved)):
                result["error"] = "the CSV was not saved in time"
            elif not saved[0].get("ok"):
                result.update(kind=saved[0].get("kind"), error=saved[0].get("error"))
            elif not entry.csv_path.exists():
                result["error"] = f"the worker said the CSV was saved, but {entry.csv_path.name} is not there"
            else:
                try:
                    problem = import_a_workbook()
                except Exception as exc:   # the Excel part is broken, e.g. openpyxl missing from the exe
                    problem = f"the Excel import raised {type(exc).__name__}: {exc}"
                if problem:
                    result.update(kind="excel", error=problem)
                else:
                    result.update(ok=True, title=entry.title, signals=entry.signals, span=entry.span,
                                  png=entry.png.name, csv=entry.csv_path.name, excel=IMPORTED_STEM + ".py")
    except Exception as exc:   # never let a background error vanish
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        if window is not None:
            window.store.stop_watching()   # its folder goes away right now
            window.close()
        shutil.rmtree(folder, ignore_errors=True)
    return result
