# Timing Charts

English | [日本語](README.ja.md)

**A timechart maker for people who don't have AI coding tools at work — just a
browser chatbot (Copilot web, ChatGPT, ...). On Windows, the released
`TimingCharts.exe` runs without Python.**

Timing diagrams (digital waveforms + analog curves) written by AI, previewed and
exported to CSV locally. Describe a chart to the chatbot using the prompt in
`chatbot.md`; the app checks the generated `.py` file, previews it and saves
CSVs. Nothing leaves the machine: the app only puts text on the clipboard.

## Windows: download and run

1. Download `TimingCharts-<version>-win-x64.zip` from
   [Releases](https://github.com/BrandonLQuintin/ocero_timing_charts/releases).
2. Extract the **whole** zip into a folder. `_internal` next to the exe is part
   of the program: the exe alone does not run (nor does it from inside the zip).
3. Double-click `TimingCharts.exe`.

The interface is Japanese; [README.ja.md](README.ja.md) has the walkthrough.

- **"Windows protected your PC"** — the exe is not code-signed. Choose
  *More info* → *Run anyway*. (IT can allow-list it instead.)
- **Where the files are** — charts and CSVs are kept in
  `%LOCALAPPDATA%\TimingCharts\timing_charts`; 「フォルダを開く」 on the list page
  opens that folder. (`gui_error.log` sits one level up, in
  `%LOCALAPPDATA%\TimingCharts`.) For a portable copy that keeps everything
  next to the program, create an empty `timing_charts` folder next to the exe
  before the first start: it is used from then on.
- **Checking a PC** — in Command Prompt, run
  `start /wait TimingCharts.exe --smoke-test --result check.json`. It starts the
  app, checks a chart through its worker, saves a CSV, reads a chart from an
  Excel file and quits; `"ok": true` in `check.json` means everything works on
  that machine. (Without `start /wait`, Command Prompt does not wait for a
  windowed program.)
- **The exe is blocked on a work PC** — company policy on managed PCs often
  forbids unknown executables. Ask IT to allow-list it, or use the
  [from-source route](#running-from-source) instead: Python, a venv, and
  `start_gui.bat`. Same program, no exe.

## The list window

- **Sorting** — 「更新日時」 (when the file last changed) or 「名前」 (the title
  shown on the card; the file name when the chart has none), with the arrow
  for the direction; clicking the active one reverses it. The list starts
  with the newest chart; the choice lasts for the session.
- A title too long for the window is shortened with "…"; the whole of it
  shows when the mouse rests on it.
- **「Excelから読み込む」** — reads an Excel file that keeps one chart per
  sheet, with the chart's code in cell **Q10**. Every sheet whose Q10 holds
  text (hidden sheets too) becomes a chart file, and a chart of that name is
  **replaced** by the sheet; the message says which ones were.
  - The file is `timingchart_<sheet name>.py`, in lower case, with spaces as
    `_` and full-width characters as half-width (`ファン ON-OFF` →
    `timingchart_ファン_on-off.py`). Japanese is kept.
  - Two sheets that would get the same file name: only the first is read.
  - Chatbot prose and code fences around the code are dropped.
  - `.xlsx` and `.xlsm` only. A number, a date, an Excel error or a formula
    without a saved result in Q10 does not count as content.

## Layout

| File/folder                   | Purpose                                                                                                                                            |
|-------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------|
| `packaging/`                  | The Windows release: `TimingCharts.spec` (PyInstaller), `timingcharts.py` (the exe's entry point), `notices.py`, `README.txt` (shipped in the zip) |
| `.github/workflows/`          | `release.yml` (builds the exe; a `v*` tag makes a draft release), `ci.yml` (tests)                                                                 |
| `gui.py`, `gui/`              | GUI: chart list, chatbot wizard, preview                                                                                                           |
| `chartworker.py`              | Separate process the GUI uses to check, render, export                                                                                             |
| `chatbot.md`, `chatbot.ja.md` | The prompt to paste into a chatbot (see the header); the Japanese one ships inside the exe                                                         |
| `timing_charts/`              | One `timingchart_<name>.py` per chart (gitignored)                                                                                                 |
| `start_gui.bat`               | From source on Windows: start the GUI without a console (the fallback for PCs that block the exe)                                                  |
| `charts.py`                   | TUI (from source): lists charts, opens preview, saves CSVs                                                                                         |
| `chartlib.py`                 | Chart builder + rendering + CSV engine                                                                                                             |

## Releasing (maintainers)

The exe is built by `.github/workflows/release.yml` on a GitHub-hosted Windows
runner, not on a developer's machine — Windows executables can only be built
on Windows. It is free while the repository is public.

1. Set the version in `gui/__init__.py` (`__version__`) and update the docs.
2. Push a tag that matches it, e.g. for 1.2.0:
   `git tag -a v1.2.0 -m "Timing Charts 1.2.0" && git push origin v1.2.0`.
3. The workflow builds the exe, runs the smoke test on it, and attaches
   `TimingCharts-<version>-win-x64.zip` and its `.sha256` to a **draft** release.
4. Try the zip on a Windows PC, then publish the draft under *Releases*.

*Run workflow* on the Actions page, when run on a branch, builds the same zip
as a plain artifact of the run without creating a release — use it to try a
change out.

## Running from source

For Linux and macOS, for the TUI (`charts.py`), and for development.
Python 3.10 or newer.

```bash
python -m venv .venv
. .venv/bin/activate            # Windows cmd: .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`python gui.py` opens the window; `python charts.py` is the TUI. On Windows,
`start_gui.bat` opens the window without a console behind it (double-click it).
The tests: `pip install -r requirements-dev.txt && python -m pytest`.

Notes for Windows:

- Prefer the `py` launcher? Use `py -3.10 -m venv .venv` (any installed version
  works; nothing here requires exactly 3.10).
- In PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. If that is blocked
  with a script-execution error, run this once, then retry:
  `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`
- The venv is active when your prompt starts with `(.venv)`. If it doesn't, STOP —
  the install step above would go into your global Python instead.
- `python packaging/timingcharts.py` starts the same code the exe starts.

## Usage (TUI)

1. Open `chatbot.md` and follow its header: describe your chart to Copilot,
   paste the prompt, save the result as `timing_charts/timingchart_<name>.py`.
2. Run `python charts.py`.
3. Enter the chart's number to open the preview window.
4. Answer `y` at the prompt to save `timing_charts/<name>.csv`.

## CSV format

Wide table: a `time` column plus one column per signal — no matter how many
signals the chart has, each one gets its own column. A chart has one time step,
so there is one row per step: `time` runs 0, step, 2 × step, … up to the end of
the chart. Values hold forward until the signal's next change, so every column
plots directly against `time` in Excel. Before a signal's first transition its
first value is repeated backwards. Every cell is a number: digital signals are
0 or 1, analog and DAC values are rounded to 6 decimals.

```csv
time,clk,sin
0,1,0.0
0.002,1,0.125333
0.004,1,0.24869
...
0.02,0,0.951057
```

(Chart files written for versions before 1.1, where each signal named its own
`t0, t1, dt`, still work; their rows are the union of their own sample times.
Two exceptions: the old `"x"` and `"z"` states are errors now (use 0 or 1), and
every chart now has limits that an old file could exceed — 20,000 rows,
40 signals, 80,000 transitions in the digital signals. An error says which.)

## Troubleshooting

**The exe**

- **"Windows protected your PC"** — see above: *More info* → *Run anyway*.
- **Double-clicking does nothing, or an error about a missing DLL** — the zip
  was not extracted completely, or the exe was started from inside the zip.
  Extract the whole zip into a new folder; `_internal` must sit next to the exe.
- **「チャートをチェックする準備ができていません」, or an error right at
  startup** — a file of the program is missing or was taken away; the dialog's
  詳細 (details) line says which. Extract the zip again into a new folder, and check
  whether a security program quarantined something. (An unexpected error at
  startup is also written to `%LOCALAPPDATA%\TimingCharts\gui_error.log`.)
- **Where did my charts and CSVs go?** — in
  `%LOCALAPPDATA%\TimingCharts\timing_charts`. 「フォルダを開く」 on the list page
  opens it.
- **Is this PC set up correctly at all?** — run
  `start /wait TimingCharts.exe --smoke-test --result check.json` and look at
  the file.
- **"This app has been blocked", or nothing happens on a work PC** — a policy
  on managed PCs forbids unknown executables. Ask IT to allow-list it, or use
  the from-source route: `start_gui.bat` after the venv setup.

**From source**

- **A chart shows an ✗ error in the list** — the file is malformed. Paste the
  exact error message into your Copilot chat and ask it to regenerate the
  complete file.
- **`python` is not recognized** — use the `py` launcher, or reinstall Python
  with "Add to PATH" enabled.
- **Preview window doesn't appear** — make sure the venv is activated
  (`(.venv)` in your prompt) and you ran `pip install -r requirements.txt`.
  If there's a warning about a non-interactive backend, Python was installed
  without tkinter: reinstall it with the "tcl/tk and IDLE" option ticked.
- **Piped/redirected output shows `?` instead of ✓/✗** — Python ≤3.14 falls
  back to the ANSI codepage when output isn't a real console. Set
  `PYTHONUTF8=1`, or use Python 3.15+ where UTF-8 is the default.
