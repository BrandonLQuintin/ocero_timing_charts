"""Write THIRD_PARTY_NOTICES.txt for the Windows release.

The exe bundles Python and a number of open-source packages. This lists each
one with its license, followed by the license texts that ship inside its
wheel, plus the texts for Python itself and for Qt for Python (LGPL v3, which
the PySide6 wheel does not carry: packaging/licenses/ has it).

Run it on the build machine, where exactly those packages are installed:

    python packaging/notices.py dist/TimingCharts/THIRD_PARTY_NOTICES.txt

Without an argument the text goes to stdout. It never fails a build: whatever
cannot be read is left out, not raised.
"""

from __future__ import annotations

import importlib.metadata as md
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Tools that make the exe but do not go into it: PyInstaller and what it needs.
BUILD_TOOLS = {
    "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile",
    "pywin32-ctypes", "pywin32", "setuptools", "pip", "wheel",
}
# Path components that hold a license text: LICENSE.txt, licenses/LICENSE, COPYING, AUTHORS.md
LICENSE_FILE = re.compile(r"(?i)(^|/)(licen[cs]es?|copying|copyright|notice|authors)[^/]*(/|$)")
# ... but only text files. A package can have a *module* called licenses/ (the
# "packaging" package does), and its byte-compiled files match the pattern too.
TEXT_SUFFIXES = {"", ".txt", ".rst", ".md", ".html"}
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f]")   # not tab, newline, form feed
MAX_CHARS = 200_000
QT_PACKAGES = {"pyside6-essentials", "pyside6-addons", "pyside6", "shiboken6"}
LGPL = HERE / "licenses" / "LGPL-3.0.txt"


def _version():
    """The release's version, from the one place it is kept (gui/__init__.py)."""
    sys.path.insert(0, str(HERE.parent))
    from gui import __version__
    return __version__


def bundled():
    """Every installed package that ends up in the exe: all but the build tools."""
    found = {}
    for dist in md.distributions():
        name = (dist.metadata["Name"] or "").strip()
        if name and name.lower().replace("_", "-") not in BUILD_TOOLS:
            found[name] = dist
    return [found[name] for name in sorted(found, key=str.lower)]


def license_name(meta):
    """A short name for the license, from the best field the package offers."""
    expression = meta.get("License-Expression")
    if expression:
        return expression.strip()
    classifiers = [c.rsplit("::", 1)[-1].strip() for c in meta.get_all("Classifier") or []
                   if c.startswith("License ::")]
    if classifiers:
        return "; ".join(classifiers)
    first_line = (meta.get("License") or "").strip().splitlines()
    return first_line[0][:120] if first_line else "no license information in the package"


def license_texts(dist):
    """(file name, text) for every license text in the wheel, each text once."""
    texts, seen = [], set()
    for item in dist.files or []:
        where = str(item)
        path = Path(dist.locate_file(item))
        if (not LICENSE_FILE.search(where) or "__pycache__" in where
                or path.suffix.lower() not in TEXT_SUFFIXES):
            continue
        try:
            if not path.is_file() or path.stat().st_size > MAX_CHARS:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw:   # not text after all
            continue
        # One newline style: Windows would otherwise turn a CRLF text into \r\r\n below.
        text = CONTROL_CHARS.sub("", raw.decode("utf-8", errors="replace").replace("\r\n", "\n")).strip()
        if text and text not in seen:
            seen.add(text)
            texts.append((Path(where).name, text))
    return texts


def _section(title, texts):
    out = ["=" * 72, title, "-" * 72]
    for name, text in texts:
        out += [f"[{name}]", text, ""]
    if not texts:
        out += ["(no license text ships with this package)", ""]
    return out


def notices_text(version=None):
    out = [
        f"Timing Charts {version or _version()} - third-party notices",
        "",
        "This program bundles Python and the open-source packages listed below.",
        "Their unmodified files are in the _internal folder next to TimingCharts.exe.",
        "",
        "Qt for Python (PySide6, shiboken6) and the Qt 6 libraries it carries are",
        "used under the GNU Lesser General Public License, version 3. They are",
        "unmodified and come from the official PySide6 wheels; the Qt DLLs in",
        "_internal\\PySide6 can be replaced with other compatible builds.",
        "",
    ]
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    try:
        python_text = python_license.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        python_text = "https://docs.python.org/3/license.html"
    out += _section(f"Python {sys.version.split()[0]} - PSF License Agreement",
                    [("LICENSE.txt", python_text)])
    lgpl = LGPL.read_text(encoding="utf-8") if LGPL.is_file() else "https://www.gnu.org/licenses/lgpl-3.0.txt"
    for dist in bundled():
        name = dist.metadata["Name"]
        texts = license_texts(dist)
        if name.lower().replace("_", "-") in QT_PACKAGES:
            texts = texts + [("LGPL-3.0 (the license this package is used under)", lgpl)]
        out += _section(f"{name} {dist.version} - {license_name(dist.metadata)}", texts)
    return "\n".join(out).rstrip() + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    text = notices_text()
    if argv:
        Path(argv[0]).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {argv[0]}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
