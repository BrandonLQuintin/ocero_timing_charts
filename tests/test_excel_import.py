"""Reading charts out of an Excel workbook: cell Q10 of every sheet.

The workbooks are made with openpyxl, the same library that reads them, in
the shape the feature is for: a sheet per chart, the code in Q10.
"""

import os
import re
import sys
import zipfile

import openpyxl
import pytest

from chart_samples import BROKEN_SYNTAX, SINE, STEPPED, write_workbook
from gui import excel_import
from gui.excel_import import CELL, NotExcel, chart_code, read_cell_charts, read_workbook, sheet_stem


# -- the file name of a sheet ----------------------------------------------------


@pytest.mark.parametrize("sheet, stem", [
    ("Fan ON/OFF", "timingchart_fan_on_off"),
    ("sine", "timingchart_sine"),
    ("  CLK  ", "timingchart_clk"),                 # not what Excel would store, but harmless
    ("ＦＡＮ－ＯＮ２", "timingchart_fan-on2"),        # full-width, as typed on a Japanese keyboard
    ("アームレストECU", "timingchart_アームレストecu"),
    ("a  b", "timingchart_a_b"),
    ("...dots...", "timingchart_dots"),
    ("chart.py", "timingchart_chart"),             # the file adds the ending itself
    ("chart.py.py", "timingchart_chart"),         # however many endings the sheet name carries
    ("a​b", "timingchart_a_b"),                      # a zero-width space in the name
    ("x" * 100, "timingchart_" + "x" * 60),         # cut, so that the path stays short enough
])
def test_sheet_name_becomes_a_file_stem(sheet, stem):
    assert sheet_stem(sheet) == stem


@pytest.mark.parametrize("sheet", ["", None, "   ", "___", ".", "///", "​"])
def test_a_sheet_with_nothing_usable_in_its_name_has_no_stem(sheet):
    assert sheet_stem(sheet) == ""


def test_a_sheet_name_never_becomes_something_a_folder_cannot_hold():
    for name in ("..", "../x", "CON", "nul.txt", "a:b", "x.", ".x", "a/b", "\\server"):
        stem = sheet_stem(name)
        if stem:
            assert "/" not in stem and "\\" not in stem and not stem.startswith(".")
            assert os.path.basename(stem) == stem and stem.startswith("timingchart_")
            assert stem == stem.rstrip(" .")


# -- what goes into the chart file ------------------------------------------------


def test_a_cell_holds_code_in_a_fence_prose_and_all_or_just_code():
    assert chart_code("```python\n" + SINE + "```\n") == SINE
    assert chart_code("こちらがチャートです。\n\n```python\n" + SINE + "```\n\nご確認ください。") == SINE
    assert chart_code(SINE) == SINE


def test_a_cell_with_something_else_is_kept_as_it_is():
    """The import does not judge the code: the check of the chart does, and the
    trainee gets a red card with a way forward, as for any other bad chart."""
    assert chart_code(BROKEN_SYNTAX) == BROKEN_SYNTAX
    assert chart_code("def\u00a0chart():\n    pass\n") == "def chart():\n    pass\n"   # a non-breaking space


# -- reading a workbook -------------------------------------------------------------


def sheets_of(path, cell=CELL):
    return [(chart.sheet, chart.code) for chart in read_cell_charts(path, cell)]


def test_every_sheet_with_something_in_the_cell_is_read_in_order(tmp_path):
    charts, problems = read_workbook(write_workbook(tmp_path / "book.xlsx"))
    assert problems == []
    assert [(chart.sheet, chart.code) for chart in charts] == [
        ("sine", SINE), ("ファン ON-OFF", STEPPED), ("broken", BROKEN_SYNTAX),
    ]                                                   # "empty" and "blank" have nothing in Q10


def test_hidden_sheets_count_too_however_well_hidden(tmp_path):
    path = write_workbook(tmp_path / "book.xlsx", {"a": SINE, "b": STEPPED, "c": SINE}, hidden=["b"])
    book = openpyxl.load_workbook(path)
    book["c"].sheet_state = "veryHidden"                # hidden from the Excel user as well
    book.save(path)
    assert [sheet for sheet, _ in sheets_of(path)] == ["a", "b", "c"]


def test_an_xlsm_file_is_read_like_an_xlsx(tmp_path):
    """A workbook with its macros in it: the same sheets, and the same code in Q10."""
    path = write_workbook(tmp_path / "book.xlsm", {"a": SINE})
    with zipfile.ZipFile(path) as archive:                # as Excel saves it: the macro-enabled content type, and a vba part
        kept = {name: archive.read(name) for name in archive.namelist()}
    types = kept["[Content_Types].xml"].decode("utf-8").replace(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
        "application/vnd.ms-excel.sheet.macroEnabled.main+xml")
    kept["[Content_Types].xml"] = types.encode("utf-8")
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in kept.items():
            archive.writestr(name, content)
        archive.writestr("xl/vbaProject.bin", b"not really a vba project")
    assert "macroEnabled" in zipfile.ZipFile(path).read("[Content_Types].xml").decode("utf-8")
    assert sheets_of(path) == [("a", SINE)]


def test_a_formula_is_a_chart_only_with_its_cached_text(tmp_path):
    """A trainee may have Excel put the text of another cell into Q10."""
    from xml.sax.saxutils import escape

    path = write_workbook(tmp_path / "book.xlsx", {"copied": None, "source": SINE, "plain": STEPPED})
    book = openpyxl.load_workbook(path)
    book["copied"]["Q10"] = "=source!Q10"
    book.save(path)                                    # openpyxl writes no cached result
    assert [sheet for sheet, _ in sheets_of(path)] == ["source", "plain"]

    with zipfile.ZipFile(path) as archive:             # put a cached result there, as Excel does when it saves
        kept = {name: archive.read(name) for name in archive.namelist()}
    sheet = kept["xl/worksheets/sheet1.xml"].decode("utf-8")
    cell = re.search(r'<c r="Q10"><f>source!Q10</f><v\s*/?>(</v>)?</c>', sheet)   # the formula, nothing cached
    assert cell, sheet[sheet.index("Q10") - 40:sheet.index("Q10") + 60]
    filled = '<c r="Q10" t="str"><f>source!Q10</f><v>' + escape(SINE) + "</v></c>"
    kept["xl/worksheets/sheet1.xml"] = (sheet[:cell.start()] + filled + sheet[cell.end():]).encode("utf-8")
    cached = tmp_path / "cached.xlsx"
    with zipfile.ZipFile(cached, "w") as archive:
        for name, content in kept.items():
            archive.writestr(name, content)
    assert sheets_of(cached) == [("copied", SINE), ("source", SINE), ("plain", STEPPED)]


def test_a_number_or_an_excel_error_in_the_cell_is_not_a_chart(tmp_path):
    path = write_workbook(tmp_path / "book.xlsx", {"nothing": None})
    book = openpyxl.load_workbook(path)
    book.create_sheet("numbers")["Q10"] = 42.5
    book.create_sheet("flag")["Q10"] = True
    book.create_sheet("sum")["Q10"] = "=1+1"
    book.create_sheet("error")["Q10"] = "#DIV/0!"
    book.create_sheet("invisible")["Q10"] = "\u200b\u200b"     # only zero-width spaces
    book.save(path)
    assert read_cell_charts(path) == []


def test_the_cell_can_be_another_one(tmp_path):
    path = write_workbook(tmp_path / "book.xlsx", {"a": SINE})
    book = openpyxl.load_workbook(path)
    book["a"]["B2"] = STEPPED
    book.save(path)
    assert sheets_of(path, cell="B2") == [("a", STEPPED)]


def test_a_sheet_that_cannot_be_read_is_reported_and_the_others_still_come(tmp_path):
    """One broken sheet is one broken sheet, not a whole file that will not open."""
    class Broken:
        title = "broken sheet"

        def __getitem__(self, key):
            raise AttributeError("'list' object has no attribute 'find'")

    class Fine:
        title = "fine sheet"

        def __getitem__(self, key):
            return type("Cell", (), {"value": SINE, "data_type": "s"})()

    charts, problems = excel_import._read_sheets(type("Book", (), {"worksheets": [Fine(), Broken()]})(), CELL)
    assert [(chart.sheet, chart.code) for chart in charts] == [("fine sheet", SINE)]
    assert [(problem.sheet, problem.error) for problem in problems] == [
        ("broken sheet", "AttributeError: 'list' object has no attribute 'find'"),
    ]


def test_an_old_xls_file_is_refused_with_the_reason(tmp_path):
    old = tmp_path / "book.xls"
    old.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")    # the signature of the .xls format
    with pytest.raises(NotExcel) as caught:
        read_cell_charts(old)
    assert caught.value.reason == "not_xlsx"
    cut = tmp_path / "cut.xlsx"                              # the first bytes of a zip, nothing more
    cut.write_bytes(b"PK\x03\x04" + bytes(40))
    with pytest.raises(NotExcel) as caught:
        read_cell_charts(cut)
    assert caught.value.reason == "not_xlsx"


def test_a_zip_that_is_not_a_workbook_is_told_apart_from_a_damaged_one(tmp_path):
    """A Word file called .xlsx would otherwise surface as a raw KeyError."""
    other = tmp_path / "document.xlsx"
    with zipfile.ZipFile(other, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    with pytest.raises(NotExcel) as caught:
        read_cell_charts(other)
    assert caught.value.reason == "not_workbook"

    whole = write_workbook(tmp_path / "book.xlsx")
    damaged = tmp_path / "damaged.xlsx"                    # the same archive, with one part's bytes ruined
    with zipfile.ZipFile(whole) as archive:
        kept = {name: archive.read(name) for name in archive.namelist()}
    with zipfile.ZipFile(damaged, "w") as archive:
        for name, content in kept.items():
            archive.writestr(name, b"not xml at all" if name.endswith("workbook.xml") else content)
    with pytest.raises(NotExcel) as caught:
        read_cell_charts(damaged)
    assert caught.value.reason == "unreadable" and str(caught.value)

    # a zip whose central directory is damaged fails inside zipfile, which used to escape
    raw = whole.read_bytes()
    second = raw.index(b"PK\x01\x02", raw.index(b"PK\x01\x02") + 4)   # the second entry of the directory
    ruined = tmp_path / "ruined.xlsx"
    ruined.write_bytes(raw[:second] + b"PK\x01\x03" + raw[second + 4:])
    with pytest.raises(NotExcel) as caught:
        read_cell_charts(ruined)
    assert caught.value.reason == "unreadable"


def test_a_file_that_cannot_be_opened_is_an_oserror_like_any_other(tmp_path):
    with pytest.raises(OSError):
        read_cell_charts(tmp_path / "nowhere.xlsx")
    if sys.platform == "win32":                          # chmod(0) only clears the write flag there
        pytest.skip("on Windows a read-only file can still be opened for reading")
    locked = write_workbook(tmp_path / "locked.xlsx")      # a fine workbook this process may not open
    locked.chmod(0)
    try:
        with pytest.raises(OSError):                      # not "an old .xls file"
            read_cell_charts(locked)
    finally:
        locked.chmod(0o644)


def test_a_workbook_without_a_default_style_does_not_warn(tmp_path, recwarn):
    """openpyxl warns about such files; in the exe, stderr is the error log."""
    path = write_workbook(tmp_path / "book.xlsx", {"a": SINE})
    with zipfile.ZipFile(path) as archive:
        kept = {name: archive.read(name) for name in archive.namelist()}
    plain = tmp_path / "plain.xlsx"
    with zipfile.ZipFile(plain, "w") as archive:           # the same, without its style sheet
        for name, content in kept.items():
            if name.endswith("styles.xml"):
                content = (b'<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                           b"</styleSheet>")
            archive.writestr(name, content)
    assert sheets_of(plain) == [("a", SINE)]
    assert not [warning for warning in recwarn.list
                if issubclass(warning.category, UserWarning) and "openpyxl" in str(warning.filename)]


def test_the_cell_is_the_one_the_owner_asked_for():
    """Q10 is a requirement, not a choice: changing it is the owner's decision."""
    assert (excel_import.CELL, CELL) == ("Q10", "Q10")
