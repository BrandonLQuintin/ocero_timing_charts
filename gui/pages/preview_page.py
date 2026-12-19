"""gui/pages/preview_page.py: one chart, large, with zoom and the save buttons."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (
    QFileDialog, QGraphicsScene, QGraphicsView, QHBoxLayout, QVBoxLayout, QWidget,
)

from .. import dialogs, strings as S, sysutil
from ..widgets import Feedback, button, label
from .list_page import meta_text

_PADDING = 16   # px between the fitted picture and the edge of the view


class ZoomView(QGraphicsView):
    """A picture that zooms with the mouse wheel and pans by dragging."""

    zoomed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("preview")
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._item = None
        self._fit_scale = 1.0
        self._fitted = True
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def set_picture(self, path):
        self._scene.clear()
        self._item = None
        pixmap = QPixmap(str(path)) if path else QPixmap()
        if not pixmap.isNull():
            self._item = self._scene.addPixmap(pixmap)
            self._item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        rect = self._item.boundingRect() if self._item else QRectF(0, 0, 1, 1)
        self.setSceneRect(rect.adjusted(-_PADDING, -_PADDING, _PADDING, _PADDING))
        self.fit()

    def zoom(self):
        """Zoom relative to 'whole picture visible' (1.0 means it fits the window)."""
        return self.transform().m11() / self._fit_scale if self._fit_scale else 1.0

    def fit(self):
        if self._item is None:
            return
        self._fitted = True
        self.resetTransform()
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._fit_scale = self.transform().m11() or 1.0
        self.zoomed.emit(self.zoom())

    def zoom_by(self, factor):
        if self._item is None:
            return
        target = self.zoom() * factor
        if not 0.05 <= target <= 40:   # 5 % to 4000 %
            return
        self._fitted = False
        self.scale(factor, factor)
        self.zoomed.emit(self.zoom())

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.zoom_by(1.25 ** steps)
        event.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fitted:   # keep the whole picture visible until the trainee zooms
            self.fit()


class PreviewPage(QWidget):
    nav = Signal(str, object)

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.stem = ""
        self.setObjectName("page")
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.btn_back = button(S.BACK_TO_LIST, "link", name="back")
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = label("", "heading")
        self.meta = label("", "meta")
        text.addWidget(self.title)
        text.addWidget(self.meta)
        self.btn_image = button(S.SAVE_IMAGE)
        self.btn_folder = button(S.OPEN_FOLDER)
        self.btn_change = button(S.CHANGE)
        self.btn_delete = button(S.DELETE, "danger")
        top.addWidget(self.btn_back, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addSpacing(20)
        top.addLayout(text, 1)
        for widget in (self.btn_image, self.btn_folder, self.btn_change, self.btn_delete):
            top.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(top)

        self.toolbar = QHBoxLayout()
        self.toolbar.setSpacing(8)
        self.btn_zoom_in = button(S.ZOOM_IN)
        self.btn_zoom_out = button(S.ZOOM_OUT)
        self.btn_fit = button(S.FIT)
        self.zoom_label = label("", "zoomLabel")
        self._zoom_controls = (self.btn_zoom_in, self.btn_zoom_out, self.btn_fit, self.zoom_label)
        for widget in self._zoom_controls:
            self.toolbar.addWidget(widget)
        self.toolbar.addStretch(1)
        root.addLayout(self.toolbar)

        self.view = ZoomView()
        self.unavailable = label("", "subtitle")
        self.unavailable.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.unavailable.setWordWrap(True)
        root.addWidget(self.view, 1)
        root.addWidget(self.unavailable, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.btn_csv = button(S.SAVE_CSV, "primary")
        self.feedback = Feedback()
        bottom.addWidget(self.btn_csv, 0, Qt.AlignmentFlag.AlignVCenter)
        bottom.addWidget(self.feedback, 1)
        root.addLayout(bottom)

        self.btn_back.clicked.connect(lambda: self.nav.emit("list", None))
        self.btn_zoom_in.clicked.connect(lambda: self.view.zoom_by(1.25))
        self.btn_zoom_out.clicked.connect(lambda: self.view.zoom_by(0.8))
        self.btn_fit.clicked.connect(self.view.fit)
        self.view.zoomed.connect(self._show_zoom)
        self.btn_csv.clicked.connect(self.save_csv)
        self.btn_image.clicked.connect(self.save_image)
        self.btn_folder.clicked.connect(self.open_folder)
        self.btn_change.clicked.connect(lambda: self.nav.emit("change", self.stem))
        self.btn_delete.clicked.connect(self.delete)
        store.updated.connect(self._on_updated)

    # -- showing a chart -------------------------------------------------------

    def show_chart(self, entry):
        self.stem = entry.stem
        self.feedback.info("")
        self._fill(entry)
        if entry.ok and entry.png:
            self.view.set_picture(entry.png)

    def _fill(self, entry):
        ok = entry.ok is True
        self.title.setText(entry.display_title)
        self.meta.setText(meta_text(entry))
        self.view.setVisible(ok)
        for widget in self._zoom_controls:
            widget.setVisible(ok)
        self.unavailable.setVisible(not ok)
        self.unavailable.setText(S.CHECKING if not entry.checked else S.PREVIEW_UNAVAILABLE_TEXT)
        self.btn_csv.setEnabled(ok)
        self.btn_image.setEnabled(ok)
        self.btn_change.setVisible(ok)

    def _show_zoom(self, zoom):
        self.zoom_label.setText(f"{zoom:.0%}")

    def _on_updated(self, stem):
        """Refresh when this chart's check result arrives.

        (That happens after a rescan. A file edited in place outside the app is
        not noticed until then: the folder watcher reports charts being added,
        removed or renamed, not content changes.)
        """
        if stem != self.stem:
            return
        entry = self.store.entries.get(stem)
        if entry is None:
            # Only leave if this page is the one on screen: while the trainee
            # is in the wizard, a hidden page must not pull them back to the list.
            if self.isVisible():
                self.nav.emit("list", None)
            return
        self._fill(entry)
        if entry.ok and entry.png:
            self.view.set_picture(entry.png)

    # -- actions ---------------------------------------------------------------

    def save_csv(self):
        entry = self.store.entries.get(self.stem)
        if entry is None:
            return
        if entry.ok:
            self.store.save_csv(entry.stem, lambda r: self.feedback.csv_result(r, entry.csv_path))
        else:
            self.feedback.csv_result({"kind": "unavailable"}, entry.csv_path)

    def save_image(self):
        entry = self.store.entries.get(self.stem)
        if entry is None or not entry.ok:
            return
        default = str(entry.path.with_suffix(".png"))
        path, _ = QFileDialog.getSaveFileName(self, S.IMAGE_DIALOG_TITLE, default, "PNG (*.png)")
        if path:
            self.store.export_png(entry.stem, path, lambda r: self.feedback.png_result(r, path))

    def open_folder(self):
        entry = self.store.entries.get(self.stem)
        if entry is not None:
            sysutil.reveal(entry.path)

    def delete(self):
        entry = self.store.entries.get(self.stem)
        if entry is None:
            return
        if dialogs.confirm(self, S.DELETE_TITLE, S.DELETE_TEXT.format(title=entry.display_title),
                           S.DELETE_YES):
            self.store.delete(entry.stem)
            self.nav.emit("list", None)
