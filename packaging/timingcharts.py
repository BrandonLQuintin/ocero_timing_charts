"""Entry point of the released exe (packaging/TimingCharts.spec runs this).

The same main() as gui.py, under a name of its own: inside the bundle "gui" is
the package, so the script must not be called gui.py as well.

From source it starts the window too:  python packaging/timingcharts.py
"""

import os
import sys

if not getattr(sys, "frozen", False):
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)

from gui.launch import main  # noqa: E402  (after sys.path is set up)

if __name__ == "__main__":
    sys.exit(main())
