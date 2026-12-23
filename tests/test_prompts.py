import csv
import re

import matplotlib

matplotlib.use("Agg")

import chartlib  # noqa: E402
import pytest  # noqa: E402
from chartlib import Chart, ChartError  # noqa: E402
from gui import paths, prompts  # noqa: E402

PROMPTS = {
    "English": paths.resource_dir() / "chatbot.md",
    "Japanese": prompts.RULES_FILE,
}
COMPLETE = ("Complete example of a correct file", "正しいファイルの完全な例")   # the heading, in either language
EXAMPLE = re.compile(r"^(?:Example|例): `(c\.\w+\([^`]*\))`", re.M)       # "Example:" / "例:"


def rules_of(path=None):
    return prompts.load_rules(path)


def sections(path):
    """{heading: text} of the sections below the line of a prompt."""
    rules = rules_of(path)
    found = {}
    for section in re.split(r"^## ", rules, flags=re.M)[1:]:
        heading, _, body = section.partition("\n")
        found[heading.strip()] = body
    return found


def api_section(path):
    """The section that documents the builder calls (whichever language its heading is in)."""
    for heading, body in sections(path).items():
        if "### Chart(" in body:
            return body
    raise AssertionError(f"no builder API section in {path.name}")


def python_blocks(text):
    return re.findall(r"```python\n(.*?)```", text, re.S)


def example_file(path, tmp_path, name):
    """The complete example of a prompt, written to a chart file."""
    blocks = [python_blocks(body) for heading, body in sections(path).items() if heading in COMPLETE]
    assert len(blocks) == 1, "a prompt has exactly one complete example"
    path_out = tmp_path / f"timingchart_{name}.py"
    path_out.write_text(blocks[0][0], encoding="utf-8")
    return path_out


def example_calls(api):
    """The c.xxx(...) lines the API section shows as examples."""
    return EXAMPLE.findall(api)


def builder_signatures(api):
    """What the prompt says the API is: its headings, and every c.<call(...)> it shows."""
    return set(re.findall(r"^### .+$", api, re.M)), set(re.findall(r"`(c\.\w+\([^`]*\))`", api))


# -- what gets pasted, and what does not ----------------------------------------


def test_rules_are_the_part_below_the_human_instructions():
    rules = rules_of()
    assert "このファイルの使い方" not in rules          # for humans: not pasted
    assert "Copilotのチャットを開きます" not in rules
    assert rules.startswith("タイミングチャート定義ファイルを生成してください")
    assert "\n---\n" not in rules


def test_rules_document_the_whole_builder_api():
    rules = rules_of()
    for builder in ("### Chart(title, step, until)", "c.clock(", "c.digital(", "c.analog(",
                    "c.dac(", "c.add("):
        assert builder in rules


def test_both_prompts_document_the_same_api():
    english, japanese = (builder_signatures(api_section(path)) for path in PROMPTS.values())
    assert english == japanese
    headings, calls = english
    assert len(headings) == 6 and len(calls) >= 5


def test_the_prompts_offer_only_what_the_library_accepts():
    """No letters for states, and no per-signal time grid: both are rejected now."""
    for name, path in PROMPTS.items():
        text = rules_of(path)
        assert "step=" in text and "until=" in text
        for gone in ('"x"', '"z"', "don't care", "high impedance", "ドントケア", "ハイインピーダンス",
                     "dt=", "t0=", "t1="):
            assert gone not in text, f"{name} prompt still mentions {gone}"


def test_the_prompts_do_not_promise_a_check_the_library_does_not_make():
    """A time inside fn is not checked (it moves to the next sample); the prompt
    used to promise that every time is rejected with an error."""
    english, japanese = (rules_of(PROMPTS[name]) for name in ("English", "Japanese"))
    assert "not checked" in english and "inside `fn`" in english.lower()
    assert "チェックされません" in japanese
    assert "A time that is not is rejected" not in english        # the old English promise
    assert "そうでない時刻は" not in japanese                         # ... and the old Japanese one


def test_the_prompts_state_the_limits_the_library_enforces():
    english, japanese = (rules_of(PROMPTS[name]) for name in ("English", "Japanese"))
    assert f"below {chartlib.MAX_ROWS}" in english                    # until / step < 20000 ...
    assert f"{chartlib.MAX_ROWS} 未満" in japanese
    assert f"At most {chartlib.MAX_SIGNALS} signals" in english       # ... and at most 40 signals
    assert f"最大 {chartlib.MAX_SIGNALS} 個" in japanese
    with pytest.raises(ChartError) as caught:                         # ... which is the real boundary:
        Chart("t", step=0.001, until=chartlib.MAX_ROWS / 1000)        # 20000 steps is one row too many
    assert "gives 20,001 rows" in str(caught.value)
    Chart("t", step=0.001, until=round((chartlib.MAX_ROWS - 1) / 1000, 3))


def test_the_prompts_tell_the_whole_rule_for_a_clock():
    """A clock's high time must be on the grid too; leaving that out made a chatbot's clock fail for no reason it was told."""
    english, japanese = (api_section(PROMPTS[name]) for name in ("English", "Japanese"))
    assert "HIGH time `period * duty / 100`" in english and "divide the half-period" in english
    assert "HIGH の長さ `period × duty/100`" in japanese and "半周期を割り切る" in japanese
    assert "Before `start`, the clock is drawn as unknown" in english
    assert "`start` より前は、クロックは不明として描画されます" in japanese


def flat_rules(name):
    """A prompt's rules with line wraps joined (a sentence may wrap anywhere)."""
    return " ".join(rules_of(PROMPTS[name]).split())


def test_the_prompts_say_what_a_clock_and_a_sampled_signal_each_do():
    """A clock is not sampled: its edges are computed. Saying it was sampled made the 'not checked' note unclear."""
    english, japanese = flat_rules("English"), flat_rules("Japanese")
    assert "`digital`, `analog` and `dac` are evaluated at 0, step" in english
    assert "the edges of a `clock` and the times given to `c.add` must be on those same points" in english
    assert "`digital`、`analog`、`dac` は 0、step" in japanese
    assert "`clock` のエッジと `c.add` に渡す時刻も同じ点になければなりません" in japanese


def test_the_prompts_say_how_to_get_under_the_row_limit():
    """'Use a larger step' alone contradicts 'never change the user's numbers'; the way out is a shorter chart."""
    english, japanese = flat_rules("English"), flat_rules("Japanese")
    assert "A larger step must still divide every time. If none does, keep the step and end the chart earlier" in english
    assert "より大きな step もすべての時刻を割り切る必要があります" in japanese
    assert "step を変えずに `until` を小さくし" in japanese


# -- the prompt and the library cannot drift apart ------------------------------


def test_the_complete_example_of_each_prompt_is_a_chart_the_library_accepts(tmp_path):
    for name, path in PROMPTS.items():
        data, error = chartlib.load_chart_file(example_file(path, tmp_path, name.lower()))
        assert error is None, f"{name} example: {error}"
        assert data["title"] == "Sine vs clock" and data["step"] == 0.002 and data["until"] == 0.1
        assert [sig["name"] for sig in data["signals"]] == ["clk", "sin"]


def chart_with(call, step, until, path):
    path.write_text("import math\nfrom chartlib import Chart\n\n\n"
                    'def chart():\n'
                    f'    c = Chart("API", step={step!r}, until={until!r})\n'
                    f"    {call}\n"
                    "    return c.build()\n", encoding="utf-8")
    data, error = chartlib.load_chart_file(path)
    assert error is None, f"{call} (step={step}): {error}"
    return data


@pytest.mark.parametrize("step, until", [(0.001, 0.1), (0.002, 0.1)])
def test_every_example_line_of_the_api_section_runs(tmp_path, step, until):
    """Each `Example:` line of the API section, both on a 1 ms grid and on the
    grid of the prompt's own complete example (2 ms): an example that only
    works on one of them teaches the chatbot a chart that is wrong on the other."""
    calls = example_calls(api_section(PROMPTS["English"]))
    assert len(calls) == 5
    for index, call in enumerate(calls):
        data = chart_with(call, step, until, tmp_path / f"timingchart_api{index}.py")
        assert len(data["signals"]) == 1


def test_the_examples_of_the_two_prompts_are_the_same_calls():
    english = example_calls(api_section(PROMPTS["English"]))
    japanese = example_calls(api_section(PROMPTS["Japanese"]))
    assert len(english) == 5 and english == japanese


def test_a_chart_written_against_the_prompt_comes_out_as_described(tmp_path):
    """One row per step, 0 to until, every cell a number, analog rounded to 6 decimals."""
    path = example_file(PROMPTS["Japanese"], tmp_path, "ja")
    data, _ = chartlib.load_chart_file(path)
    out = tmp_path / "ja.csv"
    chartlib.save_csv(data, out)
    with open(out, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert [r[0] for r in rows[1:]] == [chartlib.format_time(k * 0.002) for k in range(51)]
    assert rows[3] == ["0.004", "1", "0.24869"]                     # sin(2 pi t / 0.1) at t = 0.004, to 6 decimals
    assert all(re.fullmatch(r"-?\d+(\.\d{1,6})?", cell) for row in rows[1:] for cell in row)
    assert {cell for row in rows[1:] for cell in row[1:2]} <= {"0", "1"}   # the clock: 0 or 1


# -- the messages the GUI builds from the rules ---------------------------------


def test_text_without_marker_is_used_as_a_whole():
    assert prompts.rules_from_text("just rules\n") == "just rules\n"


def test_marker_must_be_a_line_of_its_own():
    text = "above --- not a marker\n\nrules here\n"
    assert prompts.rules_from_text(text) == text.strip() + "\n"


def test_new_chart_message_puts_the_description_first():
    message = prompts.new_chart_message("  クロックは周期 1 ms。  ", "RULES")
    assert message == "クロックは周期 1 ms。\n\nRULES\n"


def test_fix_message_has_rules_error_and_code():
    message = prompts.fix_message("CODE", "clock 'clk': period must be > 0", "RULES")
    assert message.startswith("RULES")
    assert "エラーを修正" in message
    assert "clock 'clk': period must be > 0" in message
    assert "```python\nCODE\n```" in message
    assert message.count("```") == 2


def test_change_message_has_rules_request_and_code():
    message = prompts.change_message("CODE", "周期を 1 ms にして", "RULES")
    assert message.startswith("RULES")
    assert "変更" in message and "周期を 1 ms にして" in message
    assert "```python\nCODE\n```" in message
