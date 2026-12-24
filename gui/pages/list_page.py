"""gui/pages/list_page.py: the list of saved charts.

One card per chart file in timing_charts/, plus a card for an unfinished
wizard (always on top). The charts are in the order the store sorts them:
newest first, or oldest first, or by name either way. A chart that fails its
check becomes a red card with a 「直す」 button instead of a dead ✗.

Charts can also come out of an Excel file (「Excelから読み込む」): the code in
cell Q10 of each sheet, one chart per sheet.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, QStandardPaths, Signal
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QMenu, QScrollArea, QSizePolicy, QStackedWidget, QToolButton,
    QVBoxLayout, QWidget,
)

from .. import dialogs, draft, strings as S, sysutil
from ..widgets import CodeDialog, Feedback, SortControl, Thumb, button, discard, label, restyle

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


def _summary(text, limit=90):
    line = " ".join((text or "").split())
    return line if len(line) <= limit else line[:limit] + "…"


def _plain_tool_tip(text):
    """A tool tip that shows text as it is. A tool tip that merely looks like
    HTML is drawn as HTML, and chart titles and errors may contain '<'."""
    return "<qt>" + html.escape(text).replace("\n", "<br/>") + "</qt>"


class _ElidingCard:
    """Shared by the cards of the list: text lines that take the width left
    over next to the fixed parts (thumbnail, buttons), elided to it when they
    do not fit.

    A long title, or a long unfinished description, used to make its card
    wider than the window, which pushed the buttons on its right out of view.
    The whole text is the line's tool tip when it is elided.
    """

    def _init_lines(self, lines):
        """lines: (key, label, how to elide), set by the card."""
        self._lines = lines
        self._full = {}            # what the lines say in full, before anything is elided
        for _key, widget, _mode in lines:
            widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def _fixed_parts(self):
        """The widgets whose width is not negotiable."""
        return []

    def _fit_texts(self):
        """Show as much of each line as fits.

        In full until the card has been shown: until the layout has given it
        its width there is nothing to fit, and an elided "timingchart…" would
        stand in for a title that is on its way. The fixed parts are measured
        by their size hint, which is the same before and after the layout runs.
        """
        available = None
        if self.isVisible():
            row = self.layout()
            margins = row.contentsMargins()
            parts = [widget for widget in self._fixed_parts() if not widget.isHidden()]
            used = (margins.left() + margins.right() + row.spacing() * (1 + len(parts))
                    + sum(widget.sizeHint().width() for widget in parts))
            available = max(self.contentsRect().width() - used, 80)
        for key, widget, mode in self._lines:
            full = self._full.get(key, "")
            shown = full if available is None else widget.fontMetrics().elidedText(full, mode, available)
            if widget.text() != shown:         # setting the same text again would only ask for a new layout
                widget.setText(shown)
            widget.setToolTip("" if shown == full else _plain_tool_tip(full))

    def showEvent(self, event):
        super().showEvent(event)
        self._fit_texts()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_texts()


class ChartCard(_ElidingCard, QFrame):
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
        # The file name is elided in the middle: its end is what tells two charts apart.
        self._init_lines((
            ("title", self.title, Qt.TextElideMode.ElideRight),
            ("file_name", self.file_name, Qt.TextElideMode.ElideMiddle),
            ("meta", self.meta, Qt.TextElideMode.ElideRight),
            ("error", self.error, Qt.TextElideMode.ElideMiddle),
        ))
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

    def _fixed_parts(self):
        return [self.thumb, self.btn_preview, self.btn_csv, self.btn_fix, self.more]

    def refresh(self, entry):
        broken = entry.checked and not entry.ok
        self._openable = entry.ok is True
        self.setObjectName("cardError" if broken else "card")
        restyle(self)
        self.setCursor(Qt.CursorShape.PointingHandCursor if self._openable
                       else Qt.CursorShape.ArrowCursor)
        self._full["title"] = entry.display_title
        # The file name sits under the title. When the title is unknown (the
        # chart failed its check) the title already is the file name, so the
        # line would only repeat it.
        self._full["file_name"] = entry.path.name
        self.file_name.setVisible(bool(entry.title))
        self._full["meta"] = meta_text(entry)
        self._full["error"] = entry.error if broken else ""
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
        self._fit_texts()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._openable:
            self.activated.emit(self.stem)
        super().mouseReleaseEvent(event)


class DraftCard(_ElidingCard, QFrame):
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
        self.kind = label("", "meta")
        self.summary = label("", "status")
        # An unfinished description can be as long as a trainee likes: it must
        # not push 「続きから始める」 and 「やめる」 out of the window.
        self._init_lines((
            ("kind", self.kind, Qt.TextElideMode.ElideRight),
            ("summary", self.summary, Qt.TextElideMode.ElideRight),
        ))
        self._full["kind"] = _DRAFT_TEXT.get(value.kind, S.DRAFT_TEXT_NEW)
        self._full["summary"] = _summary(value.description or value.request, limit=300)
        self.summary.setVisible(bool(self._full["summary"]))
        text.addWidget(self.kind)
        text.addWidget(self.summary)
        row.addLayout(text, 1)
        self.btn_resume = button(S.RESUME, "primary")
        self.btn_resume.clicked.connect(lambda: self.action.emit("resume", ""))
        self.btn_discard = button(S.DISCARD, "danger")
        self.btn_discard.clicked.connect(lambda: self.action.emit("discard", ""))
        row.addWidget(self.btn_resume, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.btn_discard, 0, Qt.AlignmentFlag.AlignVCenter)

    def _fixed_parts(self):
        return [self.btn_resume, self.btn_discard]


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
        self.btn_new = button(S.NEW_CHART, "primary")
        self.btn_new.clicked.connect(lambda: self.nav.emit("new", None))
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.btn_new)
        root.addLayout(head)
        self.subtitle = label(S.LIST_SUBTITLE, "subtitle")
        root.addWidget(self.subtitle)

        # Under the title: the order of the list, and what else the list offers.
        # The folder is not obvious for someone running the exe (it is under
        # %LOCALAPPDATA% then), so it is one click away here.
        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.sort = SortControl(store.sort_key, store.sort_descending)
        self.sort.changed.connect(store.set_sort)
        self.sort.changed.connect(self._sorted)      # after the store's: the cards are in the new order
        self.btn_import = button(S.IMPORT_EXCEL, "link")
        self.btn_import.clicked.connect(self.import_excel)
        self.btn_folder = button(S.OPEN_FOLDER, "link")
        self.btn_folder.clicked.connect(self.open_folder)
        tools.addWidget(self.sort)
        tools.addStretch(1)
        tools.addWidget(self.btn_import)
        tools.addWidget(self.btn_folder)
        root.addLayout(tools)
        root.addSpacing(8)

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
        self._importing = False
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
        # The two ways to a first chart, as wide as each other.
        btn = button(S.NEW_CHART, "primary")
        btn.setMinimumWidth(200)
        btn.clicked.connect(lambda: self.nav.emit("new", None))
        lay.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(6)
        # An empty list is where someone with a workbook of charts starts.
        self.btn_import_empty = button(S.IMPORT_EXCEL)
        self.btn_import_empty.setMinimumWidth(200)
        self.btn_import_empty.clicked.connect(self.import_excel)
        lay.addWidget(self.btn_import_empty, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch(1)
        return page

    def _sorted(self, _key, _descending):
        """A new order is read from the top, not from wherever the list was scrolled to."""
        self.scroll.verticalScrollBar().setValue(0)

    # -- keeping the cards in step with the store ------------------------------

    def rebuild(self):
        """Bring the cards in line with the folder, the draft and the sort.

        When the same charts are simply re-scanned in the same order (coming
        back to the list, a CSV being saved, ...) the existing cards are
        refreshed in place, so nothing flickers. Cards are rebuilt only when
        the set of charts changes or they have to change places: after a
        sort, the cards are moved rather than rebuilt (see _reorder).
        """
        self.sort.show_sort(self.store.sort_key, self.store.sort_descending)   # the store decides
        entries = self.store.sorted_entries()
        stems = [entry.stem for entry in entries]
        source = None if self.store.draft.is_empty() else self.store.draft
        same_draft = source == self._draft_source
        if stems == list(self._chart_cards) and same_draft:
            for entry in entries:
                self._chart_cards[entry.stem].refresh(entry)
            return
        if same_draft and stems and set(stems) == set(self._chart_cards):
            self._reorder(entries)                  # the same charts in another order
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

    def _reorder(self, entries):
        """Move the existing cards into the given order, instead of making them
        all over again. The draft card stays on top, where it was put."""
        cards = self._chart_cards
        for card in cards.values():
            self.cards.removeWidget(card)
        self._chart_cards = {entry.stem: cards[entry.stem] for entry in entries}
        for card in self._chart_cards.values():
            self._insert(card)

    def _insert(self, card):
        # before the trailing stretch, so cards stack from the top
        self.cards.insertWidget(self.cards.count() - 1, card)

    def update_chart(self, stem):
        """One chart's check result arrived: refresh its card and, in 「名前」
        order, move it where its title (known only now) belongs.

        Until a chart is checked its "name" is its file name, which sorts
        between the Latin and the kana titles: every chart brought in from
        Excel starts out that way.
        """
        card = self._chart_cards.get(stem)
        entry = self.store.entries.get(stem)
        if card is None or entry is None:
            return
        card.refresh(entry)
        entries = self.store.sorted_entries()
        if [e.stem for e in entries] != list(self._chart_cards):
            self._reorder(entries)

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

    def import_excel(self):
        """「Excelから読み込む」: pick a workbook; its sheets become charts."""
        if self._importing:
            return
        start = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        path, _ = QFileDialog.getOpenFileName(self, S.EXCEL_DIALOG_TITLE, start, S.EXCEL_FILE_FILTER)
        if not path:
            return
        self._set_importing(True)
        self.feedback.info(S.EXCEL_READING)
        self.store.import_workbook(path, self._imported)

    def _imported(self, result):
        self._set_importing(False)
        self.feedback.excel_result(result)

    def _set_importing(self, busy):
        """One import at a time: the buttons wait until it is over."""
        self._importing = busy
        for widget in (self.btn_import, self.btn_import_empty):
            widget.setEnabled(not busy)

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
