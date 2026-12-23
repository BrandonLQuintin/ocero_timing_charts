"""The worker process, run the way the GUI runs it."""

import json
import os
import subprocess
import sys
from pathlib import Path

from chart_samples import (
    BROKEN_INVALID, BROKEN_SYNTAX, LETTERS, NOT_A_CHART, OFF_GRID, SINE, STEPPED, TOO_FINE, write_chart,
)

ROOT = Path(__file__).resolve().parent.parent
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def worker(args, result, timeout=60):
    """Run chartworker.py with args; the JSON result goes to `result`.

    Returns (exit code, result dict or None).
    """
    result = Path(result)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "chartworker.py"), *map(str, args), "--result", str(result)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
        cwd=ROOT, env={**os.environ, "MPLBACKEND": "Agg", "PYTHONUTF8": "1"},
    )
    data = json.loads(result.read_text(encoding="utf-8")) if result.exists() else None
    return proc.returncode, data


def test_selftest_says_whether_charts_can_be_checked_at_all(tmp_path):
    result = tmp_path / "r.json"
    code, data = worker(["selftest"], result)
    assert code == 0 and data["ok"] is True
    assert data["matplotlib"] and data["python"]


def test_check_a_good_chart(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "sine", SINE)
    result, png = tmp_path / "r.json", tmp_path / "sine.png"
    code, data = worker(["check", chart, "--png", png], result)
    assert code == 0 and data["ok"] is True
    assert data["title"] == "Sine vs clock"
    assert data["signals"] == 2
    assert data["span"] == "0〜0.1"
    assert data["png"] == "sine.png"
    assert png.read_bytes()[:8] == PNG_MAGIC
    assert not (tmp_path / "sine.tmp.png").exists()   # the temp file was renamed away


def test_check_without_a_picture_does_not_render(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "sine", SINE)
    result = tmp_path / "r.json"
    code, data = worker(["check", chart], result)
    assert code == 0 and data["ok"] is True and data["png"] is None
    assert not list(tmp_path.glob("*.png"))   # nothing was rendered


def test_check_reports_a_validation_error(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "bad", BROKEN_INVALID)
    result, png = tmp_path / "r.json", tmp_path / "bad.png"
    code, data = worker(["check", chart, "--png", png], result)
    assert code == 0
    assert data["ok"] is False and data["kind"] == "invalid"
    assert "period must be > 0" in data["error"]
    assert not png.exists()


def test_check_reports_a_syntax_error(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "syntax", BROKEN_SYNTAX)
    result = tmp_path / "r.json"
    code, data = worker(["check", chart], result)
    assert code == 0 and data["ok"] is False and data["kind"] == "invalid"
    assert data["error"].startswith("SyntaxError")


def test_check_a_file_without_a_chart_function(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "loose", NOT_A_CHART)
    result = tmp_path / "r.json"
    code, data = worker(["check", chart], result)
    assert code == 0 and data["ok"] is False
    assert data["error"] == "file must define a chart() function"


def test_csv_is_the_wide_table_with_a_bom(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "sine", SINE)
    out = charts_dir / "timingchart_sine.csv"
    code, data = worker(["csv", chart, out], tmp_path / "r.json")
    assert code == 0 and data["ok"] is True and data["path"] == str(out)
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbftime,clk,sin\r\n")   # BOM + header, for Japanese Excel


def test_csv_of_a_broken_chart_fails_without_writing(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "bad", BROKEN_INVALID)
    out = charts_dir / "timingchart_bad.csv"
    code, data = worker(["csv", chart, out], tmp_path / "r.json")
    assert code == 0 and data["ok"] is False
    assert data["kind"] == "invalid"   # the chart itself is the problem, not the CSV
    assert not out.exists()


def test_png_export_writes_a_higher_resolution_picture(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "sine", SINE)
    small, big = tmp_path / "small.png", tmp_path / "big.png"
    worker(["check", chart, "--png", small], tmp_path / "r1.json")
    code, data = worker(["png", chart, big, "--dpi", "300"], tmp_path / "r2.json")
    assert code == 0 and data["ok"] is True
    assert big.stat().st_size > small.stat().st_size


def test_a_chart_that_calls_exit_still_produces_a_result(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "exits", "raise SystemExit(3)\n")
    result = tmp_path / "r.json"
    code, data = worker(["check", chart], result)
    assert code == 0 and data["ok"] is False and data["kind"] == "crash"


def test_a_failure_while_saving_reports_a_csv_error(charts_dir, tmp_path):
    """The realistic case on Windows is a CSV open in Excel; here a folder is in the way."""
    chart = write_chart(charts_dir, "sine", SINE)
    out = charts_dir / "timingchart_sine.csv"
    out.mkdir()
    code, data = worker(["csv", chart, out], tmp_path / "r.json")
    assert code == 0 and data["ok"] is False and data["kind"] == "csv"
    assert "PermissionError" in data["error"] or "IsADirectoryError" in data["error"]


def test_a_locked_csv_is_reported_as_a_permission_problem(monkeypatch, tmp_path):
    """The Windows case itself: the file exists but cannot be opened for writing."""
    from types import SimpleNamespace
    import chartworker

    def locked(data, path):
        raise PermissionError(13, "being used by another process")

    monkeypatch.setattr(chartworker.chartlib, "save_csv", locked)
    chart = write_chart(tmp_path, "sine", SINE)
    out = tmp_path / "x.csv"
    result = chartworker.cmd_csv(SimpleNamespace(chart=str(chart), out=str(out)))
    assert result == {"ok": False, "kind": "csv", "permission": True,
                      "error": f"PermissionError: {out}"}


# -- charts in the form the prompt asks for: one time step ----------------------


def test_check_a_chart_with_a_time_step(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "stepped", STEPPED)
    result, png = tmp_path / "r.json", tmp_path / "stepped.png"
    code, data = worker(["check", chart, "--png", png], result)
    assert code == 0 and data["ok"] is True
    assert data["title"] == "Step demo" and data["signals"] == 4 and data["span"] == "0〜0.002"
    assert png.read_bytes()[:8] == PNG_MAGIC


def test_csv_of_a_stepped_chart_has_one_row_per_step(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "stepped", STEPPED)
    out = charts_dir / "timingchart_stepped.csv"
    code, data = worker(["csv", chart, out], tmp_path / "r.json")
    assert code == 0 and data["ok"] is True
    lines = out.read_text(encoding="utf-8-sig").splitlines()
    assert len(lines) == 1 + 9                                   # the header, then 0 .. 0.002 every 0.00025
    assert lines[0].lstrip("\ufeff") == "time,sclk,cs,mosi,vdac"
    assert lines[1] == "0,1,1,0,0.0" and lines[-1] == "0.002,0,1,0,15.0"


def test_an_off_grid_time_is_reported_with_the_offending_time(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "offgrid", OFF_GRID)
    code, data = worker(["check", chart], tmp_path / "r.json")
    assert code == 0 and data["ok"] is False and data["kind"] == "invalid"
    assert "signal 'cs': time is 0.0016 s" in data["error"]
    assert "whole multiple of the chart's step (0.00025 s)" in data["error"]


def test_a_chart_with_too_many_rows_is_refused_at_once(charts_dir, tmp_path):
    """Said before anything is sampled: the time limit would only have said 'too slow'."""
    chart = write_chart(charts_dir, "toofine", TOO_FINE)
    code, data = worker(["check", chart], tmp_path / "r.json")
    assert code == 0 and data["ok"] is False and data["kind"] == "invalid"
    assert "1,000,001 rows" in data["error"] and "for example" in data["error"]


def test_a_letter_is_not_a_state(charts_dir, tmp_path):
    chart = write_chart(charts_dir, "letters", LETTERS)
    code, data = worker(["check", chart], tmp_path / "r.json")
    assert code == 0 and data["ok"] is False and data["kind"] == "invalid"
    assert "state 'x' is not a number: digital signals are 0 or 1" in data["error"]
