"""Sample chart files used by the tests. They are written to a temporary
folder and checked by the real worker process, exactly like a trainee's."""

import os
import time

SINE = '''"""Sine vs clock - clk: 0.04 s period. sin: analog sine, period 0.1 s."""
import math
from chartlib import Chart

def chart():
    c = Chart("Sine vs clock")
    c.clock("clk", period=0.04, until=0.1)
    c.analog("sin", fn=lambda t: math.sin(2 * math.pi * t / 0.1), t0=0, t1=0.1, dt=0.002)
    return c.build()
'''

JP = '''"""日本語タイトルの確認用チャート。"""
from chartlib import Chart

def chart():
    c = Chart("アームレストECU 起動・操作")
    c.add("スタートスイッチ", [(0, "0"), (0.82, "1"), (0.88, "0")])
    c.add("LSB", [(0, "0"), (0.86, "1"), (0.90, "0")])
    return c.build()
'''

FENCED = "```python\n" + SINE + "```\n"
WITH_PROSE = "こちらがチャートです。\n\n" + FENCED + "\nご確認ください。"

BROKEN_SYNTAX = "def chart(:\n    return None\n"
BROKEN_INVALID = '''"""A chart the builder rejects."""
from chartlib import Chart

def chart():
    c = Chart("bad clock")
    c.clock("clk", period=0, until=0.1)
    return c.build()
'''
NOT_A_CHART = 'print("this is not a chart")\n'
FOREVER = "while True:\n    pass\n"
SLOW = "import time\ntime.sleep(3)\n" + SINE   # keeps its check in flight for a few seconds

# -- charts in the form chatbot.md asks for now: one step for the whole chart --

STEPPED = '''"""A clock, a chip-select and a 4-bit DAC staircase, all on one 250 us grid."""
from chartlib import Chart

def chart():
    c = Chart("Step demo", step=0.00025, until=0.002)
    c.clock("sclk", period=0.0005)
    c.add("cs", [(0, 1), (0.00025, 0), (0.00175, 1)])
    c.digital("mosi", fn=lambda t: 0.0005 <= t < 0.001 or 0.00125 <= t < 0.0015)
    c.dac("vdac", fn=lambda t: 15 if t >= 0.0015 else (10 if t >= 0.001 else (5 if t >= 0.0005 else 0)))
    return c.build()
'''
OFF_GRID = STEPPED.replace('(0.00175, 1)', '(0.0016, 1)')          # 6.4 steps: not a whole number
TOO_FINE = '"""A chart with a million rows."""\nfrom chartlib import Chart\n\ndef chart():\n    c = Chart("Too fine", step=0.000001, until=1.0)\n    c.clock("clk", period=0.001)\n    return c.build()\n'
LETTERS = STEPPED.replace('(0.00175, 1)', '(0.00175, "x")')        # a state that is not a number


def write_chart(folder, stem, text):
    """Write timingchart_<stem>.py into the charts folder."""
    path = folder / f"timingchart_{stem}.py"
    path.write_text(text, encoding="utf-8")
    return path


LONG_AGO = time.time() - 3600     # every test chart is older than "now"


def chart_named(folder, stem, title, age):
    """A chart with a title of its own, `age` seconds older than the newest one.

    The times are set on purpose: files written one after the other in a test
    may well share a timestamp (on Windows or with a coarse file clock), and
    which of them is "newest" would then be luck.
    """
    path = write_chart(folder, stem, SINE.replace("Sine vs clock", title))
    stamp = LONG_AGO - age
    os.utime(path, (stamp, stamp))
    return path


# -- an Excel file with a chart per sheet, the code in cell Q10 -----------------

BOOK = {                       # sheet name: what its cell Q10 holds
    "sine": FENCED,            # code in a fence, as a chatbot returns it
    "ファン ON-OFF": STEPPED,   # Japanese is kept in the file name
    "empty": None,             # nothing in the cell
    "blank": "  \n ",          # nothing but whitespace
    "broken": BROKEN_SYNTAX,   # not a chart: still imported, and its check says so
}


def write_workbook(path, sheets=None, hidden=()):
    """An .xlsx with a sheet per entry of {sheet name: cell Q10} (BOOK by default)."""
    import openpyxl

    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, q10 in (BOOK if sheets is None else sheets).items():
        if q10 is not None:
            book.create_sheet(name)["Q10"] = q10
        else:
            book.create_sheet(name)
    for name in hidden:
        book[name].sheet_state = "hidden"
    book.save(path)
    return path
