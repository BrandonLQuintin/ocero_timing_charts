"""gui/pages/list_page.py: the list of saved charts.

One card per chart file in timing_charts/, newest first, plus a card for an
unfinished wizard. A chart that fails its check becomes a red card with a
「直す」 button instead of a dead ✗.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QMenu, QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from .. import dialogs, draft, strings as S, sysutil
from ..widgets import CodeDialog, Feedback, Thumb, button, discard, label, restyle

_DRAFT_TEXT = {
    draft.KIND_NEW: S.DRAFT_TEXT_NEW,
    draft.KIND_FIX: S.DRAFT_TEXT_FIX,
    draft.KIND_CHANGE: S.DRAFT_TEXT_CHANGE,
}


def meta_text(entry):
    """The grey line under a card title."""
    if not entry.checked:
        return S.CHECKING
    if entry.ok:
        return S.CARD_META.format(signals=entry.signals, span=entry.span, date=entry.date_text)
    return entry.date_text


def _elide(widget, text, width):
    return widget.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, width)


def _summary(text, limit=90):
    line = " ".join((text or "").split())
    return line if len(line) <= limit else line[:limit] + "…"


class ChartCard(QFrame):
    activated = Signal(str)     # the card itself was clicked
    action = Signal(str, str)   # (what to do, file stem)

    def __init__(self, entry, parent=None):
        super().__init__(parent)
        self.stem = entry.stem
        self._openable = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 16, 20, 16)
        row.setSpacing(20)

        self.thumb = Thumb()
        row.addWidget(self.thumb, 0, Qt.AlignmentFlag.AlignVCenter)

        text = QVBoxLayout()
        text.setSpacing(3)
        self.title = label("", "cardTitle")
        self.file_name = label("", "fileName")
        self.meta = label("", "meta")
        self.error = label("", "errorText")
        text.addWidget(self.title)
        text.addWidget(self.file_name)
        text.addWidget(self.meta)
        text.addWidget(self.error)
        row.addLayout(text, 1)

        def wants(what):
            return lambda: self.action.emit(what, self.stem)

        self.btn_preview = button(S.PREVIEW)
        self.btn_preview.clicked.connect(wants("open"))
        self.btn_csv = button(S.SAVE_CSV)
        self.btn_csv.clicked.connect(wants("csv"))
        self.btn_fix = button(S.FIX, "primary")
        self.btn_fix.clicked.connect(wants("fix"))

        self.more = QToolButton()
        self.more.setObjectName("more")
        self.more.setText(S.MORE)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.more)
        self.act_change = menu.addAction(S.CHANGE)
        self.act_change.triggered.connect(wants("change"))
        self.act_code = menu.addAction(S.SHOW_CODE)
        self.act_code.triggered.connect(wants("code"))
        self.act_folder = menu.addAction(S.OPEN_FOLDER)
        self.act_folder.triggered.connect(wants("folder"))
        menu.addSeparator()
        self.act_delete = menu.addAction(S.DELETE)
        self.act_delete.triggered.connect(wants("delete"))
        self.more.setMenu(menu)

        for widget in (self.btn_preview, self.btn_csv, self.btn_fix, self.more):
            row.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        self.refresh(entry)

    def refresh(self, entry):
        broken = entry.checked and not entry.ok
        self._openable = entry.ok is True
        self.setObjectName("cardError" if broken else "card")
        restyle(self)
        self.setCursor(Qt.CursorShape.PointingHandCursor if self._openable
                       else Qt.CursorShape.ArrowCursor)
        self.title.setText(entry.display_title)
        # The file name sits under the title. When the title is unknown (the
        # chart failed its check) the title already is the file name, so the
        # line would only repeat it.
        self.file_name.setText(entry.path.name)
        self.file_name.setVisible(bool(entry.title))
        self.meta.setText(meta_text(entry))
        self.error.setText(_elide(self.error, entry.error, 520) if broken else "")
        self.error.setVisible(broken)
        self.thumb.set_picture(
            entry.png if self._openable and entry.png else None,
            S.CHECKING if not entry.checked else S.NO_IMAGE,
        )
        self.btn_fix.setVisible(broken)
        self.btn_preview.setVisible(not broken)
        self.btn_csv.setVisible(not broken)
        self.btn_csv.setEnabled(self._openable)
        self.act_change.setVisible(self._openable)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._openable:
            self.activated.emit(self.stem)
        super().mouseReleaseEvent(event)


class DraftCard(QFrame):
    action = Signal(str, str)

    def __init__(self, value, parent=None):
        super().__init__(parent)
        self.value = value
        self.setObjectName("cardDraft")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 16, 20, 16)
        row.setSpacing(20)
        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(label(S.DRAFT_TITLE, "cardTitle"))
        text.addWidget(label(_DRAFT_TEXT.get(value.kind, S.DRAFT_TEXT_NEW), "meta"))
        summary = _summary(value.description or value.request, limit=110)
        if summary:
            text.addWidget(label(summary, "status"))
        row.addLayout(text, 1)
        btn_resume = button(S.RESUME, "primary")
        btn_resume.clicked.connect(lambda: self.action.emit("resume", ""))
        btn_discard = button(S.DISCARD, "danger")
        btn_discard.clicked.connect(lambda: self.action.emit("discard", ""))
        row.addWidget(btn_resume, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(btn_discard, 0, Qt.AlignmentFlag.AlignVCenter)


class ListPage(QWidget):
    nav = Signal(str, object)

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setObjectName("page")
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(16)
        self.title = label(S.LIST_TITLE, "pageTitle")
        # The folder is not obvious for someone running the exe (it is under
        # %LOCALAPPDATA% then), so it is one click away here.
        self.btn_folder = button(S.OPEN_FOLDER, "link")
        self.btn_folder.clicked.connect(self.open_folder)
        self.btn_new = button(S.NEW_CHART, "primary")
        self.btn_new.clicked.connect(lambda: self.nav.emit("new", None))
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.btn_folder)
        head.addWidget(self.btn_new)
        root.addLayout(head)
        self.subtitle = label(S.LIST_SUBTITLE, "subtitle")
        root.addWidget(self.subtitle)
        root.addSpacing(14)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.stack.addWidget(self._build_empty())

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        host.setObjectName("cardsHost")
        host.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.cards = QVBoxLayout(host)
        self.cards.setContentsMargins(0, 0, 8, 0)
        self.cards.setSpacing(12)
        self.cards.addStretch(1)
        self.scroll.setWidget(host)
        self.stack.addWidget(self.scroll)

        self.feedback = Feedback()
        root.addWidget(self.feedback)

        self._chart_cards = {}
        self._draft_card = None
        self._draft_source = None
        store.changed.connect(self.rebuild)
        store.updated.connect(self.update_chart)
        self.rebuild()

    def _build_empty(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addStretch(1)
        for widget in (label(S.EMPTY_TITLE, "heading"), label(S.EMPTY_TEXT, "subtitle")):
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(widget)
        lay.addSpacing(18)
        btn = button(S.NEW_CHART, "primary")
        btn.clicked.connect(lambda: self.nav.emit("new", None))
        lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch(1)
        return page

    # -- keeping the cards in step with the store ------------------------------

    def rebuild(self):
        """Bring the cards in line with the folder and the draft.

        When the same charts are simply re-scanned (coming back to the list, a
        CSV being saved, ...) the existing cards are refreshed in place, so
        nothing flickers. Cards are rebuilt only when the set of charts changes.
        """
        entries = self.store.sorted_entries()
        source = None if self.store.draft.is_empty() else self.store.draft
        same_draft = source == self._draft_source
        if [entry.stem for entry in entries] == list(self._chart_cards) and same_draft:
            for entry in entries:
                self._chart_cards[entry.stem].refresh(entry)
            return

        for card in list(self._chart_cards.values()) + [self._draft_card]:
            if card is not None:
                self.cards.removeWidget(card)
                discard(card)
        self._chart_cards = {}
        self._draft_card, self._draft_source = None, source

        if source is not None:
            self._draft_card = DraftCard(source)
            self._draft_card.action.connect(self._draft_action)
            self._insert(self._draft_card)

        for entry in entries:
            card = ChartCard(entry)
            card.activated.connect(lambda stem: self.nav.emit("preview", stem))
            card.action.connect(self.chart_action)
            self._chart_cards[entry.stem] = card
            self._insert(card)

        self.stack.setCurrentIndex(1 if (self._chart_cards or self._draft_card) else 0)

    def _insert(self, card):
        # before the trailing stretch, so cards stack from the top
        self.cards.insertWidget(self.cards.count() - 1, card)

    def update_chart(self, stem):
        """One chart's check result arrived: refresh just its card."""
        card = self._chart_cards.get(stem)
        entry = self.store.entries.get(stem)
        if card is not None and entry is not None:
            card.refresh(entry)

    # -- actions ---------------------------------------------------------------

    def chart_action(self, what, stem):
        if what == "open":
            self.nav.emit("preview", stem)
            return
        entry = self.store.entries.get(stem)
        if entry is None:
            return
        if what == "csv":
            self.save_csv(entry)
        elif what in ("fix", "change"):
            self.nav.emit(what, stem)
        elif what == "code":
            CodeDialog(self.store.read_source(stem), self).exec()
        elif what == "folder":
            sysutil.reveal(entry.path)
        elif what == "delete":
            self.delete(entry)

    def open_folder(self):
        try:
            sysutil.open_path(self.store.dir)
        except OSError:   # e.g. Windows has no file manager associated with folders
            self.feedback.error(S.FOLDER_OPEN_FAILED.format(path=self.store.dir))

    def _draft_action(self, what, _stem=""):
        if what == "resume":
            self.nav.emit("resume", None)
        elif what == "discard":
            self.store.clear_draft()
            self.rebuild()

    def save_csv(self, entry):
        if entry.ok:
            self.store.save_csv(entry.stem, lambda r: self.feedback.csv_result(r, entry.csv_path))
        else:
            self.feedback.csv_result({"kind": "unavailable"}, entry.csv_path)

    def delete(self, entry):
        title = entry.display_title
        if not dialogs.confirm(self, S.DELETE_TITLE, S.DELETE_TEXT.format(title=title), S.DELETE_YES):
            return
        self.store.delete(entry.stem)
        self.feedback.info("")
