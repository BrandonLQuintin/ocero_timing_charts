"""chartlib itself: the time step of a chart, states that are numbers only,
and the labels at the top and the bottom of every analog and DAC lane.

The builder used to be tested only through sample charts; the time step adds
rules of its own, so they are tested here directly.
"""

import csv
import math
import re
import time

import matplotlib

matplotlib.use("Agg")   # before chartlib: this process must never need a display

import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402

import chartlib  # noqa: E402
from chartlib import Chart, ChartError, build_figure, save_csv  # noqa: E402


@pytest.fixture(autouse=True)
def no_figures_left():
    yield
    plt.close("all")


def error_of(build):
    """The message of the ChartError that build() raises (the test fails when it does not)."""
    with pytest.raises(ChartError) as caught:
        build()
    return str(caught.value)


def ticks_of(data):
    """{signal name: y tick labels} of the chart's figure."""
    fig = build_figure(data)
    try:
        return {sig["name"]: [t.get_text() for t in ax.get_yticklabels()]
                for ax, sig in zip(fig.axes, data["signals"])}
    finally:
        plt.close(fig)


def rows_of(data, tmp_path):
    path = tmp_path / "chart.csv"
    save_csv(data, path)
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def stepped():
    """A chart the way chatbot.md asks for one: one 250 us grid for everything."""
    c = Chart("Step demo", step=0.00025, until=0.002)
    c.clock("sclk", period=0.0005)
    c.add("cs", [(0, 1), (0.00025, 0), (0.00175, 1)])
    c.digital("mosi", fn=lambda t: 0.0005 <= t < 0.001 or 0.00125 <= t < 0.0015)
    c.dac("vdac", fn=lambda t: 15 if t >= 0.0015 else (10 if t >= 0.001 else (5 if t >= 0.0005 else 0)))
    c.analog("v", fn=lambda t: 5 * t / 0.002)
    return c


# -- one time step for the whole chart -----------------------------------------


def test_every_signal_is_sampled_on_the_same_grid():
    data = stepped().build()
    grid = [round(k * 0.00025, 12) for k in range(9)]           # 0 .. 0.002 every 0.00025
    assert chartlib.time_span(data) == (0.0, 0.002)
    for sig in data["signals"]:
        pairs = sig["transitions"] if sig["kind"] == "digital" else sig["samples"]
        assert all(round(t, 12) in grid for t, _ in pairs), sig["name"]
    assert [t for t, _ in data["signals"][4]["samples"]] == grid  # analog: every step
    assert [t for t, _ in data["signals"][3]["samples"]] == grid  # dac: every step


def test_the_csv_has_one_row_per_step(tmp_path):
    rows = rows_of(stepped().build(), tmp_path)
    assert rows[0] == ["time", "sclk", "cs", "mosi", "vdac", "v"]
    assert len(rows) == 9 + 1
    assert [r[0] for r in rows[1:]] == [chartlib.format_time(k * 0.00025) for k in range(9)]
    assert rows[1] == ["0", "1", "1", "0", "0.0", "0.0"]
    assert rows[3] == ["0.0005", "1", "0", "1", "5.0", "1.25"]
    assert rows[-1] == ["0.002", "0", "1", "0", "15.0", "5.0"]


def test_the_chart_runs_from_0_to_until_even_if_no_signal_reaches_the_end(tmp_path):
    """A chart of explicit transitions only: the range it declared still counts."""
    c = Chart("Handshake", step=0.001, until=0.004)
    c.add("req", [(0, 0), (0.001, 1), (0.002, 0)])
    data = c.build()
    assert data["step"] == 0.001 and data["until"] == 0.004
    assert chartlib.time_span(data) == (0.0, 0.004)
    rows = rows_of(data, tmp_path)
    assert [r[0] for r in rows[1:]] == ["0", "0.001", "0.002", "0.003", "0.004"]
    assert [r[1] for r in rows[1:]] == ["0", "1", "0", "0", "0"]          # held to the end


@pytest.mark.parametrize("step, until, period", [(0.001, 10.0, 0.002), (0.01, 60.0, 0.02), (0.2, 3600.0, 0.4)])
def test_a_long_clock_stays_exactly_on_the_grid(tmp_path, step, until, period):
    """Clock edges used to be added half a period at a time, and the float error
    of that piled up: every drifted edge became a row of its own in the CSV."""
    c = Chart("t", step=step, until=until)
    c.clock("clk", period=period)
    data = c.build()
    edges = [t for t, _ in data["signals"][0]["transitions"]]
    assert len(edges) == 2 * round(until / period)                    # rises and falls, the start level, no edge at until
    assert all(abs(round(t / step) * step - t) <= 1e-9 * step for t in edges)   # whole steps, exactly
    rows = rows_of(data, tmp_path)
    assert len(rows) == round(until / step) + 2                         # the header, then one row per step


def test_the_clock_runs_to_the_end_of_the_chart():
    c = Chart("t", step=0.00025, until=0.001)
    c.clock("sclk", period=0.0005)
    assert [(round(t, 12), s) for t, s in c.build()["signals"][0]["transitions"]] == [
        (0.0, "1"), (0.00025, "0"), (0.0005, "1"), (0.00075, "0"),
    ]


def test_a_clock_may_end_before_the_chart_but_not_after_it():
    c = Chart("t", step=0.001, until=0.01)
    c.clock("fast", period=0.002, until=0.004)
    # It ends at its own `until` and holds its last level to the end of the chart.
    assert [(round(t, 12), s) for t, s in c.build()["signals"][0]["transitions"]] == [
        (0.0, "1"), (0.001, "0"), (0.002, "1"), (0.003, "0"),
    ]
    assert "clock 'late': until is 0.02 s, which is beyond the end (0.01 s) of the chart" in error_of(
        lambda: c.clock("late", period=0.002, until=0.02))


def test_a_clock_edge_one_step_before_the_end_is_kept_at_nanosecond_scale():
    """The 'is this the last edge?' test must not use an absolute 1 ns epsilon:
    at a 1 ns step that would be a whole step."""
    c = Chart("t", step=1e-9, until=1e-6)
    c.clock("clk", period=2e-9)
    edges = [t for t, _ in c.build()["signals"][0]["transitions"]]
    assert edges[1] == pytest.approx(1e-9) and edges[-1] == pytest.approx(999e-9)
    assert len(edges) == 1000                                              # the edge at until itself is not drawn


def test_times_must_be_whole_multiples_of_the_step():
    message = error_of(lambda: Chart("t", step=0.001, until=0.01).add("en", [(0, 0), (0.0005, 1)]))
    assert "signal 'en': time is 0.0005 s" in message
    assert "not a whole multiple of the chart's step (0.001 s)" in message and "0.5 steps" in message


def test_an_on_grid_time_is_kept_as_exactly_that_step():
    """0.1 + 0.2 is on the grid only up to float noise. Kept as it is, it would
    be a time of its own in the CSV, next to the 0.3 the sampled signals have."""
    c = Chart("t", step=0.001, until=0.01)
    c.add("en", [(0.003 + 4e-10, 1)])
    c.digital("d", fn=lambda t: t >= 0.003)
    en, d = c.build()["signals"]
    assert [t for t, _ in en["transitions"]] == [0.003]                    # the same 0.3-to-12-decimals as the samples
    assert d["transitions"][1][0] == en["transitions"][0][0]              # the sampled signal changes at that same time
    c = Chart("t", step=0.001, until=0.01)
    c.add("late", [(0.01 + 5e-10, 1)])                                     # float noise past the end
    assert [t for t, _ in c.build()["signals"][0]["transitions"]] == [0.01]


def test_times_outside_the_chart_are_rejected():
    def beyond():
        Chart("t", step=0.001, until=0.01).add("en", [(0, 0), (80, 1)])       # ms written as seconds

    def before():
        Chart("t", step=0.001, until=0.01).add("en", [(-0.001, 0), (0.001, 1)])

    assert "time is 80 s, which is beyond the end (0.01 s) of the chart" in error_of(beyond)
    assert "time is -0.001 s, which is before the start (0) of the chart" in error_of(before)


def test_a_clock_must_sit_on_the_grid():
    def clock(period=0.002, start=0, duty=50, until=None):
        return lambda: Chart("t", step=0.001, until=0.01).clock("clk", period=period, start=start,
                                                                duty=duty, until=until)

    assert "clock 'clk': period is 0.0033 s, which is not a whole multiple" in error_of(clock(period=0.0033))
    assert "clock 'clk': start is 0.0005 s, which is not a whole multiple" in error_of(clock(start=0.0005))
    assert "clock 'clk': start is 0.012 s, which is beyond the end (0.01 s) of the chart" in error_of(
        clock(start=0.012, until=0.02))
    assert "the high time (period * duty/100) is 0.0033 s" in error_of(clock(period=0.01, duty=33))
    clock(period=0.002, start=0.004)()              # fine: a clock that starts later in the chart


def test_a_period_shorter_than_the_step_is_refused_at_once():
    """It used to be accepted (0.000001 steps) and then made twenty million edges."""
    start = time.perf_counter()
    message = error_of(lambda: Chart("t", step=0.001, until=0.01).clock("clk", period=1e-10))
    assert "clock 'clk': period is 0.0000000001 s: less than one step of the chart (0.001 s)" in message
    assert time.perf_counter() - start < 1.0


def test_a_clock_that_would_need_tens_of_thousands_of_edges_is_refused_in_the_old_form_too():
    start = time.perf_counter()
    message = error_of(lambda: Chart("t").clock("clk", period=1e-9, until=10))
    assert "period 0.000000001 s is too short for the time up to 10 s" in message
    assert time.perf_counter() - start < 2.0


def test_until_must_be_a_multiple_of_the_step():
    message = error_of(lambda: Chart("t", step=0.003, until=0.01))
    assert "chart: until is 0.01 s, which is not a whole multiple of the step (0.003 s)" in message
    assert "3.333333333 steps" in message


def test_the_step_and_until_come_together():
    assert "until is needed too" in error_of(lambda: Chart("t", step=0.001))
    assert "until needs a step" in error_of(lambda: Chart("t", until=0.1))
    assert "step must be a number (got '1ms')" in error_of(lambda: Chart("t", step="1ms", until=0.1))
    assert "until is needed too" in error_of(lambda: Chart("t", step=0.001, until="10ms"))
    assert "step must be > 0" in error_of(lambda: Chart("t", step=0, until=0.1))
    assert "until must be > 0" in error_of(lambda: Chart("t", step=0.001, until=0))
    assert "clock 'clk': until is needed" in error_of(lambda: Chart("t").clock("clk", period=0.001))


@pytest.mark.parametrize("step, until", [(1.0, 1e-7), (1e-320, 1.0), (1e-300, 1e300), (1e308, 1e308), (1e-6, 1e300)])
def test_absurd_steps_and_ends_are_said_not_raised(step, until):
    """None of these may escape as a bare OverflowError or ZeroDivisionError."""
    with pytest.raises(ChartError):
        Chart("t", step=step, until=until)


def test_a_chart_longer_than_thirty_years_is_a_mistake():
    assert "chart: until must be at most 1000000000 s (got 2000000000 s)" in error_of(
        lambda: Chart("t", step=1.0, until=2e9))
    Chart("t", step=1e9, until=1e9)                                       # the limit itself is a (silly, but fine) chart


def test_until_below_one_step_is_refused():
    assert "it is 1e-07 steps. until must be a whole number of steps, at least one" in error_of(
        lambda: Chart("t", step=1.0, until=1e-7))


@pytest.mark.parametrize("builder", ["digital", "analog", "dac"])
@pytest.mark.parametrize("argument", [{"t0": 0}, {"t1": 0.005}, {"dt": 0.0005}])
def test_signals_do_not_take_a_time_grid_of_their_own(builder, argument):
    def make():
        c = Chart("t", step=0.001, until=0.01)
        getattr(c, builder)("s", fn=lambda t: t, **argument)
        c.build()

    message = error_of(make)
    assert f"{builder} 's': t0, t1 and dt are not used when the chart has a step" in message
    assert "(0 to 0.01 s), sampled every 0.001 s" in message


def advice_for(step, until):
    """The step and until that a too-many-rows error suggests."""
    message = error_of(lambda: Chart("t", step=step, until=until))
    suggested = re.search(r"for example step (\S+) s(?: with until = (\S+) s)?\.$", message)
    assert suggested, message
    return float(suggested.group(1)), float(suggested.group(2) or until)


third = 1 / 3


@pytest.mark.parametrize("step, until", [
    (1e-9, 1.0), (1e-9, 3.0), (1e-6, 2.75), (1e-7, 0.7), (1e-9, 0.123456),
    (1e-9, 0.000123456), (third / 1_000_000, third),                    # an until that is not a round number at all
])
def test_the_advice_for_too_many_rows_can_be_followed_as_it_is(step, until):
    suggested_step, suggested_until = advice_for(step, until)
    advised = Chart("t", step=suggested_step, until=suggested_until)     # usable as printed
    advised.add("en", [(0, 0), ((round(suggested_until / suggested_step) // 2) * suggested_step, 1)])
    assert chartlib.time_span(advised.build()) == (0.0, pytest.approx(suggested_until))
    assert suggested_until <= until * (1 + 1e-12)                         # never longer than asked
    assert suggested_step >= until / (chartlib.MAX_ROWS - 1) * (1 - 1e-9)  # and the smallest round one that fits


def test_a_round_until_keeps_its_end_in_the_advice_and_an_odd_one_is_shortened_a_little():
    assert advice_for(0.000001, 1.0) == (0.0001, 1.0)
    assert advice_for(0.000001, 0.123456) == (0.00001, 0.12345)
    message = error_of(lambda: Chart("t", step=0.000001, until=1.0))
    assert "gives 1,000,001 rows, and the most is 20,000" in message
    assert message.endswith("for example step 0.0001 s.")


def test_the_row_limit_is_19999_steps_and_the_old_form_has_it_too():
    at_the_cap = Chart("t", step=0.001, until=19.999)               # the most that is allowed
    at_the_cap.clock("clk", period=0.002)
    at_the_cap.build()
    assert "gives 20,001 rows" in error_of(lambda: Chart("t", step=0.001, until=20.0))
    old_style = lambda: Chart("t").analog("a", fn=lambda t: t, t1=5, dt=0.000001)   # noqa: E731
    assert "5,000,001 samples" in error_of(old_style) and "the most is 20,000" in error_of(old_style)


def test_a_period_that_is_not_a_round_number_can_be_the_step_itself():
    period = 0.0625                                   # updated 256 times per period
    step = period / 256
    c = Chart("t", step=step, until=2 * period)
    c.clock("mclk", period=period / 32)
    c.add("sync", [(k * period / 32, 1) for k in range(64)]
          + [(k * period / 32 + 4 * step, 0) for k in range(64)])
    c.analog("sine", fn=lambda t: math.sin(2 * math.pi * t / period))
    data = c.build()
    assert data["signals"][0]["transitions"][1][0] == pytest.approx(period / 64)     # first falling edge
    assert chartlib.time_span(data) == (0.0, pytest.approx(2 * period))


def test_float_noise_in_times_counts_as_on_the_grid():
    noisy = Chart("t", step=0.1, until=0.1 + 0.2)                    # until is 0.30000000000000004
    noisy.add("en", [(0, 0), (0.1 + 0.2, 1)])
    assert noisy.until == 3 * 0.1 and chartlib.format_time(noisy.until) == "0.3"   # exactly the grid point
    assert noisy.build()["signals"][0]["transitions"] == [(0.0, "0"), (3 * 0.1, "1")]
    thirds = Chart("t", step=0.003, until=0.009)                     # 0.006 / 0.003 is 1.9999999999999998
    thirds.add("en", [(0, 0), (0.006, 1)])
    assert thirds.build()["signals"][0]["transitions"] == [(0.0, "0"), (0.006, "1")]


@pytest.mark.parametrize("step, until", [
    (1 / 7e6, 14 / 7e6), (1 / 3e6, 9 / 3e6),        # not short decimals: rounding to 12 decimals is coarser than the tolerance
    (1.5e-12, 6e-12),                                # just above MIN_STEP
    (0.0625 / 256, 0.0625 / 8),                      # T/256
    (0.001, 0.01),
])
def test_every_step_is_kept_as_exactly_k_times_step_whatever_the_step_is(step, until, tmp_path):
    """Sample times, clock edges and c.add times must all be the same points, bit
    for bit, or the CSV grows rows next to them and thresholds fire a step late."""
    c = Chart("t", step=step, until=until)
    c.clock("clk", period=4 * step)
    c.digital("d", fn=lambda t: t >= 3 * step)                      # fires exactly at the third sample
    c.add("a", [(0, 0), (2 * step, 1)])
    c.analog("v", fn=lambda t: t)
    data = c.build()
    clock, digital, added, analog = data["signals"]
    grid = [k * step for k in range(round(until / step) + 1)]
    assert [t for t, _ in analog["samples"]] == grid
    assert all(t in grid for t, _ in clock["transitions"])
    assert [t for t, _ in added["transitions"]] == [0.0, 2 * step]
    assert [t for t, s in digital["transitions"] if s == "1"][0] == 3 * step
    rows = rows_of(data, tmp_path)
    assert len(rows) == len(grid) + 1                                # one row per step, no extras


def test_a_chart_may_not_have_too_many_signals():
    many = Chart("t", step=0.001, until=0.001)
    for index in range(chartlib.MAX_SIGNALS):
        many.add(f"s{index}", [(0, 0)])
    assert len(many.build()["signals"]) == chartlib.MAX_SIGNALS
    assert f"signal 'one more' is one too many: a chart has at most {chartlib.MAX_SIGNALS} signals" in error_of(
        lambda: many.add("one more", [(0, 0)]))
    lanes = [{"name": f"s{i}", "kind": "digital", "transitions": [(0, "0")]} for i in range(chartlib.MAX_SIGNALS + 1)]
    assert f"chart has {chartlib.MAX_SIGNALS + 1} signals, and the most is {chartlib.MAX_SIGNALS}" in error_of(
        lambda: chartlib.validate_chart({"title": "t", "signals": lanes}))


def test_a_hand_built_chart_dict_cannot_skip_the_rules():
    """chart() may return a literal dict. Its step and until get the same checks
    as the builder's, or saving its CSV would run for as many rows as it claims."""
    def hand_made(step, until, signals=None):
        return lambda: chartlib.validate_chart(
            {"title": "t", "step": step, "until": until,
             "signals": signals or [{"name": "a", "kind": "digital", "transitions": [(0, "0")]}]})

    assert "gives 1,000,000,001 rows, and the most is 20,000" in error_of(hand_made(1e-9, 1.0))
    assert "step must be at least 0.000000000001 s" in error_of(hand_made(1e-300, 1e300))
    assert "which is not a whole multiple of the step (0.003 s)" in error_of(hand_made(0.003, 0.01))
    assert "step and until go together" in error_of(hand_made(0.001, None))
    assert "step and until go together" in error_of(hand_made(None, 0.01))
    data = hand_made(0.001, 0.009, [{"name": "a", "kind": "digital", "transitions": [(0, 1), (0.004, True)]}])()
    assert (data["step"], data["until"]) == (0.001, 9 * 0.001)      # until as exactly nine steps
    assert data["signals"][0]["transitions"] == [(0.0, "1"), (4 * 0.001, "1")]   # 1 and True are kept the builder's way
    # ... and its times get the builder's rules too
    off_grid = hand_made(0.001, 0.009, [{"name": "a", "kind": "digital", "transitions": [(0, "0"), (0.0005, "1")]}])
    assert "digital signal 'a': time is 0.0005 s, which is not a whole multiple of the chart's step" in error_of(off_grid)
    beyond = hand_made(0.001, 0.009, [{"name": "a", "kind": "digital", "transitions": [(0, "0"), (0.05, "1")]}])
    assert "digital signal 'a': time is 0.05 s, which is beyond the end (0.009 s) of the chart" in error_of(beyond)
    bulky = hand_made(0.001, 0.009, [{"name": "a", "kind": "analog", "samples": [(0, 0)] * (chartlib.MAX_ROWS + 1)}])
    assert f"analog signal 'a': {chartlib.MAX_ROWS + 1:,} samples, and the most is {chartlib.MAX_ROWS:,}" in error_of(bulky)


def test_a_chart_may_not_have_too_many_transitions():
    """Forty signals toggling at every step of a 20,000-row chart were legal, and took 9 s to draw."""

    def dense(every):
        c = Chart("t", step=0.001, until=19.999)
        for index in range(chartlib.MAX_SIGNALS):
            c.clock(f"k{index}", period=0.002 * every)              # a clock edge every `every` steps
        return c

    sparse = dense(10).build()
    assert sum(len(s["transitions"]) for s in sparse["signals"]) == chartlib.MAX_TRANSITIONS   # the limit itself is fine
    message = error_of(lambda: dense(4).build())
    assert "chart has 200,000 transitions in its digital signals, and the most is 80,000" in message
    assert "Use a larger step, longer clock periods or fewer signals" in message

    hand_made = {"title": "t", "signals": [
        {"name": "busy", "kind": "digital",
         "transitions": [(k * 0.001, "01"[k % 2]) for k in range(chartlib.MAX_TRANSITIONS + 2)]}]}
    assert f"chart has {chartlib.MAX_TRANSITIONS + 2:,} transitions" in error_of(
        lambda: chartlib.validate_chart(hand_made))


def test_the_form_with_t0_t1_and_dt_still_works():
    """Chart files made earlier name their own grid per signal; they must keep loading."""
    c = Chart("Old style")
    c.clock("clk", period=0.04, until=0.1)
    c.analog("sin", fn=lambda t: math.sin(t), t0=0, t1=0.1, dt=0.002)
    c.digital("ready", fn=lambda t: t >= 0.05)
    c.dac("vdac", fn=lambda t: 2.5 * t, t0=0.02, t1=0.06, dt=0.01)
    data = c.build()
    assert "step" not in data and "until" not in data
    assert data["signals"][0]["transitions"] == [
        (0.0, "1"), (0.02, "0"), (0.04, "1"), (0.06, "0"), (0.08, "1"),
    ]
    assert len(data["signals"][1]["samples"]) == 51
    assert data["signals"][2]["transitions"] == [(0.0, "0"), (0.05, "1")]   # default dt 0.005 over 0..0.1
    assert [t for t, _ in data["signals"][3]["samples"]] == [0.02, 0.03, 0.04, 0.05, 0.06]
    assert chartlib.time_span(data) == (0.0, 0.1)


def test_an_old_style_clock_without_a_step_takes_its_until_as_before():
    c = Chart("Old style")
    c.clock("clk", 0.04, 0.1)                                            # positional, as old files call it
    c.clock("gated", period=0.01, until=0.05, start=0.02, duty=30)
    assert [(round(t, 10), s) for t, s in c.build()["signals"][1]["transitions"]] == [
        (0.02, "1"), (0.023, "0"), (0.03, "1"), (0.033, "0"), (0.04, "1"), (0.043, "0"),
    ]


# -- digital states are numbers: 0 or 1 -----------------------------------------


def test_states_are_0_and_1_however_the_number_is_spelled():
    c = Chart("t", step=0.001, until=0.01)
    c.add("en", [(0, 0), (0.001, 1), (0.002, True), (0.003, False), (0.004, "1"), (0.005, "0"), (0.006, 1.0)])
    assert c.build()["signals"][0]["transitions"] == [
        (0.0, "0"), (0.001, "1"), (0.003, "0"), (0.004, "1"), (0.005, "0"), (0.006, "1"),
    ]


@pytest.mark.parametrize("state", ["x", "z", "X", "yes", None])
def test_anything_that_is_not_a_number_is_not_a_state(state):
    assert error_of(lambda: Chart("t").add("en", [(0, 0), (0.001, state)])) == (
        f"signal 'en': state {state!r} is not a number: digital signals are 0 or 1"
    )


@pytest.mark.parametrize("state", [2, 0.5, -1, 1.5, float("nan")])
def test_a_number_that_is_not_0_or_1_is_not_a_state(state):
    assert error_of(lambda: Chart("t").add("en", [(0, 0), (0.001, state)])) == (
        f"signal 'en': state {state!r} is not 0 or 1: digital signals are 0 or 1"
    )


def test_a_chart_dict_with_a_letter_state_is_rejected_too():
    with pytest.raises(ChartError) as caught:
        chartlib.validate_chart({"title": "t", "signals": [
            {"name": "en", "kind": "digital", "transitions": [(0, "0"), (0.001, "x")]}]})
    assert "state 'x' is not a number" in str(caught.value)


def test_a_digital_function_returns_0_or_1():
    def digital(value):
        c = Chart("t", step=0.001, until=0.002)
        c.digital("d", fn=lambda t: value)
        return c.build

    assert digital(True)()["signals"][0]["transitions"] == [(0.0, "1")]
    assert digital(0)()["signals"][0]["transitions"] == [(0.0, "0")]
    assert "fn must return True or False (or 0/1) (got 2 at t=0)" in error_of(lambda: digital(2))


def test_every_cell_of_the_csv_is_a_number(tmp_path):
    rows = rows_of(stepped().build(), tmp_path)
    assert {cell for row in rows[1:] for cell in row[1:4]} <= {"0", "1"}          # digital: 0 or 1
    assert all(re.fullmatch(r"-?\d+\.\d{1,6}", cell) for row in rows[1:] for cell in row[4:6])  # analog: 6 decimals
    assert all(re.fullmatch(r"-?\d+(\.\d+)?", cell) for row in rows[1:] for cell in row[:1])


# -- the top and the bottom value of every analog and DAC lane -------------------


def test_analog_and_dac_lanes_are_labelled_with_their_lowest_and_highest_value():
    c = Chart("t", step=0.0005, until=0.001)
    c.dac("code", fn=lambda t: 4095 if t >= 0.0005 else 0)
    c.analog("sine", fn=lambda t: math.sin(math.pi * t / 0.001))
    c.analog("volt", fn=lambda t: 2.5)
    c.digital("bit", fn=lambda t: t >= 0.0005)
    assert ticks_of(c.build()) == {
        "code": ["0", "4095"], "sine": ["0", "1"], "volt": ["2.5"], "bit": ["0", "1"],
    }


def test_labels_show_the_real_ends_of_the_signal_not_rounded_ones():
    c = Chart("t", step=0.002, until=0.1)
    c.analog("wobbly", fn=lambda t: 80.15 + 4014.85 * math.sin(math.pi * t / 0.1) ** 2)
    assert ticks_of(c.build())["wobbly"] == ["80.15", "4095"]


def test_labels_have_at_most_six_significant_digits():
    c = Chart("t", step=0.001, until=0.001)
    c.analog("v", fn=lambda t: 1234.56789 * t / 0.001)
    assert ticks_of(c.build())["v"] == ["0", "1234.57"]


def test_ends_that_read_the_same_at_six_digits_get_more_digits():
    c = Chart("t", step=0.001, until=0.001)
    c.analog("close", fn=lambda t: 1234567 + 4 * t / 0.001)
    assert ticks_of(c.build())["close"] == ["1234567", "1234571"]


@pytest.mark.parametrize("samples, expected", [
    ([(0.0, -1.0), (1.0, 1.2246467991473532e-16)], ["-1", "0"]),     # sin(pi) as the top value
    ([(0.0, -1.2246467991473532e-16), (1.0, 1.0)], ["0", "1"]),      # sin(pi) as the bottom value
    ([(0.0, -3.0), (1.0, 3.0)], ["-3", "3"]),
])
def test_float_noise_around_zero_is_zero_on_the_axis(samples, expected):
    data = {"title": "t", "signals": [{"name": "v", "kind": "analog", "samples": samples}]}
    assert ticks_of(data) == {"v": expected}


def test_a_flat_lane_has_one_label_and_its_line_is_not_glued_to_an_edge():
    flat = Chart("t", step=0.001, until=0.002)
    flat.analog("v", fn=lambda t: 3.0)
    fig = build_figure(flat.build())
    ax = fig.axes[0]
    low, high = ax.get_ylim()
    labels = [t.get_text() for t in ax.get_yticklabels()]
    plt.close(fig)
    assert labels == ["3"]
    assert low < 3.0 < high
    assert (3.0 - low) / (high - low) < 0.5        # below the middle, away from the signal's name


def test_extreme_values_are_drawn_inside_the_lane():
    ramp = Chart("t", step=0.001, until=0.002)
    ramp.dac("code", fn=lambda t: 4095 * t / 0.002)
    fig = build_figure(ramp.build())
    low, high = fig.axes[0].get_ylim()
    plt.close(fig)
    assert low < 0 and high > 4095


def test_a_chart_at_the_limits_is_drawn_quickly(tmp_path):
    """The GUI gives the worker 20 s for a chart. Two clocks at the row cap used
    to take longer than that to draw: every level was a plot call of its own."""
    c = Chart("t", step=0.001, until=19.999)                           # 20,000 rows
    c.clock("a", period=0.002)
    c.clock("b", period=0.004)
    data = c.build()
    start = time.perf_counter()
    fig = build_figure(data)
    assert all(len(ax.lines) == 1 for ax in fig.axes)       # one line per signal, not one per level
    assert sum(len(s["transitions"]) for s in data["signals"]) > 15000
    fig.savefig(tmp_path / "limits.png", dpi=150)
    plt.close(fig)
    assert time.perf_counter() - start < 8.0
