from gui import paste_import as pi

CODE = (
    '"""Sine vs clock - clk: 0.04 s period. sin: analog sine, period 0.1 s."""\n'
    "import math\n"
    "from chartlib import Chart\n"
    "\n"
    "def chart():\n"
    '    c = Chart("Sine vs clock")\n'
    "    c.clock(\"clk\", period=0.04, until=0.1)\n"
    "    return c.build()\n"
)


def test_bare_code_is_returned_unchanged():
    assert pi.extract_code(CODE) == CODE


def test_one_fenced_block():
    assert pi.extract_code(f"```python\n{CODE}```") == CODE


def test_chatbot_prose_around_the_block_is_removed():
    text = f"こちらがチャートです。\n\n```python\n{CODE}```\n\nご確認ください。"
    assert pi.extract_code(text) == CODE


def test_copilot_style_fence_with_a_space():
    assert pi.extract_code(f"``` python\n{CODE}```") == CODE


def test_tilde_fences():
    assert pi.extract_code(f"~~~python\n{CODE}~~~") == CODE


def test_the_block_that_defines_chart_wins_over_earlier_blocks():
    text = f"例：\n```python\nprint('hello')\n```\n本体：\n```python\n{CODE}```"
    assert pi.extract_code(text) == CODE


def test_unclosed_fence_partial_copy_keeps_the_code():
    assert pi.extract_code(f"```python\n{CODE}") == CODE


def test_copy_that_lost_the_opening_fence():
    assert pi.extract_code(CODE + "```\n") == CODE


def test_output_is_clean_and_ends_with_one_newline():
    assert pi.extract_code(f"\n\n{CODE}```\n\n\n") == CODE


def test_invisible_characters_are_removed():
    broken = 'def\u00a0chart():\n    c\u200b = 1\n'   # non-breaking space, zero-width space
    assert pi.extract_code(broken) == "def chart():\n    c = 1\n"


def test_crlf_and_bom_are_normalised():
    text = "\ufeff" + CODE.replace("\n", "\r\n")
    assert pi.extract_code(text) == CODE


def test_text_without_a_chart_function_is_rejected():
    assert pi.extract_code("ここにコードを貼り付けます") is None
    assert pi.extract_code("```python\nprint('hi')\n```") is None
    assert pi.extract_code("") is None
    assert pi.extract_code(None) is None


def test_chart_def_with_odd_spacing_is_still_found():
    assert pi.extract_code("def chart () :\n    pass\n") == "def chart () :\n    pass\n"


# -- file names ---------------------------------------------------------------


def test_name_becomes_a_safe_file_stem():
    assert pi.make_stem("Armrest ECU") == "timingchart_armrest_ecu"
    assert pi.make_stem("fan-on/v2") == "timingchart_fan_on_v2"
    assert pi.make_stem("  a__b  ") == "timingchart_a_b"


def test_full_width_letters_and_digits_become_half_width():
    assert pi.make_stem("ＦＡＮ－ＯＮ２") == "timingchart_fan_on2"


def test_japanese_only_name_falls_back_to_a_timestamp():
    assert pi.make_stem("アームレスト", now=__import__("datetime").datetime(2026, 1, 2, 3, 4, 5)) \
        == "timingchart_20260102_030405"


def test_blank_name_falls_back_to_a_timestamp():
    from datetime import datetime
    assert pi.make_stem("", now=datetime(2026, 1, 2, 3, 4, 5)) == "timingchart_20260102_030405"


def test_long_names_are_cut():
    assert len(pi.make_stem("x" * 200)) == len("timingchart_") + 40


def test_file_name_preview():
    assert pi.file_name_text("My Chart") == "timingchart_my_chart.py"
    assert pi.file_name_text("") == "timingchart_（日付と時刻）.py"
    assert pi.file_name_text("アームレスト") == "timingchart_（日付と時刻）.py"
