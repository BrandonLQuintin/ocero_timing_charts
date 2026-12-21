@echo off
rem Start the timing chart GUI without leaving a console window behind.
rem Double-click this file, or put a shortcut to it on the desktop.
rem This is the fallback for PCs that are not allowed to run the released
rem TimingCharts.exe: it needs the setup described in README.ja.md (Python, .venv).
rem (ASCII only on purpose: cmd.exe reads .bat files in the OEM code page.)
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
    echo Setup is not finished: the Python environment .venv was not found.
    echo Run the setup steps in README.ja.md first, then try again.
    pause
    exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0gui.py"
