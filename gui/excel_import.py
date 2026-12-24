"""gui/excel_import.py: read charts out of an Excel workbook.

Some trainees keep their charts in one Excel file: a sheet per chart, with the
chart's code in cell Q10. This reads every sheet's Q10 and hands back what it
finds; gui/store.py writes the chart files. Pure functions with no Qt, like
paste_import.py.

Only .xlsx and .xlsm files can be read (Excel 2007 and later). An older .xls
file, or one with a password, is refused with a message that says so.
"""

from __future__ import annotations

import errno
import os
import re
import unicodedata
import warnings
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .paste_import import PREFIX, clean_text, extract_code

CELL = "Q10"
_NAME_MAX = 60       # Excel limits a sheet name to 31 characters, so this only cuts names from other programs
# Excel keeps these out of sheet names itself; another program writing an .xlsx may not.
# The zero-width characters are ones chat windows and macros leave in copied text.
_UNSAFE = re.compile(r'[<>:"/\\|?*\[\]\x00-\x1f\u200b\u200c\u200d\u2060\ufeff]')


@dataclass
class SheetChart:
    sheet: str    # the sheet's name, as Excel shows it
    code: str     # what its cell holds, ready for a chart file


@dataclass
class SheetProblem:
    """A sheet that could not be read. The others of its workbook are not
    held up by it."""
    sheet: str
    error: str


class NotExcel(Exception):
    """The file is not a workbook this program can read. The message is for
    the user; `reason` tells the GUI which Japanese sentence to show:
    "not_xlsx" (an old .xls file, a password-protected file, something that is
    not a zip at all, a file cut off), "not_workbook" (a zip that is not an
    Excel workbook, such as a Word file called .xlsx) or "unreadable" (an
    .xlsx that is damaged)."""

    def __init__(self, message, reason="unreadable"):
        super().__init__(message)
        self.reason = reason


def sheet_stem(name):
    """The file stem for a sheet: timingchart_<sheet name>.

    A space becomes _, full-width letters and digits become half-width, and
    letters become lower-case, like the wizard's name field. Unlike that
    field, Japanese is kept: the sheet was named on purpose, and the trainee
    should recognise the chart by it. A sheet already called "chart.py" does
    not get a second ending. "" when nothing usable is left.
    """
    text = _UNSAFE.sub("_", unicodedata.normalize("NFKC", name or ""))
    text = re.sub(r"\s+", "_", text).strip("._")     # Windows wants neither at the end of a name
    text = re.sub(r"_{2,}", "_", text).lower()
    while text.endswith(".py"):
        text = text[:-3]
    text = text[:_NAME_MAX].rstrip("._")
    return PREFIX + text if text else ""


def chart_code(text):
    """A cell's content as it goes into a chart file. Chatbot prose and code
    fences are removed when there are any; anything else is kept as it is, and
    the check of the chart says whether it is code."""
    text = clean_text(text)
    return extract_code(text) or text.strip() + "\n"


def _look_inside(path):
    """Say what kind of file this is before a library is trusted with it.
    Raises OSError for a file that cannot be opened (that is what it is), and
    NotExcel for what is plainly not a workbook."""
    with open(path, "rb") as handle:          # zipfile.is_zipfile(path) would swallow the OSError
        if not zipfile.is_zipfile(handle):
            raise NotExcel("not an .xlsx file", reason="not_xlsx")
    try:
        with zipfile.ZipFile(path) as archive:
            if "xl/workbook.xml" not in archive.namelist():
                raise NotExcel("no xl/workbook.xml inside: not an Excel workbook", reason="not_workbook")
    except zipfile.BadZipFile as exc:
        raise NotExcel(f"a damaged archive ({exc})") from exc


def read_workbook(path, cell=CELL):
    """Every sheet of the workbook whose `cell` has text in it, in the
    workbook's order (hidden sheets too), and the sheets that could not be
    read. Only text counts: a number, a date, an Excel error value or a
    formula without a cached result is not a chart.

    Raises NotExcel for a file that is not an .xlsx workbook, and OSError for
    one that cannot be opened.
    """
    import openpyxl   # not at the top: nothing needs it until a workbook is imported

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(path))
    _look_inside(path)
    try:
        with warnings.catch_warnings():
            # "Workbook contains no default style" and the like are for whoever
            # made the file; in the exe stderr is gui_error.log, and they would
            # look like errors there.
            warnings.filterwarnings("ignore", category=UserWarning, module=r"openpyxl\..*")
            workbook = openpyxl.load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except Exception as exc:
        raise NotExcel(f"{type(exc).__name__}: {exc}") from exc
    try:
        return _read_sheets(workbook, cell)
    finally:
        workbook.close()


def _read_sheets(workbook, cell):
    """The charts and the problems of a workbook that is open (for reading only)."""
    charts, problems = [], []
    for sheet in workbook.worksheets:
        try:
            found = sheet[cell]
            if found.data_type == "e":               # #DIV/0! and such: an error, not content
                continue
            code = chart_code(found.value) if isinstance(found.value, str) else ""
            if code.strip():
                charts.append(SheetChart(sheet.title, code))
        except Exception as exc:                     # one sheet that openpyxl cannot read is not the whole file
            problems.append(SheetProblem(sheet.title, f"{type(exc).__name__}: {exc}"))
    return charts, problems


def read_cell_charts(path, cell=CELL):
    """The charts of read_workbook(), on their own (for when a caller has no
    use for the sheets that could not be read)."""
    return read_workbook(path, cell)[0]
