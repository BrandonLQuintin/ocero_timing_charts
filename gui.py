#!/usr/bin/env python
"""gui.py: launch the timing chart GUI (a window, in Japanese).

Run:  python gui.py          (from a source checkout; trainees run the released
                             TimingCharts.exe, which starts the same code)

The work is done in gui/launch.py, so that the exe can start it too.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from gui.launch import main  # noqa: E402  (after sys.path is set up)

if __name__ == "__main__":
    sys.exit(main())
