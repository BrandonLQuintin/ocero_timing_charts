"""chartworker.py: do chart work in a separate process, for the GUI.

The GUI (gui/) never runs chart files or matplotlib in its own process: chart
files are LLM-generated code and may be broken, loop forever, or crash the
renderer. Instead the GUI starts this program as a separate process with a time
limit and reads a small JSON result file. From a source checkout that is this
script (``chartworker.py ...``); the released exe has no script to run, so it
starts itself again with ``--chartworker ...`` and gui/launch.py routes that
here, into main(). Nothing is printed on success; diagnostics go to stderr.

Usage (every command writes its result to the --result file):

    chartworker.py selftest               --result <r.json>
    chartworker.py check <chart.py>       --result <r.json> [--png <preview.png>]
    chartworker.py csv   <chart.py> <out.csv> --result <r.json>
    chartworker.py png   <chart.py> <out.png>  --result <r.json> [--dpi 200]

"selftest" answers whether this environment can check charts at all (the GUI
asks before it opens its window). "check" loads and validates the chart and,
with --png, renders the preview picture. Output files are written through a
temp file and renamed, so the GUI never reads a half-written picture.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import traceback

import matplotlib

matplotlib.use("Agg")  # this process must never open a window
import matplotlib.pyplot as plt  # noqa: E402  (after the backend is set)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import chartlib  # noqa: E402  (from the repo root, same as the GUI)


def _write_json(path, payload):
    """Write JSON atomically (temp file + rename)."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp, path)


def _load(path):
    """Return (data, None) or (None, failure_result)."""
    data, error = chartlib.load_chart_file(path)
    if error is not None:
        return None, {"ok": False, "kind": "invalid", "error": error}
    return data, None


def _ok(data, png=None):
    t0, t1 = chartlib.time_span(data)
    return {
        "ok": True,
        "title": str(data["title"]),
        "signals": len(data["signals"]),
        # pre-formatted so the GUI never needs to import chartlib (and matplotlib)
        "span": f"{chartlib.format_time(t0)}〜{chartlib.format_time(t1)}",
        "png": png,
    }


def _render(data, out, dpi):
    """Render a chart to an image, atomically. Raises on failure.

    The temp file keeps the real extension: matplotlib picks the format from it.
    """
    fig = chartlib.build_figure(data)
    root, ext = os.path.splitext(out)
    tmp = f"{root}.tmp{ext}"
    try:
        fig.savefig(tmp, dpi=dpi)
        os.replace(tmp, out)
    finally:
        plt.close(fig)
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def cmd_check(args):
    data, failure = _load(args.chart)
    if failure:
        return failure
    png = None
    if args.png:
        try:
            _render(data, args.png, args.dpi)
        except Exception as exc:
            traceback.print_exc()
            return {"ok": False, "kind": "render", "error": f"{type(exc).__name__}: {exc}"}
        png = os.path.basename(args.png)
    return _ok(data, png)


def cmd_csv(args):
    data, failure = _load(args.chart)
    if failure:
        return failure
    try:
        chartlib.save_csv(data, args.out)
    except PermissionError:
        # typical case on Windows: the CSV is open in Excel
        return {"ok": False, "kind": "csv", "permission": True,
                "error": f"PermissionError: {args.out}"}
    except Exception as exc:
        traceback.print_exc()
        return {"ok": False, "kind": "csv", "error": f"{type(exc).__name__}: {exc}"}
    return {"ok": True, "path": args.out}


def cmd_png(args):
    data, failure = _load(args.chart)
    if failure:
        return failure
    try:
        _render(data, args.out, args.dpi)
    except Exception as exc:
        traceback.print_exc()
        return {"ok": False, "kind": "render", "error": f"{type(exc).__name__}: {exc}"}
    return {"ok": True, "path": args.out}


def cmd_selftest(args):
    """Can this environment check charts at all?  (The GUI asks before it opens.)

    Reaching this point already means matplotlib and chartlib import; also
    prove that a picture can actually be rendered.
    """
    try:
        fig = plt.figure(figsize=(0.5, 0.5))
        try:
            fig.savefig(io.BytesIO(), format="png")
        finally:
            plt.close(fig)
    except Exception as exc:
        traceback.print_exc()
        return {"ok": False, "kind": "setup", "error": f"{type(exc).__name__}: {exc}"}
    return {"ok": True, "python": sys.version.split()[0], "matplotlib": matplotlib.__version__}


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="chartworker", description="Load, render and export one timing chart (used by the GUI)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="validate a chart and optionally render its preview picture")
    p.add_argument("chart")
    p.add_argument("--png", help="where to write the preview picture")
    p.add_argument("--dpi", type=int, default=150)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("csv", help="write the wide-format CSV")
    p.add_argument("chart")
    p.add_argument("out")
    p.set_defaults(func=cmd_csv)

    p = sub.add_parser("png", help="render the chart to a PNG file")
    p.add_argument("chart")
    p.add_argument("out")
    p.add_argument("--dpi", type=int, default=200)
    p.set_defaults(func=cmd_png)

    p = sub.add_parser("selftest", help="check that this environment can check charts")
    p.set_defaults(func=cmd_selftest)

    for p in sub.choices.values():
        p.add_argument("--result", required=True, help="file that receives the JSON result")

    args = parser.parse_args(argv)
    try:
        result = args.func(args)
    except BaseException as exc:   # chart code may raise anything, even SystemExit
        traceback.print_exc()
        result = {"ok": False, "kind": "crash", "error": f"{type(exc).__name__}: {exc}"}
    try:
        _write_json(args.result, result)
    except OSError:
        traceback.print_exc()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
