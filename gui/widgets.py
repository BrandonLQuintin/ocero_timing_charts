"""gui/widgets.py: small building blocks shared by the pages."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from . import strings as S
from . import sysutil


def label(text="", name=None):
    """A QLabel that never interprets its text as HTML (chart errors may contain '<')."""
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, variant="secondary", name=None):
    """A QPushButton styled through its "variant" property (see theme.py)."""
    widget = QPushButton(text)
    widget.setProperty("variant", variant)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if name:
        widget.setObjectName(name)
    return widget


def restyle(widget):
    """Re-apply the style sheet after changing a property or an object name."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def discard(widget):
    """Remove a widget from the window for good.

    deleteLater() alone leaves it visible until the event loop gets to it, so a
    rebuilt page would briefly show its old and new contents on top of each other.
    """
    widget.hide()
    widget.setParent(None)
    widget.deleteLater()


class Stepper(QWidget):
    """The 1 説明 → 2 チャットボット → 3 貼り付け bar at the top of the wizard."""

    def __init__(self, names, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self._dots, self._names, self._lines = [], [], []
        for i, name in enumerate(names):
            dot = label(str(i + 1), "stepDot")
            dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dot.setFixedSize(28, 28)
            text = label(name, "stepName")
            row.addWidget(dot)
            row.addWidget(text)
            self._dots.append(dot)
            self._names.append(text)
            if i < len(names) - 1:
                line = QFrame()
                line.setObjectName("stepLine")
                line.setFixedHeight(2)
                row.addWidget(line, 1)
                self._lines.append(line)
        row.addStretch(2)
        self.set_current(0)

    def set_current(self, index):
        for i, (dot, name) in enumerate(zip(self._dots, self._names)):
            state = "done" if i < index else "current" if i == index else "todo"
            for widget in (dot, name):
                widget.setProperty("state", state)
                restyle(widget)
            dot.setText("✓" if i < index else str(i + 1))
        for i, line in enumerate(self._lines):
            line.setProperty("state", "done" if i < index else "todo")
            restyle(line)


class Thumb(QLabel):
    """A fixed-size picture box; shows a placeholder until there is a picture."""

    def __init__(self, width=180, height=100, parent=None):
        super().__init__(parent)
        self.setObjectName("thumb")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(width, height)
        self._width, self._height = width, height

    def set_picture(self, path, placeholder=S.NO_IMAGE):
        pixmap = QPixmap(str(path)) if path else QPixmap()
        if not pixmap.isNull():
            pixmap = self._fit(pixmap)
        if pixmap.isNull():
            self.setPixmap(QPixmap())
            self.setText(placeholder)
        else:
            self.setPixmap(pixmap)

    def _fit(self, pixmap):
        w, h = self._width - 6, self._height - 6
        if pixmap.width() / pixmap.height() >= w / h:
            # shaped like the box, or wider: show the whole chart
            return pixmap.scaled(
                w, h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        # taller than the box (a chart with many lanes): fill the width and
        # show the top lanes, so the thumbnail stays readable
        pixmap = pixmap.scaledToWidth(w, Qt.TransformationMode.SmoothTransformation)
        return pixmap.copy(0, 0, w, min(h, pixmap.height()))


class Picture(QLabel):
    """A picture scaled to fit a box, keeping its aspect ratio."""

    def __init__(self, width=640, height=300, parent=None):
        super().__init__(parent)
        self.setObjectName("picture")
        self._width, self._height = width, height

    def set_picture(self, path):
        pixmap = QPixmap(str(path)) if path else QPixmap()
        if pixmap.isNull():
            self.hide()
            return
        pixmap = pixmap.scaled(
            self._width, self._height,
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(pixmap)
        self.setFixedSize(pixmap.size())
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.show()


class Feedback(QWidget):
    """The one-line result of an action (save CSV, save picture), with a
    shortcut to open the saved file."""

    def __init__(self, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.text = label("", "status")
        self.text.setWordWrap(True)
        self.btn_open = button(S.OPEN_EXCEL, "link")
        self.btn_open.clicked.connect(self._open)
        self._path = None
        self.btn_open.hide()
        row.addWidget(self.text, 1)
        row.addWidget(self.btn_open, 0, Qt.AlignmentFlag.AlignVCenter)

    def _open(self):
        if self._path is None:
            return
        try:
            sysutil.open_path(self._path)
        except OSError:   # e.g. Windows has no program associated with the file type
            self.error(S.OPEN_FAILED.format(path=self._path))

    def _set(self, text, is_error, open_path):
        self._path = open_path
        self.btn_open.setVisible(open_path is not None)
        self.text.setObjectName("statusError" if is_error else "status")
        restyle(self.text)
        self.text.setText(text)

    def info(self, text):
        self._set(text, False, None)

    def error(self, text):
        self._set(text, True, None)

    def csv_result(self, result, path):
        """Show the result of a 「CSVを保存」 request for the file at `path`."""
        if result.get("ok"):
            self._set(S.CSV_SAVED.format(path=path), False, path)
        elif result.get("permission"):
            self._set(S.CSV_LOCKED.format(path=path), True, None)
        elif result.get("kind") == "unavailable":
            self._set(S.CHART_UNAVAILABLE, True, None)
        else:
            self._set(S.CSV_FAILED.format(error=result.get("error") or ""), True, None)

    def png_result(self, result, path):
        """Show the result of a 「画像を保存」 request."""
        if result.get("ok"):
            self._set(S.IMAGE_SAVED.format(path=path), False, None)
        else:
            self._set(S.IMAGE_FAILED.format(error=result.get("error") or ""), True, None)


class CodeDialog(QDialog):
    """Show a chart's Python file, with a copy button."""

    def __init__(self, code, parent=None):
        super().__init__(parent)
        self.setWindowTitle(S.CODE_TITLE)
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        box = QPlainTextEdit()
        box.setObjectName("code")
        box.setReadOnly(True)
        box.setPlainText(code)
        lay.addWidget(box, 1)
        row = QHBoxLayout()
        self.btn_copy = button(S.COPY, "primary")
        self.btn_copy.clicked.connect(
            lambda: QGuiApplication.clipboard().setText(code))
        btn_close = button(S.CLOSE)
        btn_close.clicked.connect(self.accept)
        row.addStretch(1)
        row.addWidget(self.btn_copy)
        row.addWidget(btn_close)
        lay.addLayout(row)
