"""Sample chart files used by the tests. They are written to a temporary
folder and checked by the real worker process, exactly like a trainee's."""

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


def write_chart(folder, stem, text):
    """Write timingchart_<stem>.py into the charts folder."""
    path = folder / f"timingchart_{stem}.py"
    path.write_text(text, encoding="utf-8")
    return path
