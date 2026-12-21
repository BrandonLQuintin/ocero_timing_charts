# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Windows release: one folder, no console window.

    pyinstaller packaging/TimingCharts.spec --noconfirm --distpath dist --workpath build

gives dist/TimingCharts/ with TimingCharts.exe and everything it needs in
_internal/ next to it: the folder that release.yml zips. (.github/workflows/
release.yml does this on GitHub; Windows executables can only be built on
Windows.)

A folder, not a single file, on purpose. The program starts itself again for
every chart it checks (gui/store.py), so a single file would unpack itself on
each start; a single file is also what antivirus programs distrust most, and
it would make Qt's replaceable-library obligation (LGPL) harder to meet.
"""

from pathlib import Path

# ROOT is where this file is (SPECPATH, resolved: it may be given as a relative
# path), so the build behaves the same from any working directory.
ROOT = Path(SPECPATH).resolve().parent

a = Analysis(
    [str(ROOT / "packaging" / "timingcharts.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        # The rules the wizard has the trainee paste into a chatbot. gui/prompts.py
        # reads it from gui/paths.py's resource_dir(): the program's own files,
        # which in the exe is the _internal folder next to TimingCharts.exe.
        (str(ROOT / "chatbot.ja.md"), "."),
    ],
    hiddenimports=[
        # From source these are run as scripts, so no import leads to them; in the
        # exe the program starts itself with --chartworker, which imports chartworker.
        "chartworker",
        "chartlib",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # charts.py (the text menu) is not part of the exe; it is the only thing
        # that needs an interactive matplotlib window.
        "tkinter",
        "matplotlib.backends._backend_tk",
        "matplotlib.backends._tkagg",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TimingCharts",
    debug=False,
    bootloader_ignore_signal=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="TimingCharts",
)
