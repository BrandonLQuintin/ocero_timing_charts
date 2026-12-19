"""gui/pages/wizard_page.py: the three-step wizard.

1 説明 → 2 チャットボット → 3 貼り付け. The same wizard also drives 「直す」 and
「変更する」 for an existing chart: step 1 then asks what to request instead of
for a description, and step 3 overwrites that chart's file.

The app's job ends at putting the right text on the clipboard: nothing here
knows or cares which chatbot the trainee uses.
"""

from __future__ import annotations

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QHBoxLayout, QLineEdit, QPlainTextEdit, QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import dialogs, draft, prompts, strings as S
from ..paste_import import extract_code, file_name_text, make_stem
from ..widgets import Feedback, Picture, Stepper, button, discard, label, restyle

# error kinds a chatbot can be asked to repair. Not "worker": that is the
# checking program itself failing to start, which no chatbot can fix.
FIXABLE = ("invalid", "timeout", "render", "crash")


def error_text(entry):
    """The error as it goes into a fix request: Japanese for a timeout, raw otherwise."""
    if entry is None:
        return ""
    return S.TIMEOUT_ERROR_TEXT if entry.kind == "timeout" else entry.error


def hint_for(entry):
    """A Japanese next step for a failed check."""
    if entry.kind == "timeout":
        return S.HINT_TIMEOUT
    if entry.kind == "render":
        return S.HINT_RENDER
    if entry.kind == "worker":
        return S.HINT_WORKER
    if entry.kind == "crash" or entry.kind not in FIXABLE:
        return S.HINT_CRASH
    message = entry.error
    if message.startswith("SyntaxError") or "invalid syntax" in message:
        return S.HINT_SYNTAX
    if "file must define a chart()" in message:
        return S.HINT_NO_CHART
    return S.HINT_INVALID


def _take(layout):
    """Remove every widget from a layout (and its nested layouts), out of the window."""
    while layout.count():
        item = layout.takeAt(0)
        if item.layout() is not None:
            _take(item.layout())
        if item.widget() is not None:
            discard(item.widget())


class WizardPage(QWidget):
    nav = Signal(str, object)

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setObjectName("page")
        self.kind = draft.KIND_NEW
        self.target = ""        # file stem of the chart being fixed / changed
        self.step = 0
        self.result = None      # ChartEntry of the last check
        self._stem = ""         # the chart file this wizard writes to
        self._rules = None
        self._busy = False
        self._done = False      # the last check succeeded: leaving must not save a draft
        self._message_ready = False   # the message for the chatbot could be composed
        self._shown = None      # file version of the result on screen
        self._step1_ready = False   # step 1's widgets exist (they are rebuilt on every start)
        self._request_edited = False   # something was typed into the request box at some point
        self._copied_timer = QTimer(self)
        self._copied_timer.setSingleShot(True)
        self._copied_timer.setInterval(2500)
        self._copied_timer.timeout.connect(lambda: self.copied.setText(""))
        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(400)
        self._draft_timer.timeout.connect(self._save_draft)

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 32, 40, 24)
        root.setSpacing(12)

        top = QHBoxLayout()
        self.btn_back = button(S.BACK_TO_LIST, "link", name="back")
        self.title = label("", "pageTitle")
        top.addWidget(self.btn_back)
        top.addStretch(1)
        root.addLayout(top)
        self.stepper = Stepper(S.STEP_NAMES)
        root.addWidget(self.stepper)
        root.addSpacing(4)

        self.body = QStackedWidget()
        root.addWidget(self.body, 1)
        self.step1_host = QWidget()
        self.step1 = QVBoxLayout(self.step1_host)
        self.step1.setContentsMargins(0, 0, 0, 0)
        self.step1.setSpacing(10)
        self.body.addWidget(self.step1_host)
        self.body.addWidget(self._build_step2())
        self.body.addWidget(self._build_step3())
        root.addWidget(self._build_footer())

        self.btn_back.clicked.connect(self._leave)
        self.btn_prev.clicked.connect(self._on_prev)
        self.btn_next.clicked.connect(self._on_next)
        self.btn_back_to_paste.clicked.connect(self._show_paste)
        store.updated.connect(self._on_store_updated)

    # -- step 1: what to ask the chatbot ---------------------------------------

    def _build_step1_new(self):
        _take(self.step1)
        self.step1.addWidget(label(S.DESC_HEADING, "heading"))
        self.step1.addWidget(label(S.DESC_HINT, "hint"))
        self.desc_box = QPlainTextEdit()
        self.desc_box.setPlaceholderText(S.DESC_PLACEHOLDER)
        self.desc_box.textChanged.connect(self._touch)
        self.step1.addWidget(self.desc_box, 1)

        self.btn_examples = button(S.SHOW_EXAMPLES, "link")
        self.btn_examples.setCheckable(True)
        self.examples = label("\n\n".join(S.EXAMPLES), "example")
        self.examples.setWordWrap(True)
        self.examples.hide()
        self.btn_examples.toggled.connect(self.examples.setVisible)
        self.btn_examples.toggled.connect(
            lambda on: self.btn_examples.setText(S.HIDE_EXAMPLES if on else S.SHOW_EXAMPLES))
        self.step1.addWidget(self.btn_examples)
        self.step1.addWidget(self.examples)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(label(S.NAME_LABEL, "hint"))
        self.name_box = QLineEdit()
        self.name_box.setFixedWidth(260)
        self.name_box.textChanged.connect(self._touch)
        row.addWidget(self.name_box)
        row.addStretch(1)
        self.step1.addLayout(row)
        self.save_as = label("", "hint")
        self.step1.addWidget(self.save_as)
        self.step1.addWidget(label(S.NAME_HINT, "hint"))
        self._step1_built()

    def _build_step1_replace(self):
        _take(self.step1)
        self.step1.addWidget(label(S.REQUEST_HEADING, "heading"))
        entry = self.store.entries.get(self.target)
        title = entry.display_title if entry else self.target
        self.step1.addWidget(label(S.TARGET_LABEL.format(title=title), "hint"))
        self.step1.addSpacing(8)

        self.radio_fix = QRadioButton(S.FIX_RADIO)
        self.radio_change = QRadioButton(S.CHANGE_RADIO)
        entry_kind = entry.kind if entry is not None else ""
        can_fix = entry is not None and entry_kind in FIXABLE
        for radio in (self.radio_fix, self.radio_change):
            radio.toggled.connect(self._touch)
            self.step1.addWidget(radio)
        self.radio_fix.setVisible(can_fix)
        # ask for what the trainee came for; "change" when a fix makes no sense
        default = self.radio_fix if can_fix and self.kind != draft.KIND_CHANGE else self.radio_change
        default.setChecked(True)

        self.request_box = QPlainTextEdit()
        self.request_box.setPlaceholderText(S.CHANGE_PLACEHOLDER)
        self.request_box.setMinimumHeight(150)
        self.request_box.textChanged.connect(self._touch)
        self.step1.addWidget(self.request_box, 1)
        self.request_hint = label(S.REQUEST_REQUIRED, "errorText")
        self.request_hint.hide()
        self.step1.addWidget(self.request_hint)
        self._step1_built()

    # -- step 2: copy the message ----------------------------------------------

    def _build_step2(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(label(S.MESSAGE_HEADING, "heading"))
        lay.addSpacing(6)
        for line in S.MESSAGE_STEPS:
            hint = label(line, "hint")
            hint.setWordWrap(True)
            lay.addWidget(hint)
        lay.addSpacing(8)
        self.message_box = QPlainTextEdit()
        self.message_box.setReadOnly(True)
        lay.addWidget(self.message_box, 1)
        row = QHBoxLayout()
        self.btn_copy = button(S.COPY, "primary")
        self.btn_copy.clicked.connect(self._copy_message)
        self.copied = label("", "copied")
        row.addWidget(self.btn_copy)
        row.addWidget(self.copied)
        row.addStretch(1)
        lay.addLayout(row)
        return page

    # -- step 3: paste the answer, check it ------------------------------------

    def _build_step3(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        self.phase = QStackedWidget()
        lay.addWidget(self.phase, 1)

        paste = QWidget()
        pl = QVBoxLayout(paste)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(10)
        pl.addWidget(label(S.PASTE_HEADING, "heading"))
        self.paste_error = label("", "errorText")
        self.paste_error.setWordWrap(True)
        self.paste_error.hide()
        pl.addWidget(self.paste_error)
        self.code_box = QPlainTextEdit()
        self.code_box.setObjectName("code")
        self.code_box.setPlaceholderText(S.PASTE_PLACEHOLDER)
        self.code_box.textChanged.connect(self._touch)
        pl.addWidget(self.code_box, 1)
        row = QHBoxLayout()
        self.btn_paste = button(S.PASTE)
        self.btn_paste.clicked.connect(self._paste)
        self.btn_clear = button(S.CLEAR, "link")
        self.btn_clear.clicked.connect(self.code_box.clear)
        row.addWidget(self.btn_paste)
        row.addWidget(self.btn_clear)
        row.addStretch(1)
        pl.addLayout(row)
        self.phase.addWidget(paste)

        result = QWidget()
        rl = QVBoxLayout(result)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(12)
        self.result_banner = label("", "banner")
        rl.addWidget(self.result_banner)
        self.result_picture = Picture(960, 380)
        rl.addWidget(self.result_picture)
        self.result_hint = label("", "hint")
        self.result_hint.setWordWrap(True)
        rl.addWidget(self.result_hint)
        self.result_error = QPlainTextEdit()
        self.result_error.setObjectName("code")
        self.result_error.setReadOnly(True)
        self.result_error.setMaximumHeight(110)
        rl.addWidget(self.result_error)
        self.fix_copied = label(S.FIX_COPIED_HINT, "copied")
        self.fix_copied.setWordWrap(True)
        rl.addWidget(self.fix_copied)
        rl.addStretch(1)
        self.csv_feedback = Feedback()
        rl.addWidget(self.csv_feedback)
        self.phase.addWidget(result)
        return page

    def _build_footer(self):
        """One row of buttons at the bottom. It shows either the step buttons
        (戻る / 次へ) or, after a check, the result buttons, in the same place."""
        self.footer = QStackedWidget()

        steps = QWidget()
        row = QHBoxLayout(steps)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.btn_prev = button(S.BACK)
        self.btn_next = button(S.NEXT, "primary")
        row.addWidget(self.btn_prev)
        row.addStretch(1)
        row.addWidget(self.btn_next)
        self.footer.addWidget(steps)

        done = QWidget()
        row = QHBoxLayout(done)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.btn_back_to_paste = button(S.BACK_TO_PASTE)
        self.btn_copy_fix = button(S.COPY_FIX, "primary")
        self.btn_copy_fix.clicked.connect(self._copy_fix)
        self.btn_show_preview = button(S.SHOW_PREVIEW)
        self.btn_show_preview.clicked.connect(
            lambda: self.nav.emit("preview", self._stem or self.target))
        self.btn_save_csv = button(S.SAVE_CSV)
        self.btn_save_csv.clicked.connect(self._save_csv)
        self.btn_to_list = button(S.TO_LIST, "link")
        self.btn_to_list.clicked.connect(self._leave)
        row.addWidget(self.btn_back_to_paste)
        row.addStretch(1)
        for widget in (self.btn_copy_fix, self.btn_show_preview, self.btn_save_csv, self.btn_to_list):
            row.addWidget(widget)
        self.footer.addWidget(done)
        return self.footer

    # -- starting points -------------------------------------------------------

    def start_new(self):
        saved = self.store.draft
        self._begin(draft.KIND_NEW, "")
        self.title.setText(S.WIZARD_TITLE_NEW)
        self._build_step1_new()
        if saved.kind == draft.KIND_NEW:
            self._stem = saved.stem   # an earlier attempt already chose a file
            self.desc_box.setPlainText(saved.description)
            self.name_box.setText(saved.name)
            self.code_box.setPlainText(saved.code)
        self._touch()
        self.goto(0)

    def start_replace(self, stem, kind):
        if kind not in (draft.KIND_FIX, draft.KIND_CHANGE):
            kind = draft.KIND_CHANGE
        saved = self.store.draft
        self._begin(kind, stem)
        self.title.setText(S.WIZARD_TITLE_REPLACE)
        self._build_step1_replace()
        if saved.kind == kind and saved.target == stem:
            self.request_box.setPlainText(saved.request)
            self.code_box.setPlainText(saved.code)
        self.goto(0)

    def resume(self):
        """Continue the unfinished wizard shown on the list."""
        saved = self.store.draft
        if saved.kind == draft.KIND_NEW or saved.target not in self.store.entries:
            self.start_new()
        else:
            self.start_replace(saved.target, saved.kind)

    def _begin(self, kind, target):
        self.kind, self.target = kind, target
        self._stem = ""
        self.result = None
        self._shown = None
        self._busy = False
        self._done = False
        self._message_ready = False
        self._step1_ready = False
        self._request_edited = False
        self._draft_timer.stop()
        self.code_box.clear()
        self.phase.setCurrentIndex(0)
        self.paste_error.hide()
        self.btn_back_to_paste.setVisible(True)

    def _step1_built(self):
        """Call when step 1's widgets exist: refresh them and allow edits to be handled."""
        self._step1_ready = True
        self._touch()

    def goto(self, step):
        self.step = step
        self.stepper.set_current(step)
        self.body.setCurrentIndex(step)
        self._update_footer()

    @property
    def in_result(self):
        return self.step == 2 and self.phase.currentIndex() == 1

    # -- moving around ---------------------------------------------------------

    def _mode(self):
        """What the trainee is asking the chatbot: fix, change, or a new chart.

        The radio buttons win over how the wizard was opened: someone who came
        through 「直す」 and then ticks 「内容を変える」 wants a change.
        """
        if self.kind == draft.KIND_NEW or not self._step1_ready:
            return self.kind
        return draft.KIND_FIX if self.radio_fix.isChecked() else draft.KIND_CHANGE

    def _step1_valid(self):
        if self.kind == draft.KIND_NEW:
            return bool(self.desc_box.toPlainText().strip())
        return self._mode() == draft.KIND_FIX or bool(self.request_box.toPlainText().strip())

    def _update_footer(self):
        self.footer.setCurrentIndex(1 if self.in_result else 0)
        if self.in_result:
            return
        if self.step == 2:
            self.btn_next.setText(S.CHECKING if self._busy else S.CHECK)
            self.btn_next.setEnabled(not self._busy)
        else:
            self.btn_next.setText(S.NEXT)
            if self.step == 0:
                # _step1_valid() reads step 1's widgets, which are rebuilt on every start
                self.btn_next.setEnabled(self._step1_ready and self._step1_valid())
            else:
                # no rules file means there is no message worth pasting
                self.btn_next.setEnabled(self._message_ready)
                self.btn_copy.setEnabled(self._message_ready)

    def _touch(self, *_):
        """Any edit: refresh buttons and the file-name preview, and arm the draft save."""
        self._update_footer()
        if not self._step1_ready:
            return   # step 1 is still being (re)built
        if self.kind == draft.KIND_NEW:
            # Once a first attempt has chosen a file, later attempts improve
            # that same file: the name is locked, and the label says so.
            self.name_box.setReadOnly(bool(self._stem))
            if self._stem:
                self.save_as.setText(S.SAVE_AS_LOCKED.format(name=self._stem + ".py"))
            else:
                self.save_as.setText(S.SAVE_AS.format(name=file_name_text(self.name_box.text())))
        else:
            # the request box only makes sense for 「内容を変える」
            change = self._mode() == draft.KIND_CHANGE
            self.request_box.setVisible(change)
            typed = bool(self.request_box.toPlainText().strip())
            self._request_edited = self._request_edited or typed
            # nudge only someone who wrote something and then removed it again:
            # a trainee who has not started yet has the placeholder to guide them
            self.request_hint.setVisible(change and self._request_edited and not typed)
        self._draft_timer.start()

    def _on_next(self):
        self._draft_timer.stop()
        self._save_draft()
        if self.step == 0:
            self.goto(1)
            self._show_message()
        elif self.step == 1:
            self.goto(2)
        else:
            self._check()

    def _on_prev(self):
        if self.step == 0:
            self._leave()
        else:
            self.goto(self.step - 1)

    def _leave(self):
        self._draft_timer.stop()
        self._save_draft()
        self.nav.emit("list", None)

    def _show_paste(self):
        self._done = False   # back at the paste screen: this is a new attempt
        self.phase.setCurrentIndex(0)
        self.paste_error.hide()
        self._update_footer()

    def _save_draft(self):
        """Keep unfinished work so it can be resumed from the list later."""
        if self._done:
            return
        mode = self._mode()
        if mode == draft.KIND_NEW:
            value = draft.Draft(kind=draft.KIND_NEW, stem=self._stem,
                                description=self.desc_box.toPlainText(),
                                name=self.name_box.text(), code=self.code_box.toPlainText())
        else:
            value = draft.Draft(kind=mode, target=self.target,
                                request=self.request_box.toPlainText(),
                                code=self.code_box.toPlainText())
        if value.is_empty():
            # Only clear a draft that belongs to this wizard session. An
            # unfinished fix of another chart must survive "make a new chart".
            current = self.store.draft
            same_chart = (mode == draft.KIND_NEW and current.kind == draft.KIND_NEW) or \
                (mode != draft.KIND_NEW and current.target == self.target)
            if same_chart:
                self.store.clear_draft()
            return
        self.store.save_draft(value)

    # -- step 2 ----------------------------------------------------------------

    def _rules_or_warn(self):
        if self._rules is None:
            self._rules = prompts.load_rules()   # raises OSError if chatbot.ja.md is missing
        return self._rules

    def _compose(self):
        mode = self._mode()
        if mode == draft.KIND_NEW:
            return prompts.new_chart_message(self.desc_box.toPlainText(), self._rules_or_warn())
        code = self.store.read_source(self.target)
        if mode == draft.KIND_FIX:
            return prompts.fix_message(code, error_text(self.store.entries.get(self.target)),
                                       self._rules_or_warn())
        return prompts.change_message(code, self.request_box.toPlainText(), self._rules_or_warn())

    def _show_message(self):
        self.copied.setText("")
        self._message_ready = False
        try:
            self.message_box.setPlainText(self._compose())
            self._message_ready = True
        except OSError:
            self.message_box.setPlainText(S.RULES_MISSING)
        self._update_footer()

    def _copy_message(self):
        QGuiApplication.clipboard().setText(self.message_box.toPlainText())
        self.copied.setText(S.COPIED)
        self._copied_timer.start()

    # -- step 3 ----------------------------------------------------------------

    def _paste(self):
        text = QGuiApplication.clipboard().text()
        if not text.strip():
            self.paste_error.setText(S.CLIPBOARD_EMPTY)
            self.paste_error.show()
            return
        self.paste_error.hide()
        self.code_box.setPlainText(text)
        self.code_box.setFocus()

    def _check(self):
        if self._busy:
            return
        code = extract_code(self.code_box.toPlainText())
        if code is None:
            self.paste_error.setText(S.NO_CODE)
            self.paste_error.show()
            return
        self.paste_error.hide()
        if self.kind == draft.KIND_NEW and not self._stem:
            stem = make_stem(self.name_box.text())
            # ask the disk, not the in-memory index: a file dropped into the folder
            # a moment ago must count as taken too
            if self.store.source_path(stem).exists() and not dialogs.confirm(
                    self, S.OVERWRITE_TITLE, S.OVERWRITE_TEXT.format(name=stem), S.OVERWRITE_YES):
                return
            self._stem = stem
            self._touch()   # locks the name field and updates the 保存先 label
        stem = self._stem or self.target
        try:
            self.store.save_source(stem, code)
        except OSError as exc:
            self.paste_error.setText(S.SAVE_FAILED.format(error=exc.strerror or exc))
            self.paste_error.show()
            return
        self._save_draft()
        self.store.scan()
        self._set_busy(True)
        self.store.check(stem, on_done=self._checked)

    def _set_busy(self, busy):
        self._busy = busy
        self._update_footer()

    def _checked(self, entry):
        self._set_busy(False)
        if entry is None or not entry.checked:
            self._show_paste()    # vanished or changed while we looked: try again
            return
        self.result = entry
        self._stem = entry.stem   # later attempts and the result buttons use this file
        self._shown = entry.version
        ok = entry.ok is True
        self.result_banner.setObjectName("bannerOk" if ok else "bannerError")
        restyle(self.result_banner)
        self.result_banner.setText(S.SUCCESS_TITLE if ok else S.ERROR_TITLE)
        self.result_picture.set_picture(entry.png if ok else None)
        self.result_hint.setText("" if ok else hint_for(entry))
        self.result_hint.setVisible(not ok)
        self.result_error.setVisible(not ok)
        if not ok:
            self.result_error.setPlainText(entry.error)
        self.btn_copy_fix.setVisible(not ok and entry.kind in FIXABLE)
        self.fix_copied.hide()
        self.btn_show_preview.setVisible(ok)
        self.btn_save_csv.setVisible(ok)
        # After a success there is nothing to go back for: going back and
        # leaving would bring a finished chart back as an "unfinished" draft.
        self.btn_back_to_paste.setVisible(not ok)
        self.csv_feedback.info("")
        if ok:
            self._done = True
            self.store.clear_draft()
        self.phase.setCurrentIndex(1)
        self._update_footer()

    def _copy_fix(self):
        """Put a complete fix request on the clipboard (rules + error + current code)."""
        try:
            message = prompts.fix_message(
                self.store.read_source(self._stem or self.target), error_text(self.result),
                self._rules_or_warn())
        except OSError:
            dialogs.warn(self, S.CODE_TITLE, S.RULES_MISSING)
            return
        QGuiApplication.clipboard().setText(message)
        self.fix_copied.show()

    def _save_csv(self):
        entry = self.store.entries.get(self._stem or self.target)
        if entry is None:
            return
        self.store.save_csv(entry.stem, lambda r: self.csv_feedback.csv_result(r, entry.csv_path))

    def _on_store_updated(self, stem):
        """Show the new state if the chart on screen changed (e.g. after a rescan)."""
        if not self.in_result or stem != self._stem:
            return
        entry = self.store.entries.get(stem)
        if entry is not None and entry.checked and entry.version != self._shown:
            self._checked(entry)
