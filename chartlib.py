"""chartlib: Chart builder, validation, rendering, and CSV export for timing charts.

Chart files in timing_charts/ describe a chart as data using the Chart class
below. charts.py imports those files, validates them with validate_chart(),
opens a preview with render_chart(), and writes wide-format CSVs
(time + one column per signal) with save_csv().

A chart made with Chart(title, step=..., until=...) has ONE time step: every
sampled signal is evaluated at 0, step, 2 × step, ... up to until, and every
time the library can see (clock period, start and high time, until, c.add times)
must be a whole multiple of step. Nothing looks inside a signal's function. That is the only form
chatbot.md documents, because it leaves the chatbot three numbers fewer to get
right per signal. The older form (each signal with its own t0, t1 and dt) is
still accepted, so that chart files made earlier keep loading -- with one
exception: their "x" and "z" states are errors now, a digital signal is 0 or 1.

Limits that keep a chart inside the GUI's time limit for checking one:
MAX_ROWS rows per chart and MAX_SIGNALS signals.

The builder API documented in chatbot.md must stay in sync with this module:
chatbot.md is the prompt users paste into their LLM, and it documents exactly
the methods below.
"""

from __future__ import annotations

import csv
import importlib.util
import logging
import math
import os

import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

ALLOWED_STATES = ("0", "1")   # digital levels, and nothing else: every cell of the CSV is a number
_ANALOG_DECIMALS = 6  # decimal places for analog values in CSV output
_EPS = 1e-9
_GRID_TOL = 1e-6      # a time counts as "on the grid" within a millionth of a step
MIN_STEP = 1e-12      # smaller steps would print as "0" (times are shown to 12 decimals)
MAX_TIME = 1e9        # seconds (31 years): beyond this a chart is a mistake, and the renderer's
                      # arithmetic overflows long before float infinity
MAX_ROWS = 20_000     # samples per signal (rows of the CSV). Measured on one machine: the
                      # busiest charts that fit are checked, drawn and exported in 1.5 to 3 s,
                      # far inside the GUI's 20 s limit for a chart even on a slow PC. At
                      # 100,000 rows the same took 8 s here and would time out there. Charts
                      # this tool is for have a few hundred rows.
MAX_SIGNALS = 40      # lanes of one chart. They are drawn one above the other, and the
                      # picture costs more per lane than per sample: 100 clock lanes at the
                      # row cap took about 11 s here. The largest chart seen has 11 lanes.
MAX_TRANSITIONS = 4 * MAX_ROWS   # edges of all digital signals together. Samples are cheap
                      # (800,000 analog samples: 1.6 s); edges are not (800,000: 8.7 s). At
                      # this limit the worst chart the limits allow takes about 1.5 s here.

# Japanese/CJK text in titles and signal names: DejaVu Sans (matplotlib's
# default) has no CJK glyphs, so we fall back per-glyph to a CJK font
# (matplotlib >= 3.6). The list covers Windows (Yu Gothic/Meiryo/MS Gothic),
# macOS (Hiragino) and Linux (Noto/IPA/Takao).
_CJK_FONTS = [
    "Yu Gothic", "Yu Gothic UI", "Meiryo", "MS Gothic",
    "Noto Sans CJK JP", "Noto Sans JP", "IPAexGothic", "IPAPGothic",
    "Hiragino Sans", "TakaoGothic",
]


def _configure_fonts():
    # NOTE: font.family must be a concrete font list, NOT the "sans-serif"
    # alias — matplotlib expands the alias to only the first available font,
    # which defeats per-glyph CJK fallback entirely. Fonts not installed on
    # this machine are pruned first, otherwise findfont logs a "not found"
    # warning for each of them on every text element.
    available = {f.name for f in fm.fontManager.ttflist}
    chain = [f for f in ["DejaVu Sans"] + _CJK_FONTS if f in available]
    plt.rcParams["font.family"] = chain or ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False  # ASCII minus sign: no tofu on CJK fonts
    # Variable-font CJK files (Noto Sans CJK JP etc.) trigger cosmetic scoring
    # chatter like "Failed to find font weight normal ... now using 100." on
    # every render. Rendering itself is unaffected, so silence that logger.
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)


class ChartError(ValueError):
    """Raised when a chart definition is invalid. Messages are user-facing."""


def _is_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # ints too large for float: not a usable time/value
        return False


def _collapse(pairs):
    """Sort by time; later entry wins at identical times; drop no-change repeats."""
    out = []
    for t, state in sorted(pairs, key=lambda p: p[0]):
        if out and out[-1][0] == t:
            out[-1] = (t, state)
        elif out and out[-1][1] == state:
            continue
        else:
            out.append((t, state))
    return out


def _show(value):
    """A number for a message: a plain decimal where that reads (0.025), in
    scientific notation where it does not (1.5e-17, 1e+300)."""
    if value == 0 or 1e-11 <= abs(value) < 1e10:
        return format_time(value)
    return f"{value:.6g}"


def _steps_of(value, step):
    """(k, on_grid): the whole number of steps nearest to value, and whether
    value is exactly one (up to float noise)."""
    ratio = value / step
    if not math.isfinite(ratio):
        return 0, False
    k = round(ratio)
    return k, abs(ratio - k) <= _GRID_TOL


def _time_base(step, until):
    """Check a chart's step and until together, and return them as the chart
    keeps them (until as exactly a whole number of steps). Used by the builder
    and by validate_chart, so a hand-built chart dict cannot skip the rules."""
    for name, value in (("step", step), ("until", until)):
        if not _is_number(value):
            raise ChartError(f"chart: {name} must be a number (got {value!r})")
    step, until = float(step), float(until)
    if step <= 0:
        raise ChartError("chart: step must be > 0")
    if until <= 0:
        raise ChartError("chart: until must be > 0")
    if step < MIN_STEP:
        raise ChartError(f"chart: step must be at least {format_time(MIN_STEP)} s")
    if until > MAX_TIME:
        raise ChartError(f"chart: until must be at most {_show(MAX_TIME)} s (got {_show(until)} s)")
    whole = until / step
    if not math.isfinite(whole) or abs(whole - round(whole)) > _GRID_TOL or round(whole) < 1:
        raise ChartError(
            f"chart: until is {_show(until)} s, which is not a whole multiple of the step "
            f"({_show(step)} s): it is {whole:.10g} steps. until must be a whole number of "
            "steps, at least one. Choose both together, or a smaller step for the chart."
        )
    # A chart with a step keeps its times as exactly k * step, never rounded to
    # decimals: for a step like 1/7e6 the rounding is coarser than the tolerance,
    # and the chart's own until then failed its own grid check.
    until = round(whole) * step
    rows = round(whole) + 1
    if rows > MAX_ROWS:
        step_advice, until_advice = _smaller_chart(until / (MAX_ROWS - 1), until)
        advice = f"for example step {_show(step_advice)} s"
        if until_advice != until:
            advice += f" with until = {_show(until_advice)} s"
        raise ChartError(
            f"chart: step {_show(step)} s up to {_show(until)} s gives {rows:,} rows, and the "
            f"most is {MAX_ROWS:,}. Use a larger step, {advice}."
        )
    return step, until


def _smaller_chart(at_least, until):
    """What to suggest when a chart has too many rows: a round step (1, 2, 2.5 or
    5 times a power of ten) that is at least `at_least`, and an `until` that is
    a whole number of those steps. When `until` is not a round number the
    suggestion has to shorten the chart a little; the returned until says by
    how much. Both are always accepted by _time_base as they are printed.
    """
    first = math.floor(math.log10(at_least))
    for exponent in range(first - 1, first + 6):
        for mantissa in (1, 2, 2.5, 5):
            step = mantissa * 10.0 ** exponent
            if step < at_least * (1 - 1e-9):
                continue
            steps = math.floor(until / step + _GRID_TOL)
            if 1 <= steps and steps + 1 <= MAX_ROWS:
                return step, steps * step
    # 10 ** (first + 1) is at least `at_least`, within the range above, and
    # gives floor(until / step) whole steps between 0 and MAX_ROWS - 1: this
    # cannot be reached.
    raise AssertionError(f"no round step fits a chart of {until!r} s in {MAX_ROWS} rows")


class Chart:
    """Builder for one timing chart. Chart files use this inside chart()."""

    def __init__(self, title, step=None, until=None, time_unit=None):
        """A chart. With `step` and `until` it has one time step for every
        signal (0, step, 2 × step, ... until); without them, each signal names
        its own t0, t1 and dt (the form used before, still accepted).

        Changing the rules here changes which charts are valid: bump
        gui/store.py's CACHE_VERSION with it (see build_figure).
        """
        if time_unit is not None:
            raise ChartError(
                "time_unit was removed; all times are in seconds now "
                "(0.001 = 1 ms, 0.000001 = 1 us)"
            )
        self.title = str(title)
        self._signals = []
        self.step = None
        self.until = None
        if step is None:
            if until is not None:
                raise ChartError("until needs a step: Chart(title, step=..., until=...)")
            return
        if not _is_number(until):
            raise ChartError(
                "chart: with a step, until is needed too, as a number of seconds: "
                f"Chart(title, step=..., until=...) (got until={until!r})"
            )
        self.step, self.until = _time_base(step, until)

    # -- builder methods (documented in chatbot.md; keep both in sync) ------

    def clock(self, name, period, until=None, start=0, duty=50):
        """Digital clock: starts HIGH at `start`; stays HIGH for period * duty/100
        and LOW for the rest of each period, up to `until` (the end of the chart,
        when the chart has a step)."""
        self._check_new_name(name)
        if until is None:
            if self.until is None:
                raise ChartError(
                    f"clock {name!r}: until is needed (or give the chart a step and an until: "
                    "Chart(title, step=..., until=...))"
                )
            until = self.until
        p = self._num_arg("clock", name, "period", period)
        u = self._num_arg("clock", name, "until", until)
        s = self._num_arg("clock", name, "start", start)
        d = self._num_arg("clock", name, "duty", duty)
        if p <= 0:
            raise ChartError(f"clock {name!r}: period must be > 0")
        if not 0 < d < 100:
            raise ChartError(f"clock {name!r}: duty must be between 0 and 100 (percent high)")
        if u - s <= _GRID_TOL * max(abs(s), abs(u)):
            raise ChartError(f"clock {name!r}: until must be greater than start")
        if self.step is not None:
            p = self._on_grid(p, f"clock {name!r}: period")
            self._in_range(s, f"clock {name!r}: start")
            self._in_range(u, f"clock {name!r}: until")
            s = self._on_grid(s, f"clock {name!r}: start", zero=True)
            u = self._on_grid(u, f"clock {name!r}: until")
            self._on_grid(p * d / 100.0, f"clock {name!r}: the high time (period * duty/100)")
        high = p * d / 100.0
        # Each edge is a whole number of periods after the start (plus the high
        # time for a falling one), not the previous edge plus a half period:
        # accumulated additions drift off the grid, and a drifted edge would be
        # a time of its own in the CSV next to the sampled signals.
        transitions = [(s, "1")]
        n = 1
        while True:
            # edge n: n = 1, 3, 5, ... fall at a whole number of periods plus the high time;
            # n = 2, 4, 6, ... rise at a whole number of periods
            edge = (s + (n // 2) * p + high) if n % 2 else (s + (n // 2) * p)
            if self.step is not None:
                edge = round(edge / self.step) * self.step   # on the grid by construction: keep it exactly there
            if edge >= u - _GRID_TOL * max(p, self.step or 0.0):   # an edge right at until is not drawn
                break
            transitions.append((edge, "0" if n % 2 else "1"))
            n += 1
            if len(transitions) > 4 * MAX_ROWS:
                raise ChartError(
                    f"clock {name!r}: period {_show(p)} s is too short for the time up to "
                    f"{_show(u)} s (that would be more than {4 * MAX_ROWS:,} edges). "
                    "Use a longer period or a shorter range."
                )
        self._signals.append({"name": str(name), "kind": "digital", "transitions": transitions})

    def digital(self, name, fn, t0=None, t1=None, dt=None):
        """Digital signal: sample fn(t) -> 0/1 (True/False) on the chart's grid;
        True -> "1", False -> "0"."""
        self._check_new_name(name)
        if not callable(fn):
            raise ChartError(f"digital {name!r}: fn must be callable")
        values = []
        for t in self._grid("digital", name, t0, t1, dt):
            try:
                v = fn(t)
            except Exception as exc:
                raise ChartError(
                    f"digital {name!r}: fn raised {type(exc).__name__} at t={t:g}: {exc}"
                ) from None
            if isinstance(v, bool):
                state = "1" if v else "0"
            elif isinstance(v, (int, float)) and v in (0, 1):
                state = "1" if v else "0"
            else:
                raise ChartError(
                    f"digital {name!r}: fn must return True or False (or 0/1)"
                    f" (got {v!r} at t={t:g})"
                )
            values.append((t, state))
        self._signals.append({"name": str(name), "kind": "digital", "transitions": values})

    def analog(self, name, fn, t0=None, t1=None, dt=None):
        """Analog signal: sample fn(t) -> number on the chart's grid; drawn as a curve."""
        samples = self._sample_number_fn("analog", name, fn, t0, t1, dt)
        self._signals.append({"name": str(name), "kind": "analog", "samples": samples})

    def dac(self, name, fn, t0=None, t1=None, dt=None):
        """DAC output: sampled like analog, but drawn as discrete steps
        (zero-order hold) since a DAC holds each code until the next one."""
        samples = self._sample_number_fn("dac", name, fn, t0, t1, dt)
        self._signals.append({"name": str(name), "kind": "dac", "samples": samples})

    def add(self, name, transitions):
        """Digital signal from (time, state) pairs; state is 0 or 1 (True and
        False count as 1 and 0)."""
        self._check_new_name(name)
        try:
            pairs = list(transitions)
        except TypeError:
            raise ChartError(
                f"signal {name!r}: transitions must be a list of (time, state) pairs"
            ) from None
        if not pairs:
            raise ChartError(f"signal {name!r}: transitions must not be empty")
        clean = []
        for item in pairs:
            if not isinstance(item, (tuple, list)) or len(item) != 2:
                raise ChartError(
                    f"signal {name!r}: transitions must be (time, state) pairs, got {item!r}"
                )
            t, state = item
            t = self._num_arg("signal", name, "time", t)
            if self.step is not None:
                self._in_range(t, f"signal {name!r}: time")
                t = self._on_grid(t, f"signal {name!r}: time", zero=True)
            clean.append((t, Chart._state(name, state)))
        self._signals.append({"name": str(name), "kind": "digital", "transitions": clean})

    # -- internals ------------------------------------------------------------

    @staticmethod
    def _state(name, state):
        """A digital level as the library keeps it: "0" or "1"."""
        if isinstance(state, bool) or (isinstance(state, (int, float)) and state in (0, 1)):
            return "1" if state else "0"
        if isinstance(state, (int, float)):
            raise ChartError(f"signal {name!r}: state {state!r} is not 0 or 1: digital signals are 0 or 1")
        if state in ALLOWED_STATES:
            return state
        raise ChartError(
            f"signal {name!r}: state {state!r} is not a number: digital signals are 0 or 1"
        )

    def _on_grid(self, value, what, zero=False):
        """A time must be a whole multiple of the chart's step. This checks it
        and returns the time as exactly that multiple.

        A time that is on the grid only up to float noise (0.1 + 0.2) must not
        stay as it is: it would become a time of its own in the CSV, next to
        the 0.3 the sampled signals have. `zero` allows the time 0 (a start,
        a first transition); period, high time and until must be at least one step.
        """
        steps = value / self.step
        if not math.isfinite(steps):
            raise ChartError(f"{what} is {_show(value)} s: too large next to a step of {_show(self.step)} s")
        nearest = round(steps)
        if abs(steps - nearest) > _GRID_TOL:
            raise ChartError(
                f"{what} is {_show(value)} s, which is not a whole multiple of the chart's "
                f"step ({_show(self.step)} s): it is {steps:.10g} steps. Use a whole number "
                "of steps, or choose a smaller step for the chart."
            )
        if nearest < 1 and not (zero and nearest == 0):
            raise ChartError(
                f"{what} is {_show(value)} s: less than one step of the chart "
                f"({_show(self.step)} s). Use at least one whole step, or a smaller step for the chart."
            )
        return nearest * self.step

    def _in_range(self, value, what):
        """No time before the start (0) or after the end of the chart. Float
        noise at either end is allowed here: _on_grid snaps it onto the grid."""
        slack = _GRID_TOL * self.step
        if value < -slack:
            raise ChartError(f"{what} is {_show(value)} s, which is before the start (0) of the chart")
        if value > self.until + slack:
            raise ChartError(
                f"{what} is {_show(value)} s, which is beyond the end ({_show(self.until)} s) of the chart"
            )

    def _grid(self, where, name, t0, t1, dt):
        """The times a sampled signal is evaluated at: the chart's when it has a
        step, the signal's own t0, t1 and dt otherwise."""
        if self.step is not None:
            if t0 is not None or t1 is not None or dt is not None:
                raise ChartError(
                    f"{where} {name!r}: t0, t1 and dt are not used when the chart has a step: "
                    f"every signal covers the whole chart (0 to {format_time(self.until)} s), "
                    f"sampled every {format_time(self.step)} s"
                )
            # exactly k * step, the same points c.add and the clocks are snapped to
            return Chart._time_grid(where, name, 0.0, self.until, self.step, exact=True)
        t0 = 0.0 if t0 is None else t0
        t1 = 0.1 if t1 is None else t1
        dt = (0.002 if where == "analog" else 0.005) if dt is None else dt
        return Chart._time_grid(where, name, t0, t1, dt)

    def _sample_number_fn(self, kind, name, fn, t0, t1, dt):
        """Sample fn(t) -> number on the grid; shared by analog/dac."""
        self._check_new_name(name)
        if not callable(fn):
            raise ChartError(f"{kind} {name!r}: fn must be callable")
        samples = []
        for t in self._grid(kind, name, t0, t1, dt):
            try:
                v = fn(t)
            except Exception as exc:
                raise ChartError(
                    f"{kind} {name!r}: fn raised {type(exc).__name__} at t={t:g}: {exc}"
                ) from None
            if not _is_number(v):
                raise ChartError(
                    f"{kind} {name!r}: fn must return a number (got {v!r} at t={t:g})"
                )
            samples.append((t, float(v)))
        return samples

    def _check_new_name(self, name):
        if not isinstance(name, str) or not name.strip():
            raise ChartError("signal name must be a non-empty string")
        if len(self._signals) >= MAX_SIGNALS:
            raise ChartError(
                f"signal {name!r} is one too many: a chart has at most {MAX_SIGNALS} signals, "
                "drawn one above the other. Show fewer signals, or split the chart."
            )
        if any(sig["name"] == name for sig in self._signals):
            raise ChartError(f"duplicate signal name: {name!r}")

    @staticmethod
    def _num_arg(where, name, arg, value):
        if not _is_number(value):
            raise ChartError(f"{where} {name!r}: {arg} must be a number (got {value!r})")
        return float(value)

    @staticmethod
    def _time_grid(where, name, t0, t1, dt, exact=False):
        """The sample times of a signal. `exact`: k * dt as it is (a chart with a
        step, whose other times are snapped to those same points); otherwise the
        older form, where each time is canonicalized to what will be printed."""
        t0 = Chart._num_arg(where, name, "t0", t0)
        t1 = Chart._num_arg(where, name, "t1", t1)
        dt = Chart._num_arg(where, name, "dt", dt)
        if dt <= 0:
            raise ChartError(f"{where} {name!r}: dt must be > 0")
        if t1 <= t0:
            raise ChartError(f"{where} {name!r}: t1 must be greater than t0")
        n = int(math.floor((t1 - t0) / dt + _EPS)) + 1
        if n > MAX_ROWS:
            # Said here, up front: sampling it anyway would only run into the
            # GUI's time limit, which says nothing about what went wrong.
            raise ChartError(
                f"{where} {name!r}: {n:,} samples from t0 to t1 with this dt, and the most is "
                f"{MAX_ROWS:,}. Use a dt of at least {_show((t1 - t0) / (MAX_ROWS - 1))} s."
            )
        if exact:
            return [i * dt for i in range(n)]
        # canonicalize so fn() sees exactly the times that will be printed
        return [_canon(t0 + i * dt) for i in range(n)]

    def build(self):
        """Validate the chart and return it as a plain data dict."""
        if not self._signals:
            raise ChartError("chart has no signals; call at least one builder method")
        signals = []
        for s in self._signals:
            if s["kind"] == "digital":
                signals.append({
                    "name": s["name"],
                    "kind": "digital",
                    "transitions": _collapse(s["transitions"]),
                })
            else:
                signals.append({"name": s["name"], "kind": s["kind"], "samples": list(s["samples"])})
        data = {"title": self.title, "signals": signals}
        if self.step is not None:
            # A chart with a step covers 0 to until, one row per step, whatever its signals cover.
            data["step"], data["until"] = self.step, self.until
        return validate_chart(data)


def validate_chart(data):
    """Check a chart dict (as returned by Chart.build()). Raises ChartError.

    In place, it completes what a hand-built dict may spell another way: the
    chart's `until` becomes exactly a whole number of steps, and digital states
    and times take the builder's form ("0" or "1", whole steps of the chart).
    """
    if not isinstance(data, dict):
        raise ChartError("chart() must return c.build() (expected a dict)")
    for key in ("title", "signals"):
        if key not in data:
            raise ChartError(f"chart is missing {key!r}")
    signals = data["signals"]
    if not isinstance(signals, list) or not signals:
        raise ChartError("chart must have at least one signal")
    if len(signals) > MAX_SIGNALS:
        raise ChartError(
            f"chart has {len(signals)} signals, and the most is {MAX_SIGNALS}. "
            "Show fewer signals, or split the chart."
        )
    edges = 0
    for sig in signals:
        if isinstance(sig, dict) and sig.get("kind") == "digital":
            edges += len(sig.get("transitions") or [])
    if edges > MAX_TRANSITIONS:
        raise ChartError(
            f"chart has {edges:,} transitions in its digital signals, and the most is "
            f"{MAX_TRANSITIONS:,}. Use a larger step, longer clock periods or fewer signals: "
            "a picture with this many edges cannot be read anyway."
        )
    step, until = data.get("step"), data.get("until")
    if step is not None or until is not None:
        # The same rules as for Chart(title, step=..., until=...): a chart()
        # that returns a hand-built dict must not be able to skip them, or
        # saving its CSV would run for as many rows as it claims.
        if step is None or until is None:
            raise ChartError("chart: step and until go together (give both or neither)")
        data["step"], data["until"] = _time_base(step, until)
    step, until = data.get("step"), data.get("until")
    seen = set()
    for sig in signals:
        if not isinstance(sig, dict):
            raise ChartError("each signal must be a dict")
        name = sig.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ChartError("every signal needs a non-empty name")
        if name in seen:
            raise ChartError(f"duplicate signal name: {name!r}")
        seen.add(name)
        kind = sig.get("kind")
        if kind == "digital":
            pairs = sig.get("transitions")
            if not isinstance(pairs, list) or not pairs:
                raise ChartError(f"digital signal {name!r}: transitions must be a non-empty list")
            for index, item in enumerate(pairs):
                if not isinstance(item, (tuple, list)) or len(item) != 2:
                    raise ChartError(
                        f"digital signal {name!r}: transitions must be (time, state) pairs"
                    )
                t, state = item
                if not _is_number(t):
                    raise ChartError(f"digital signal {name!r}: time {t!r} must be a number")
                # a hand-built dict may spell a level as 1, True or 1.0: keep it the builder's way
                level = state if state in ALLOWED_STATES else Chart._state(name, state)
                if step is not None:
                    # ... and a time off the grid would be a row of its own in the CSV
                    k, on_grid = _steps_of(t, step)
                    if not on_grid:
                        raise ChartError(
                            f"digital signal {name!r}: time is {_show(t)} s, which is not a whole "
                            f"multiple of the chart's step ({_show(step)} s)"
                        )
                    if k < 0 or k > round(until / step):
                        where = "before the start (0)" if k < 0 else f"beyond the end ({_show(until)} s)"
                        raise ChartError(
                            f"digital signal {name!r}: time is {_show(t)} s, which is {where} of the chart"
                        )
                    pairs[index] = (k * step, level)
                elif level is not state:
                    pairs[index] = (t, level)
        elif kind in ("analog", "dac"):
            pairs = sig.get("samples")
            if not isinstance(pairs, list) or not pairs:
                raise ChartError(f"{kind} signal {name!r}: samples must be a non-empty list")
            if len(pairs) > MAX_ROWS:
                raise ChartError(
                    f"{kind} signal {name!r}: {len(pairs):,} samples, and the most is {MAX_ROWS:,}. "
                    "Use a larger step."
                )
            for item in pairs:
                if not isinstance(item, (tuple, list)) or len(item) != 2:
                    raise ChartError(
                        f"{kind} signal {name!r}: samples must be (time, value) pairs"
                    )
                t, v = item
                if not _is_number(t) or not _is_number(v):
                    raise ChartError(
                        f"{kind} signal {name!r}: (time, value) must be numbers, got {item!r}"
                    )
        else:
            raise ChartError(f"signal {name!r}: unknown kind {kind!r}")
    return data


def load_chart_file(path):
    """Import a chart file and run its chart() function.

    Returns (chart_dict_or_None, error_or_None). The error string is meant to
    be shown to the user (and pasted back into their LLM chat).
    """
    stem = os.path.splitext(os.path.basename(path))[0]
    modname = f"tc_{stem}"  # never registered in sys.modules, so reuse is fine
    spec = importlib.util.spec_from_file_location(modname, path)
    if spec is None or spec.loader is None:
        return None, "could not load module"
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    chart_fn = getattr(module, "chart", None)
    if not callable(chart_fn):
        return None, "file must define a chart() function"
    try:
        data = chart_fn()
        validate_chart(data)
    except ChartError as exc:
        return None, str(exc)
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    return data, None


def time_span(data):
    """Return (tmin, tmax) of a validated chart dict.

    Across all signals, and for a chart with a step its whole range (0 to
    until), whether or not a signal has data at the very end.
    """
    times = []
    for sig in data["signals"]:
        pairs = sig.get("transitions") or sig.get("samples") or []
        times.extend(float(t) for t, _ in pairs)
    if data.get("until") is not None:
        times += [0.0, float(data["until"])]
    return (min(times), max(times)) if times else (0.0, 0.0)


def format_time(t):
    """Format a time in seconds as a plain decimal: no scientific notation,
    no trailing zeros ('0', '0.7', '0.0000001')."""
    s = f"{float(t):.12f}".rstrip("0").rstrip(".")
    if s == "-0":
        s = "0"
    return s or "0"


def _canon(t):
    """Collapse float noise to the exact value that will be printed."""
    return float(f"{float(t):.12f}")


def _held_values(pairs, grid):
    """Sample a sorted (time, value) list at each grid time, holding forward.

    Times before the first pair take the first value (Excel-friendly bfill).
    """
    out = []
    i, cur = 0, pairs[0][1]
    for t in grid:
        while i < len(pairs) and pairs[i][0] <= t:
            cur = pairs[i][1]
            i += 1
        out.append(cur)
    return out


def save_csv(data, path):
    """Write the wide-format CSV: a time column plus one column per signal.

    A chart with a time step has one row per step from 0 to its end. Without a
    step (the older form), the rows are the union of all transition/sample
    times. Either way each value holds forward until the signal's next change,
    so every column plots directly against `time` in Excel. Returns path.
    """
    stepped = data.get("step") is not None and data.get("until") is not None
    # A chart with a step keeps its times as exactly k * step (see Chart._on_grid),
    # and so must the rows: a rounded copy next to the exact one would be two rows
    # that print the same. The older form has arbitrary times, rounded to what is printed.
    keep = (lambda t: float(t)) if stepped else (lambda t: _canon(float(t)))
    times = set()
    for sig in data["signals"]:
        pairs = sig["transitions"] if sig["kind"] == "digital" else sig["samples"]
        times.update(keep(t) for t, _ in pairs)
    if stepped:
        # a chart with a step has a row for every step from 0 to its end
        steps = round(data["until"] / data["step"])
        times.update(k * data["step"] for k in range(steps + 1))
        times.add(float(data["until"]))
    if not times:
        raise ChartError("chart has no data points to export")
    grid = sorted(times)

    columns = []
    for sig in data["signals"]:
        pairs = sig["transitions"] if sig["kind"] == "digital" else sig["samples"]
        pairs = sorted((keep(t), v) for t, v in pairs)
        columns.append(_held_values(pairs, grid))

    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["time"] + [sig["name"] for sig in data["signals"]])
        for i, t in enumerate(grid):
            row = [format_time(t)]
            for sig, column in zip(data["signals"], columns):
                v = column[i]
                if sig["kind"] in ("analog", "dac"):
                    v = round(float(v), _ANALOG_DECIMALS) + 0.0  # normalize -0.0 to 0.0
                row.append(v)
            writer.writerow(row)
    return path


# -- rendering -----------------------------------------------------------------

def build_figure(data):
    """Build (but don't show or save) the matplotlib Figure for a validated chart.

    Digital signals are drawn as step-waveform lanes; analog signals as curves
    and DAC outputs as discrete steps. All lanes share the same time axis.
    Shared by render_chart() and the GUI's worker (chartworker.py), so the
    preview window and the saved picture come from the same drawing code.

    Changing what this draws, or what Chart accepts, changes what a cached
    preview shows: bump gui/store.py's CACHE_VERSION with it, or the GUI keeps
    showing pictures made before the change.
    """
    _configure_fonts()
    signals = data["signals"]
    n = len(signals)
    t_start, t_end = time_span(data)
    pad = max((t_end - t_start) * 0.02, _EPS)
    fig, axes = plt.subplots(
        n, 1, sharex=True, figsize=(10, 1.1 * n + 0.8),
        layout="constrained",
    )
    axes = [axes] if n == 1 else list(axes)
    for ax, sig in zip(axes, signals):
        if sig["kind"] == "digital":
            _draw_digital(ax, sig, t_start, t_end + pad)
            ax.set_yticks([0, 1])
            ax.set_yticklabels(["0", "1"])
        else:
            if sig["kind"] == "dac":
                _draw_dac(ax, sig, t_end + pad)
            else:
                _draw_analog(ax, sig)
            _set_range_ticks(ax, [v for _, v in sig["samples"]])
        ax.set_ylabel(sig["name"], rotation=0, ha="right", va="center")
        ax.grid(axis="x", color="0.90", linewidth=0.8)
        ax.tick_params(labelbottom=True)  # x numbers visible on every lane
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    axes[-1].set_xlabel("time (s)")
    axes[-1].set_xlim(t_start - pad, t_end + pad)
    fig.suptitle(str(data["title"]))
    return fig


def render_chart(data, save_path=None):
    """Draw the chart and open an interactive preview window (or save to a file).

    save_path is a headless hook (the TUI menu itself never writes image files;
    the GUI goes through chartworker.py instead).
    """
    fig = build_figure(data)
    if save_path:
        fig.savefig(save_path, dpi=110)
        plt.close(fig)
    else:
        plt.show()


def _draw_digital(ax, sig, t_start, t_end):
    transitions = sig["transitions"]
    # no data before the first transition (e.g. a clock with start > t0):
    # render the region as unknown so it doesn't read as a level
    first_t = transitions[0][0]
    if first_t > t_start + _EPS:
        ax.axvspan(t_start, first_t, color="0.88", zorder=0)
        ax.plot([t_start, first_t], [0.5, 0.5], color="0.4", lw=1.4, ls=":", zorder=2)
    # One line for the whole waveform: a level's end is the next level's start,
    # so the vertical edges come by themselves. (One plot call per level took
    # longer than the GUI's time limit for a clock of ten thousand edges.)
    xs, ys = [], []
    for i, (t_from, state) in enumerate(transitions):
        t_to = transitions[i + 1][0] if i + 1 < len(transitions) else t_end
        y = float(state)
        xs += [t_from, t_to]
        ys += [y, y]
    ax.plot(xs, ys, color="0.05", lw=1.8, solid_capstyle="butt", solid_joinstyle="miter", zorder=2)


def _draw_analog(ax, sig):
    ts = [t for t, _ in sig["samples"]]
    vs = [v for _, v in sig["samples"]]
    ax.plot(ts, vs, color="tab:red", lw=1.6, zorder=2)


def _format_value(value, digits=6):
    """A number for an axis label: at most `digits` significant digits, no
    trailing zeros ('4095', '2.5', '80.1543'), and never '-0'."""
    text = f"{float(value):.{digits}g}"
    return "0" if text == "-0" else text


def _labels_for(lo, hi):
    """The two labels of a lane's ends; more digits when 6 would make them equal
    (1234567 and 1234571 would both read '1.23457e+06')."""
    for digits in range(6, 17):
        low, high = _format_value(lo, digits), _format_value(hi, digits)
        if low != high:
            return low, high
    return _format_value(lo), _format_value(hi)


def _set_range_ticks(ax, values):
    """Label exactly the lowest and the highest value of an analog or DAC lane,
    at the bottom and the top of it.

    "Nice" rounded ticks (0, 2000, 4000) leave a 12-bit DAC's 4095 unlabelled,
    which is the number the chart is about. The signal's name sits in the middle
    of the lane, where a round-number tick used to collide with it.
    """
    lo, hi = min(values), max(values)
    # float noise around zero (sin(pi)) must not become a label of its own
    tiny = 1e-12 * max(abs(lo), abs(hi))
    lo = 0.0 if abs(lo) <= tiny else lo
    hi = 0.0 if abs(hi) <= tiny else hi
    if hi - lo <= 1e-9 * max(abs(lo), abs(hi)):
        # A flat line has one value. Its label would sit right next to the name
        # (both at mid-height), so the lane is drawn with the line lower down.
        unit = max(abs(lo), 1.0)
        if math.isfinite(lo + 2.5 * unit):        # for an absurd value autoscale is the only thing that works
            ax.set_ylim(lo - 0.5 * unit, lo + 2.5 * unit)
        ax.set_yticks([lo])
        ax.set_yticklabels([_format_value(lo)])
        return
    ax.set_yticks([lo, hi])
    ax.set_yticklabels(list(_labels_for(lo, hi)))


def _draw_dac(ax, sig, t_end):
    ts = [t for t, _ in sig["samples"]]
    vs = [v for _, v in sig["samples"]]
    # zero-order hold: the last code persists to the end of the time range
    if ts[-1] < t_end:
        ts.append(t_end)
        vs.append(vs[-1])
    ax.step(ts, vs, where="post", color="tab:purple", lw=1.6, zorder=2)
