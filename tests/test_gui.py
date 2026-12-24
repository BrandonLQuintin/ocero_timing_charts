"""The window itself, driven headlessly through the whole workflow.

Widgets are clicked with Qt's test interface and the clipboard is used for
real, so these follow the same path a trainee's mouse does.
"""

import os
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QLabel, QLineEdit, QWidget

from chart_samples import (
    BROKEN_SYNTAX, FENCED, JP, LETTERS, OFF_GRID, SINE, SLOW, STEPPED, WITH_PROSE, chart_named, write_chart,
    write_workbook,
)
from conftest import settled, spin, wait_until
from gui import draft, strings as S
from gui.widgets import SortControl

NEW_CHART = "timingchart_my_chart"


def click(widget):
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)


def clipboard():
    return QGuiApplication.clipboard()


def start_new(window, description="クロックと sin の比較", name="My Chart"):
    window.route("new", None)
    wizard = window.wizard_page
    wizard.desc_box.setPlainText(description)
    wizard.name_box.setText(name)
    return wizard


def go_paste(window, text_on_clipboard):
    """Walk the wizard to step 3 with `text` on the clipboard, as if copied from a chatbot."""
    wizard = window.wizard_page
    click(wizard.btn_next)      # 説明 → チャットボット
    click(wizard.btn_next)      # チャットボット → 貼り付け
    clipboard().setText(text_on_clipboard)
    click(wizard.btn_paste)
    return wizard


def check_pasted(qapp, window):
    """Press 「チェックする」 and wait for the result panel."""
    wizard = window.wizard_page
    click(wizard.btn_next)
    wait_until(qapp, lambda: wizard.phase.currentIndex() == 1 and not wizard._busy)
    return wizard


def chart_files(charts_dir):
    return sorted(p.name for p in charts_dir.glob("timingchart_*.py"))


def page(window):
    return window.stack.currentWidget()


def texts(widget):
    return " ".join(label.text() for label in widget.findChildren(QLabel))


# -- list page -----------------------------------------------------------------


def test_an_empty_folder_shows_the_empty_state(window):
    assert page(window) is window.list_page
    assert window.list_page.stack.currentIndex() == 0
    assert S.EMPTY_TITLE in texts(window.list_page)


def test_the_window_title_names_the_version(window):
    from gui import __version__
    assert window.windowTitle() == f"{S.APP_NAME} {__version__}"


def test_the_list_opens_the_charts_folder(window, charts_dir, no_file_opening):
    """Charts live under %LOCALAPPDATA% for someone running the exe: the folder
    must be one click away, also while it is still empty."""
    click(window.list_page.btn_folder)
    assert no_file_opening == [charts_dir]
    assert window.list_page.btn_folder.text() == S.OPEN_FOLDER


def test_a_charts_folder_that_cannot_be_opened_is_reported(window, monkeypatch):
    import gui.sysutil as sysutil

    def denied(path):
        raise OSError("no file manager")

    monkeypatch.setattr(sysutil, "open_path", denied)
    window.list_page.open_folder()
    feedback = window.list_page.feedback
    assert feedback.text.text() == S.FOLDER_OPEN_FAILED.format(path=window.store.dir)
    assert feedback.text.objectName() == "statusError" and feedback.btn_open.isHidden()


def test_charts_appear_as_cards_newest_first(qapp, window, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    write_chart(charts_dir, "jp", JP)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    cards = window.list_page._chart_cards
    # jp was written last, so it is the newest and comes first
    assert [card.title.text() for card in cards.values()] == ["アームレストECU 起動・操作", "Sine vs clock"]
    assert "2 信号" in cards["timingchart_sine"].meta.text()
    assert "0〜0.1 秒" in cards["timingchart_sine"].meta.text()
    assert window.list_page.stack.currentIndex() == 1


def test_each_card_shows_its_file_name_under_the_title(qapp, window, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    write_chart(charts_dir, "broken", BROKEN_SYNTAX)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    cards = window.list_page._chart_cards
    good = cards["timingchart_sine"]
    assert good.title.text() == "Sine vs clock"
    assert good.file_name.text() == "timingchart_sine.py" and not good.file_name.isHidden()
    # a chart that failed has no title: the file name is the title there
    broken = cards["timingchart_broken"]
    assert broken.title.text() == "timingchart_broken" and broken.file_name.isHidden()


def test_a_broken_chart_is_a_red_card_with_a_fix_button(qapp, window, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    write_chart(charts_dir, "broken", BROKEN_SYNTAX)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    card = window.list_page._chart_cards["timingchart_broken"]
    assert card.objectName() == "cardError"
    assert not card.btn_fix.isHidden() and card.btn_preview.isHidden() and card.btn_csv.isHidden()
    assert "SyntaxError" in card.error.text()
    good = window.list_page._chart_cards["timingchart_sine"]
    assert good.objectName() == "card" and not good.btn_csv.isHidden()


def test_clicking_a_card_opens_the_preview(qapp, window, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    click(window.list_page._chart_cards["timingchart_sine"])
    assert page(window) is window.preview_page
    assert window.preview_page.title.text() == "Sine vs clock"


def test_a_chart_added_while_the_window_is_open_shows_up_by_itself(qapp, window, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    write_chart(charts_dir, "jp", JP)
    wait_until(qapp, lambda: "timingchart_jp" in window.list_page._chart_cards
               and window.list_page._chart_cards["timingchart_jp"].title.text() != "timingchart_jp")
    assert window.list_page._chart_cards["timingchart_jp"].title.text() == "アームレストECU 起動・操作"


def test_save_csv_from_a_card(qapp, window, charts_dir, no_file_opening):
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    feedback = window.list_page.feedback
    click(window.list_page._chart_cards["timingchart_sine"].btn_csv)
    wait_until(qapp, lambda: feedback.text.text())
    csv = charts_dir / "timingchart_sine.csv"
    assert csv.exists() and str(csv) in feedback.text.text()
    assert not feedback.btn_open.isHidden()
    click(feedback.btn_open)
    assert no_file_opening == [csv]   # 「Excelで開く」 opens the saved file


def test_deleting_asks_first(qapp, window, charts_dir, monkeypatch):
    import gui.dialogs as dialogs
    chart = write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    card = window.list_page._chart_cards["timingchart_sine"]

    monkeypatch.setattr(dialogs, "confirm", lambda *args, **kwargs: False)
    window.list_page.chart_action("delete", "timingchart_sine")
    assert chart.exists() and "timingchart_sine" in window.store.entries

    monkeypatch.setattr(dialogs, "confirm", lambda *args, **kwargs: True)
    window.list_page.chart_action("delete", "timingchart_sine")
    assert not chart.exists() and "timingchart_sine" not in window.store.entries
    assert "timingchart_sine" not in window.list_page._chart_cards


# -- wizard: new chart ---------------------------------------------------------


def test_next_is_disabled_until_there_is_a_description(window):
    wizard = start_new(window, description="", name="")
    assert not wizard.btn_next.isEnabled()
    assert wizard.save_as.text() == "保存先：timingchart_（日付と時刻）.py"
    wizard.desc_box.setPlainText("クロック")
    assert wizard.btn_next.isEnabled()


def test_the_file_name_follows_the_name_field(window):
    wizard = start_new(window)
    assert wizard.save_as.text() == "保存先：timingchart_my_chart.py"
    wizard.name_box.setText("Fan ON/OFF")
    assert wizard.save_as.text() == "保存先：timingchart_fan_on_off.py"


def test_the_message_is_the_description_followed_by_the_rules(window):
    wizard = start_new(window, description="クロックと sin の比較")
    click(wizard.btn_next)
    message = wizard.message_box.toPlainText()
    assert message.startswith("クロックと sin の比較\n\n")
    assert "c.clock(" in message and "c.dac(" in message    # the builder rules
    assert "このファイルの使い方" not in message              # the human part is not pasted
    assert wizard.body.currentIndex() == 1
    assert wizard.stepper._dots[1].property("state") == "current"
    assert wizard.stepper._dots[0].property("state") == "done"


def test_copy_puts_the_message_on_the_clipboard(window):
    wizard = start_new(window)
    click(wizard.btn_next)
    click(wizard.btn_copy)
    assert clipboard().text() == wizard.message_box.toPlainText()
    assert wizard.copied.text() == S.COPIED


def test_the_whole_flow_of_making_a_chart(qapp, window, charts_dir):
    wizard = start_new(window)
    wizard = go_paste(window, WITH_PROSE)
    assert wizard.code_box.toPlainText() == WITH_PROSE      # pasted by the button
    assert wizard.btn_next.text() == S.CHECK
    wizard = check_pasted(qapp, window)

    assert wizard.result_banner.text() == S.SUCCESS_TITLE
    assert wizard.result_banner.objectName() == "bannerOk"
    assert wizard.result_picture.isVisible() and wizard.result_hint.isHidden()
    assert not wizard.btn_show_preview.isHidden()
    saved = charts_dir / "timingchart_my_chart.py"
    assert chart_files(charts_dir) == ["timingchart_my_chart.py"]
    assert saved.read_text(encoding="utf-8") == SINE        # prose and fences were stripped
    assert window.store.draft.is_empty()                    # finished: nothing left to resume
    assert wizard.footer.currentIndex() == 1                # the result's buttons replaced 戻る/次へ
    assert not wizard.btn_show_preview.isHidden()

    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    assert window.list_page._chart_cards[NEW_CHART].title.text() == "Sine vs clock"


def test_csv_from_the_result_panel(qapp, window, charts_dir):
    start_new(window)
    go_paste(window, FENCED)
    wizard = check_pasted(qapp, window)
    click(wizard.btn_save_csv)
    wait_until(qapp, lambda: wizard.csv_feedback.text.text())
    assert (charts_dir / "timingchart_my_chart.csv").exists()
    assert str(charts_dir / "timingchart_my_chart.csv") in wizard.csv_feedback.text.text()


def test_preview_button_opens_the_new_chart(qapp, window, charts_dir):
    start_new(window)
    go_paste(window, FENCED)
    wizard = check_pasted(qapp, window)
    click(wizard.btn_show_preview)
    assert page(window) is window.preview_page
    assert window.preview_page.title.text() == "Sine vs clock"


def test_an_empty_clipboard_is_explained(window):
    wizard = start_new(window)
    click(wizard.btn_next)
    click(wizard.btn_next)
    clipboard().setText("   ")
    click(wizard.btn_paste)
    assert not wizard.paste_error.isHidden()
    assert wizard.paste_error.text() == S.CLIPBOARD_EMPTY
    assert wizard.code_box.toPlainText() == ""


def test_pasting_something_that_is_not_code_writes_no_file(window, charts_dir):
    wizard = start_new(window)
    wizard = go_paste(window, "チャットボットへの返信ありがとうございます。")
    click(wizard.btn_next)                             # チェックする
    assert wizard.phase.currentIndex() == 0            # still on the paste screen, with a hint
    assert not wizard.paste_error.isHidden() and wizard.paste_error.text() == S.NO_CODE
    assert chart_files(charts_dir) == []
    assert not wizard._busy and wizard.btn_next.isEnabled()


def test_a_name_that_is_already_taken_asks_before_overwriting(qapp, window, charts_dir, monkeypatch):
    import gui.dialogs as dialogs
    existing = write_chart(charts_dir, "my_chart", JP)
    asked = []

    def answer_no(parent, title, text, yes, no=S.CANCEL):
        asked.append((title, text))
        return False

    monkeypatch.setattr(dialogs, "confirm", answer_no)
    start_new(window)
    wizard = go_paste(window, FENCED)
    click(wizard.btn_next)
    assert asked == [(S.OVERWRITE_TITLE, S.OVERWRITE_TEXT.format(name=NEW_CHART))]
    assert existing.read_text(encoding="utf-8") == JP      # nothing was overwritten
    assert wizard.phase.currentIndex() == 0

    monkeypatch.setattr(dialogs, "confirm", lambda *args, **kwargs: True)
    wizard = check_pasted(qapp, window)
    assert wizard.result.ok is True
    assert existing.read_text(encoding="utf-8") == SINE


def test_a_blank_or_japanese_name_becomes_a_timestamp(qapp, window, charts_dir):
    for name in ("", "アームレスト"):
        window.store.clear_draft()
        wizard = start_new(window, description="説明", name=name)
        wizard = go_paste(window, FENCED)
        wizard = check_pasted(qapp, window)
        assert wizard.result.ok is True
        assert wizard.result.stem.startswith("timingchart_20")   # timingchart_YYYYMMDD_HHMMSS
        wizard._stem = ""


# -- charts made with the current prompt: one time step for the whole chart ----


def test_a_chart_from_the_current_prompt_passes_and_previews(qapp, window, charts_dir):
    start_new(window, description="250 us ステップのクロックとDAC")
    wizard = go_paste(window, "```python\n" + STEPPED + "```\n")
    wizard = check_pasted(qapp, window)
    assert wizard.result.ok is True and wizard.result.title == "Step demo"
    assert wizard.result.span == "0〜0.002"
    assert (charts_dir / "timingchart_my_chart.py").read_text(encoding="utf-8") == STEPPED   # saved as pasted
    click(wizard.btn_show_preview)
    assert page(window) is window.preview_page
    assert window.preview_page.title.text() == "Step demo"
    assert not window.preview_page.view._item.pixmap().toImage().isNull()


def test_an_off_grid_time_is_explained_and_goes_into_the_fix_request(qapp, window, charts_dir):
    """The error the library words for the chatbot reaches the chatbot."""
    start_new(window)
    wizard = go_paste(window, "```python\n" + OFF_GRID + "```\n")
    wizard = check_pasted(qapp, window)
    assert wizard.result.ok is False and wizard.result.kind == "invalid"
    assert wizard.result_banner.objectName() == "bannerError"
    assert wizard.result_hint.text() == S.HINT_INVALID
    assert "signal 'cs': time is 0.0016 s" in wizard.result_error.toPlainText()
    click(wizard.btn_copy_fix)
    message = clipboard().text()
    assert "signal 'cs': time is 0.0016 s" in message and "whole multiple of the chart's step" in message
    assert "def chart():" in message


def test_a_letter_state_is_explained_and_goes_into_the_fix_request(qapp, window, charts_dir):
    start_new(window)
    wizard = go_paste(window, "```python\n" + LETTERS + "```\n")
    wizard = check_pasted(qapp, window)
    assert wizard.result.kind == "invalid"
    assert "state 'x' is not a number: digital signals are 0 or 1" in wizard.result_error.toPlainText()


# -- wizard: when the code is wrong --------------------------------------------


def broken_attempt(qapp, window, charts_dir):
    wizard = start_new(window)
    wizard = go_paste(window, "```python\n" + BROKEN_SYNTAX + "```\n")
    wizard = check_pasted(qapp, window)
    return wizard


def test_a_broken_chart_shows_the_error_and_a_way_forward(qapp, window, charts_dir):
    wizard = broken_attempt(qapp, window, charts_dir)
    assert wizard.result_banner.text() == S.ERROR_TITLE
    assert wizard.result_banner.objectName() == "bannerError"
    assert wizard.result_hint.text() == S.HINT_SYNTAX
    assert wizard.result_error.toPlainText().startswith("SyntaxError")
    assert not wizard.btn_copy_fix.isHidden()
    assert wizard.btn_show_preview.isHidden()
    assert chart_files(charts_dir) == ["timingchart_my_chart.py"]   # kept, so nothing is lost


def test_the_fix_request_is_complete(qapp, window, charts_dir):
    wizard = broken_attempt(qapp, window, charts_dir)
    click(wizard.btn_copy_fix)
    message = clipboard().text()
    assert message.startswith("タイミングチャート定義ファイルを生成してください")
    assert "SyntaxError" in message                      # the error
    assert "def chart(:" in message                     # the code that failed
    assert "ファイル全体を1つのコードブロックで出力" in message
    assert not wizard.fix_copied.isHidden()


def test_the_second_attempt_improves_the_same_file(qapp, window, charts_dir):
    wizard = broken_attempt(qapp, window, charts_dir)
    click(wizard.btn_back_to_paste)                     # 「貼り付け画面に戻る」
    assert wizard.phase.currentIndex() == 0 and wizard.footer.currentIndex() == 0
    clipboard().setText(FENCED)
    click(wizard.btn_paste)
    wizard = check_pasted(qapp, window)
    assert wizard.result_banner.text() == S.SUCCESS_TITLE
    assert chart_files(charts_dir) == ["timingchart_my_chart.py"]   # no second file
    assert (charts_dir / "timingchart_my_chart.py").read_text(encoding="utf-8") == SINE
    assert window.store.draft.is_empty()


def test_error_card_on_the_list_leads_to_the_same_fix_flow(qapp, window, charts_dir):
    broken_attempt(qapp, window, charts_dir)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    card = window.list_page._chart_cards[NEW_CHART]
    assert card.objectName() == "cardError"
    click(card.btn_fix)
    wizard = page(window)
    assert wizard is window.wizard_page and wizard.kind == "fix"
    assert wizard.radio_fix.isChecked()
    assert wizard.request_box.isHidden()                  # nothing to type when asking for a fix
    wizard.radio_change.setChecked(True)                  # ...until they choose to change it instead
    assert not wizard.request_box.isHidden() and not wizard.btn_next.isEnabled()
    wizard.radio_fix.setChecked(True)
    click(wizard.btn_next)
    message = wizard.message_box.toPlainText()
    assert "SyntaxError" in message and "def chart(:" in message
    click(wizard.btn_next)
    clipboard().setText(FENCED)
    click(wizard.btn_paste)
    wizard = check_pasted(qapp, window)
    assert wizard.result.ok is True
    assert chart_files(charts_dir) == ["timingchart_my_chart.py"]


# -- wizard: changing a chart --------------------------------------------------


def test_changing_a_chart_needs_a_request(qapp, window, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("change", "timingchart_sine")
    wizard = page(window)
    assert wizard.kind == "change"
    assert wizard.radio_fix.isHidden() and wizard.radio_change.isChecked()
    assert not wizard.btn_next.isEnabled()
    assert wizard.request_hint.isHidden()                  # no nagging before anything was typed
    wizard.request_box.setPlainText("周期を")
    wizard.request_box.setPlainText("")
    assert not wizard.request_hint.isHidden()              # wrote something, then removed it again
    wizard.request_box.setPlainText("周期を 1 ms にして")
    assert wizard.btn_next.isEnabled() and wizard.request_hint.isHidden()
    click(wizard.btn_next)
    message = wizard.message_box.toPlainText()
    assert "周期を 1 ms にして" in message and "def chart():" in message


def test_a_changed_chart_replaces_the_file(qapp, window, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("change", "timingchart_sine")
    wizard = page(window)
    wizard.request_box.setPlainText("タイトルを変えて")
    click(wizard.btn_next)
    click(wizard.btn_next)
    clipboard().setText(FENCED.replace("Sine vs clock", "Renamed"))
    click(wizard.btn_paste)
    wizard = check_pasted(qapp, window)
    assert wizard.result.ok is True and wizard.result.title == "Renamed"
    assert chart_files(charts_dir) == ["timingchart_sine.py"]
    assert window.store.draft.is_empty()


# -- drafts --------------------------------------------------------------------


def test_restarting_the_wizard_leaves_no_old_widgets_behind(qapp, window, charts_dir):
    """Step 1 is rebuilt for every start. Nothing from an earlier start may linger."""
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))

    def children(widget):
        # Qt briefly hides widgets that a visible layout has just taken in, so count
        # what is actually there rather than what is shown this instant
        return sorted(type(w).__name__ for w in widget.children() if isinstance(w, QWidget))

    start_new(window)
    fresh = children(window.wizard_page.step1_host)
    assert "QLineEdit" in fresh and "QPlainTextEdit" in fresh
    window.route("change", "timingchart_sine")
    window.route("new", None)
    wizard = page(window)
    assert children(wizard.step1_host) == fresh
    # one name field in total, not one per start, and it is the live one
    fields = wizard.step1_host.findChildren(QLineEdit, options=Qt.FindChildOption.FindDirectChildrenOnly)
    assert fields == [wizard.name_box]
    wizard.name_box.setText("again")
    assert wizard.save_as.text() == "保存先：timingchart_again.py"


def test_returning_to_the_list_does_not_stack_up_old_cards(qapp, window, charts_dir):
    from gui.pages.list_page import ChartCard
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("new", None)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("list", None)
    window.route("list", None)
    host = window.list_page.scroll.widget()
    assert host.findChildren(ChartCard) == [window.list_page._chart_cards["timingchart_sine"]]


def test_leaving_in_the_middle_keeps_a_draft_that_can_be_resumed(qapp, window, charts_dir):
    wizard = start_new(window)
    click(wizard.btn_next)
    click(wizard.btn_next)
    clipboard().setText(FENCED)
    click(wizard.btn_paste)
    click(wizard.btn_back)                              # ← 一覧へ戻る, before checking
    assert page(window) is window.list_page
    assert window.list_page._draft_card is not None
    assert S.DRAFT_TITLE in texts(window.list_page._draft_card)
    assert window.list_page.stack.currentIndex() == 1


def test_resume_restores_what_was_typed(qapp, window, charts_dir):
    wizard = start_new(window)
    wizard = go_paste(window, FENCED)
    click(wizard.btn_back)
    assert window.store.draft.description == "クロックと sin の比較"
    window.route("resume", None)
    wizard = page(window)
    assert wizard.kind == "new"
    assert wizard.desc_box.toPlainText() == "クロックと sin の比較"
    assert wizard.name_box.text() == "My Chart"
    assert wizard.code_box.toPlainText() == FENCED


def test_discarding_a_draft_removes_it(window):
    start_new(window)
    click(window.wizard_page.btn_back)
    assert window.list_page._draft_card is not None
    window.list_page._draft_action("discard", "")
    assert window.store.draft.is_empty() and window.list_page._draft_card is None


# -- preview page --------------------------------------------------------------


def open_preview(qapp, window, charts_dir, stem="sine", text=SINE):
    write_chart(charts_dir, stem, text)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("preview", f"timingchart_{stem}")


def test_preview_zooms_and_fits_again(qapp, window, charts_dir):
    open_preview(qapp, window, charts_dir)
    preview = window.preview_page
    assert preview.view.isVisible() and preview.zoom_label.text() == "100%"
    click(preview.btn_zoom_in)
    assert preview.zoom_label.text() == "125%" and preview.view.zoom() > 1
    click(preview.btn_zoom_out)
    assert preview.zoom_label.text() == "100%"
    click(preview.btn_zoom_in)
    click(preview.btn_zoom_in)
    click(preview.btn_fit)
    assert preview.zoom_label.text() == "100%" and preview.view.zoom() == pytest.approx(1.0)


def test_preview_of_a_broken_chart_says_so(qapp, window, charts_dir):
    open_preview(qapp, window, charts_dir, "broken", BROKEN_SYNTAX)
    preview = window.preview_page
    assert not preview.unavailable.isHidden()
    assert preview.unavailable.text() == S.PREVIEW_UNAVAILABLE_TEXT
    assert preview.view.isHidden() and not preview.btn_csv.isEnabled()


def test_preview_change_and_delete(qapp, window, charts_dir):
    open_preview(qapp, window, charts_dir)
    click(window.preview_page.btn_change)
    assert page(window) is window.wizard_page and window.wizard_page.kind == "change"
    click(window.wizard_page.btn_back)                  # ← 一覧へ戻る goes to the list
    assert page(window) is window.list_page

    window.route("preview", "timingchart_sine")
    click(window.preview_page.btn_delete)               # dialogs.confirm answers yes (fixture)
    assert page(window) is window.list_page
    assert chart_files(charts_dir) == []


# -- found by code review: each of these was a real bug ------------------------


def test_after_a_change_the_result_buttons_still_work(qapp, window, charts_dir):
    """After 「変更する」 the result screen's buttons used to act on an empty file name."""
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("change", "timingchart_sine")
    wizard = page(window)
    wizard.request_box.setPlainText("タイトルを変えて")
    click(wizard.btn_next)
    click(wizard.btn_next)
    clipboard().setText(FENCED.replace("Sine vs clock", "Renamed"))
    click(wizard.btn_paste)
    wizard = check_pasted(qapp, window)
    assert wizard.result.ok and wizard._stem == "timingchart_sine"

    click(wizard.btn_show_preview)
    assert page(window) is window.preview_page
    assert window.preview_page.title.text() == "Renamed"

    window.stack.setCurrentWidget(wizard)
    click(wizard.btn_save_csv)
    wait_until(qapp, lambda: wizard.csv_feedback.text.text())
    assert (charts_dir / "timingchart_sine.csv").exists()


def test_ticking_change_in_the_fix_wizard_sends_the_change(qapp, window, charts_dir):
    """The radio buttons decide what is asked for, not how the wizard was opened."""
    write_chart(charts_dir, "bad", BROKEN_SYNTAX)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("fix", "timingchart_bad")
    wizard = page(window)
    assert wizard.radio_fix.isChecked() and wizard.request_box.isHidden()
    wizard.radio_change.setChecked(True)
    assert not wizard.request_box.isHidden() and not wizard.btn_next.isEnabled()
    wizard.request_box.setPlainText("クロックを追加して")
    click(wizard.btn_next)
    message = wizard.message_box.toPlainText()
    assert "クロックを追加して" in message and "エラーを修正" not in message

    click(wizard.btn_back)                     # leaving keeps it as a *change* draft
    assert (window.store.draft.kind, window.store.draft.request) == ("change", "クロックを追加して")
    window.route("resume", None)
    wizard = page(window)
    assert wizard.radio_change.isChecked() and not wizard.request_box.isHidden()


def test_a_chart_that_crashed_can_be_fixed_too(qapp, window, charts_dir):
    """「直す」 is offered on the list for any broken chart, so the wizard must follow through."""
    write_chart(charts_dir, "exits", "raise SystemExit(3)\n")
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    card = window.list_page._chart_cards["timingchart_exits"]
    assert card.objectName() == "cardError" and not card.btn_fix.isHidden()
    click(card.btn_fix)
    wizard = page(window)
    assert wizard.radio_fix.isChecked() and wizard.request_box.isHidden()
    click(wizard.btn_next)
    assert "SystemExit" in wizard.message_box.toPlainText()
    click(wizard.btn_next)
    clipboard().setText(FENCED)
    click(wizard.btn_paste)
    wizard = check_pasted(qapp, window)
    assert wizard.result.ok is True and chart_files(charts_dir) == ["timingchart_exits.py"]


def test_a_crash_in_the_result_offers_the_fix_button(qapp, window, charts_dir):
    wizard = start_new(window)
    crashing = SINE + "import sys\nsys.exit(3)\n"     # defines chart(), then gives up
    wizard = go_paste(window, "```python\n" + crashing + "```\n")
    wizard = check_pasted(qapp, window)
    assert wizard.result.kind == "crash"
    assert not wizard.btn_copy_fix.isHidden()
    assert wizard.result_hint.text() == S.HINT_CRASH


def test_starting_a_new_chart_keeps_an_unfinished_fix(qapp, window, charts_dir):
    """An empty new-chart wizard must not wipe the draft of a chart being fixed."""
    write_chart(charts_dir, "bad", BROKEN_SYNTAX)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("fix", "timingchart_bad")
    wizard = page(window)
    click(wizard.btn_next)
    click(wizard.btn_next)
    clipboard().setText(FENCED)
    click(wizard.btn_paste)
    click(wizard.btn_back)
    saved = window.store.draft
    assert saved.kind == "fix" and saved.code == FENCED

    window.route("new", None)
    spin(qapp, 0.6)                            # the draft timer fires while nothing is typed
    click(page(window).btn_back)
    assert window.store.draft == saved
    assert window.list_page._draft_card is not None


def test_a_hidden_preview_page_does_not_pull_the_user_away(qapp, window, charts_dir):
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("preview", "timingchart_sine")
    window.route("new", None)                  # the trainee moved on to the wizard
    (charts_dir / "timingchart_sine.py").unlink()
    window.store.scan()
    window.store.updated.emit("timingchart_sine")   # a late result for the chart that was on screen
    qapp.processEvents()
    assert page(window) is window.wizard_page

    # but when the preview really is on screen, a vanished chart goes back to the list
    write_chart(charts_dir, "sine", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    window.route("preview", "timingchart_sine")
    (charts_dir / "timingchart_sine.py").unlink()
    window.store.scan()
    window.store.updated.emit("timingchart_sine")
    qapp.processEvents()
    assert page(window) is window.list_page


def test_without_the_rules_file_the_trainee_cannot_continue(window, monkeypatch):
    """With nothing to copy, going on to the paste screen would only waste a chat round trip."""
    from gui import prompts

    def missing(path=None):
        raise OSError("chatbot.ja.md is missing")

    monkeypatch.setattr(prompts, "load_rules", missing)
    wizard = start_new(window)
    click(wizard.btn_next)
    assert S.RULES_MISSING in wizard.message_box.toPlainText()
    assert not wizard.btn_next.isEnabled() and not wizard.btn_copy.isEnabled()
    click(wizard.btn_next)
    assert wizard.body.currentIndex() == 1


def test_the_name_is_locked_once_a_file_was_chosen(qapp, window, charts_dir):
    """After a failed attempt the label used to show a new name while the old file was rewritten."""
    wizard = broken_attempt(qapp, window, charts_dir)
    assert wizard._stem == NEW_CHART
    assert wizard.name_box.isReadOnly()
    assert wizard.save_as.text() == S.SAVE_AS_LOCKED.format(name=NEW_CHART + ".py")
    click(wizard.btn_back_to_paste)
    click(wizard.btn_prev)                     # back on step 1, the field is still locked
    assert wizard.name_box.isReadOnly() and NEW_CHART in wizard.save_as.text()


def test_a_chart_file_that_cannot_be_saved_is_reported(window, charts_dir, monkeypatch):
    wizard = start_new(window)
    wizard = go_paste(window, FENCED)

    def locked(stem, code):
        raise PermissionError(13, "used by another process")

    monkeypatch.setattr(window.store, "save_source", locked)
    click(wizard.btn_next)
    assert not wizard.paste_error.isHidden()
    assert "保存できませんでした" in wizard.paste_error.text()
    assert wizard.phase.currentIndex() == 0 and not wizard._busy and wizard.btn_next.isEnabled()
    assert chart_files(charts_dir) == []


def test_the_confirm_dialog_defaults_to_the_safe_answer(qapp, monkeypatch):
    """Enter on a "delete?" question must not delete."""
    import gui.dialogs as dialogs
    from PySide6.QtWidgets import QMessageBox
    seen = []

    def fake_exec(self):
        seen.append(self.defaultButton().text())
        self.reject()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    assert dialogs.confirm(None, "確認", "削除しますか？", "削除する") is False
    assert seen == [S.CANCEL]


def test_after_a_success_there_is_no_way_back_to_the_paste_screen(qapp, window, charts_dir):
    """Going back and leaving used to bring a finished chart back as an "unfinished" draft."""
    start_new(window)
    go_paste(window, FENCED)
    wizard = check_pasted(qapp, window)
    assert wizard.btn_back_to_paste.isHidden()
    click(wizard.btn_to_list)
    assert page(window) is window.list_page
    assert window.store.draft.is_empty() and window.list_page._draft_card is None


def test_the_result_is_shown_once_per_check(qapp, window, charts_dir, monkeypatch):
    start_new(window)
    go_paste(window, FENCED)
    wizard = window.wizard_page
    calls = []
    real = wizard._checked
    monkeypatch.setattr(wizard, "_checked", lambda entry: (calls.append(entry), real(entry)))
    click(wizard.btn_next)
    wait_until(qapp, lambda: wizard.in_result and not wizard._busy)
    spin(qapp, 0.2)
    assert len(calls) == 1


def test_overwriting_a_chart_while_its_check_is_still_running(qapp, window, charts_dir):
    """The answer for the old file arrives late and is thrown away; the new file
    is checked, and the wizard ends up showing the new chart (not stuck)."""
    write_chart(charts_dir, "my_chart", "import time\ntime.sleep(3)\n" + SINE)
    window.route("list", None)
    assert "timingchart_my_chart" in window.store._pending      # its check is in flight
    start_new(window)
    wizard = go_paste(window, FENCED)                           # same name: overwrite it
    click(wizard.btn_next)
    wait_until(qapp, lambda: wizard.in_result and not wizard._busy)
    assert wizard.result.ok is True and wizard.result.title == "Sine vs clock"
    assert (charts_dir / "timingchart_my_chart.py").read_text(encoding="utf-8") == SINE


# -- pictures of every screen, for review --------------------------------------


def test_every_screen_can_be_pictured(qapp, window, charts_dir):
    """Save a picture of each screen. They are copied to $GUI_SHOTS when set,
    so a person can review the look; the test itself checks they were drawn."""
    write_chart(charts_dir, "sine", SINE)
    write_chart(charts_dir, "jp", JP)
    write_chart(charts_dir, "broken", BROKEN_SYNTAX)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    shots = []
    out = Path(os.environ.get("GUI_SHOTS") or (charts_dir.parent / "shots"))
    out.mkdir(exist_ok=True)

    def shot(name):
        qapp.processEvents()
        path = out / f"{name}.png"
        assert window.grab().save(str(path))
        shots.append(path)

    shot("1_list")
    click(window.list_page.sort._tabs["name"])
    shot("1b_list_by_name")
    click(window.list_page.sort._tabs["time"])
    wizard = start_new(window)
    shot("2_wizard_step1_description")
    wizard.btn_examples.setChecked(True)
    shot("2b_wizard_step1_examples")
    click(wizard.btn_next)
    shot("3_wizard_step2_copy")
    click(wizard.btn_next)
    shot("4_wizard_step3_paste")
    clipboard().setText("```python\n" + BROKEN_SYNTAX + "```\n")
    click(wizard.btn_paste)
    wizard = check_pasted(qapp, window)
    shot("5_wizard_step3_error")
    click(wizard.btn_back_to_paste)
    clipboard().setText(FENCED)
    click(wizard.btn_paste)
    wizard = check_pasted(qapp, window)
    shot("6_wizard_step3_done")
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    shot("7_list_after")
    click(window.list_page.sort._tabs["name"])
    shot("7b_list_sorted")
    click(window.list_page.sort.btn_direction)
    shot("7c_list_the_other_way")
    click(window.list_page.sort._tabs["time"])
    window.route("preview", "timingchart_jp")
    shot("8_preview")
    window.route("fix", "timingchart_broken")
    shot("9_wizard_fix_request")
    window.route("change", "timingchart_sine")
    shot("10_wizard_change_request")
    window.route("new", None)
    window.wizard_page.desc_box.setPlainText("編集中のチャートです。まだ書きかけです。")
    window.wizard_page.name_box.setText("wip")
    click(window.wizard_page.btn_back)
    shot("11_list_with_draft")
    assert len(shots) == 15


# -- sorting the list ------------------------------------------------------------


def laid_out(window):
    """The cards of the list from top to bottom, as the layout holds them (not
    as a dictionary happens to be ordered), the draft card included."""
    from gui.pages.list_page import ChartCard

    layout = window.list_page.cards
    return [layout.itemAt(index).widget() for index in range(layout.count())
            if layout.itemAt(index).widget() is not None]


def titles(window):
    from gui.pages.list_page import ChartCard

    return [card.title.text() for card in laid_out(window) if isinstance(card, ChartCard)]


def test_the_sort_tabs_order_the_cards_by_time_or_name_in_either_direction(qapp, window, charts_dir):
    chart_named(charts_dir, "zeta", "Zebra chart", age=0)
    chart_named(charts_dir, "middle", "chart2", age=25)
    chart_named(charts_dir, "alpha", "chart10", age=50)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    page = window.list_page
    newest, oldest = ["Zebra chart", "chart2", "chart10"], ["chart10", "chart2", "Zebra chart"]
    a_to_z, z_to_a = ["chart2", "chart10", "Zebra chart"], ["Zebra chart", "chart10", "chart2"]
    assert titles(window) == newest                                   # how it has always started
    assert page.sort._tabs["time"].isChecked() and not page.sort._tabs["name"].isChecked()
    assert page.sort.btn_direction.text() == "↓"

    click(page.sort._tabs["name"])
    assert titles(window) == a_to_z                                   # names start A to Z
    assert page.sort._tabs["name"].isChecked() and not page.sort._tabs["time"].isChecked()
    assert page.sort.btn_direction.text() == "↑"
    click(page.sort.btn_direction)
    assert titles(window) == z_to_a and page.sort.btn_direction.text() == "↓"
    click(page.sort._tabs["name"])                                    # the active tab, clicked again: the other way round
    assert titles(window) == a_to_z
    click(page.sort._tabs["time"])
    assert titles(window) == newest                                   # the time starts with the newest
    click(page.sort.btn_direction)
    assert titles(window) == oldest and page.sort.btn_direction.text() == "↑"


def test_the_sort_lasts_while_the_window_is_open(qapp, window, charts_dir):
    chart_named(charts_dir, "zeta", "Zebra chart", age=0)
    chart_named(charts_dir, "alpha", "Aardvark", age=50)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    click(window.list_page.sort._tabs["name"])
    window.route("new", None)
    window.route("list", None)                                        # coming back does not forget it
    wait_until(qapp, lambda: settled(window))
    assert titles(window) == ["Aardvark", "Zebra chart"]
    assert window.list_page.sort._tabs["name"].isChecked()


def test_the_arrow_and_the_tabs_say_what_they_do(qapp):
    """The arrow is only a picture: what pressing it does is its name (for screen
    readers too), and the order it gives is in the tool tip."""
    control = SortControl()
    arrow = control.btn_direction
    assert arrow.accessibleName() == S.SORT_FLIP
    assert arrow.toolTip() == S.SORT_FLIP + f"（{S.SORT_NEWEST_FIRST}）"
    assert arrow.accessibleDescription() == S.SORT_NEWEST_FIRST
    assert control._tabs["name"].toolTip() == S.SORT_TAB_HINT.format(field=S.SORT_BY_NAME)
    control.choose("name")
    assert arrow.toolTip() == S.SORT_FLIP + f"（{S.SORT_NAME_ASC}）"
    control.choose("name", True)
    assert arrow.toolTip() == S.SORT_FLIP + f"（{S.SORT_NAME_DESC}）"
    control.choose("time", False)
    assert arrow.toolTip() == S.SORT_FLIP + f"（{S.SORT_OLDEST_FIRST}）"
    control.deleteLater()


# -- charts kept in an Excel file ------------------------------------------------


@pytest.fixture
def choose_file(monkeypatch):
    """Answer the file dialog with a given path, and remember how it was asked."""
    asked = []

    def choose(path):
        def get_open_file_name(parent, title, start, filter_):
            asked.append((title, filter_))
            return (str(path), "") if path else ("", "")
        monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(get_open_file_name))
        return asked

    return choose


def imported_feedback(qapp, window):
    """The one-line result of an import, once it is in (and not 読み込んでいます…)."""
    wait_until(qapp, lambda: window.list_page.feedback.text.text() not in ("", S.EXCEL_READING))
    return window.list_page.feedback.text.text()


def test_importing_an_excel_file_adds_its_sheets_and_replaces_a_chart_of_that_name(qapp, window, charts_dir, choose_file):
    write_chart(charts_dir, "sine", JP)                               # its sheet will replace this chart
    write_chart(charts_dir, "zzz", SINE)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    book = write_workbook(charts_dir.parent / "book.xlsx")
    asked = choose_file(book)

    assert window.list_page.btn_import.text() == S.IMPORT_EXCEL
    click(window.list_page.btn_import)
    assert imported_feedback(qapp, window) == S.EXCEL_IMPORTED.format(
        count=3, new=2, replaced=1,
        names="「sine」" + S.EXCEL_REPLACED_MARK + "、「ファン ON-OFF」、「broken」")
    assert asked == [(S.EXCEL_DIALOG_TITLE, S.EXCEL_FILE_FILTER)]
    assert window.list_page.feedback.text.objectName() == "status"                 # good news, not an error
    wait_until(qapp, lambda: settled(window))
    cards = window.list_page._chart_cards
    assert sorted(cards) == ["timingchart_broken", "timingchart_sine", "timingchart_zzz", "timingchart_ファン_on-off"]
    assert cards["timingchart_sine"].title.text() == "Sine vs clock"                # the imported version
    assert cards["timingchart_zzz"].title.text() == "Sine vs clock"                 # not in the workbook: untouched
    assert cards["timingchart_broken"].objectName() == "cardError"                  # bad code is a red card, as always
    assert not cards["timingchart_broken"].btn_fix.isHidden()


def test_cancelling_the_file_dialog_imports_nothing(qapp, window, charts_dir, choose_file):
    write_chart(charts_dir, "sine", JP)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    choose_file(None)
    click(window.list_page.btn_import)
    spin(qapp, 0.3)
    assert window.list_page.feedback.text.text() == ""
    assert [path.name for path in charts_dir.glob("timingchart_*.py")] == ["timingchart_sine.py"]


def test_an_empty_list_offers_the_import_too(qapp, window, charts_dir, choose_file):
    assert window.list_page.stack.currentIndex() == 0
    assert not window.list_page.btn_import_empty.isHidden()
    choose_file(write_workbook(charts_dir.parent / "book.xlsx", {"first": SINE}))
    click(window.list_page.btn_import_empty)
    assert imported_feedback(qapp, window) == S.EXCEL_IMPORTED.format(
        count=1, new=1, replaced=0, names="「first」")
    wait_until(qapp, lambda: settled(window))
    assert titles(window) == ["Sine vs clock"] and window.list_page.stack.currentIndex() == 1


def test_a_file_that_is_not_excel_is_explained(qapp, window, charts_dir, choose_file):
    old = charts_dir.parent / "book.xls"
    old.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    choose_file(old)
    click(window.list_page.btn_import)
    assert imported_feedback(qapp, window) == S.EXCEL_NOT_XLSX
    assert window.list_page.feedback.text.objectName() == "statusError"
    assert not list(charts_dir.glob("timingchart_*.py"))


def test_a_workbook_with_nothing_in_the_cells_says_so(qapp, window, charts_dir, choose_file):
    choose_file(write_workbook(charts_dir.parent / "book.xlsx", {"a": None}))
    click(window.list_page.btn_import)
    assert imported_feedback(qapp, window) == S.EXCEL_NOTHING


def test_the_import_report_goes_sheet_by_sheet(qapp):
    """Which ones came in, which of those replaced a chart, and what did not work."""
    from gui.widgets import Feedback

    feedback = Feedback()
    nothing = {"skipped": [], "failed": []}
    sheets = [{"sheet": f"s{i}", "stem": f"timingchart_s{i}", "replaced": i % 2 == 0} for i in range(7)]
    feedback.excel_result({"ok": True, "imported": sheets, "new": 3, "replaced": 4, **nothing})
    assert feedback.text.text() == " ".join([
        S.EXCEL_IMPORTED.format(
            count=7, new=3, replaced=4,
            names="「s0」（上書き）、「s1」、「s2」（上書き）、「s3」、「s4」（上書き）" + S.EXCEL_AND_MORE.format(count=2)),
        S.EXCEL_REPLACED_LIST.format(names="「s0」、「s2」、「s4」、「s6」"),      # s6 is beyond the five named above
    ])
    assert feedback.text.objectName() == "status"

    def report(imported, new, replaced, skipped, failed):
        feedback.excel_result({"ok": True, "imported": imported, "new": new, "replaced": replaced,
                               "skipped": skipped, "failed": failed})
        return feedback.text.text()

    text = report(sheets[1:2], 1, 0,
                  [{"sheet": "___", "reason": "name"}, {"sheet": "fan_on", "reason": "same_name", "other": "fan on"}],
                  [{"sheet": "s9", "error": "used by another process", "when": "save"}])
    assert text == " ".join([
        S.EXCEL_IMPORTED.format(count=1, new=1, replaced=0, names="「s1」"),
        S.EXCEL_SKIPPED.format(count=1),
        S.EXCEL_SKIPPED_SAME_NAME.format(sheet="fan_on", other="fan on"),
        S.EXCEL_FAILED_SHEETS.format(count=1, names="「s9」", error="used by another process"),
        S.EXCEL_LOCKED_HINT,
    ])
    assert feedback.text.objectName() == "statusError"

    # nothing came in because every sheet was passed over: that is said, not "nothing in the cells"
    text = report([], 0, 0, [{"sheet": "___", "reason": "name"}], [])
    assert text == S.EXCEL_SKIPPED.format(count=1)
    assert feedback.text.objectName() == "status"

    # more sheets with one file name than there are sentences for
    same = [{"sheet": f"s{i}", "reason": "same_name", "other": "first"} for i in range(5)]
    text = report([], 0, 0, same, [])
    assert text == " ".join([S.EXCEL_SKIPPED_SAME_NAME.format(sheet=f"s{i}", other="first") for i in range(3)]
                            + [S.EXCEL_SKIPPED_SAME_MORE.format(count=2)])

    # failures of different kinds are not summed up under one error
    locked = {"error": "used by another process", "when": "save"}
    text = report([], 0, 0, [], [
        {"sheet": "a", **locked}, {"sheet": "b", "error": "KeyError: 'Q10'", "when": "read"}, {"sheet": "c", **locked},
    ])
    assert text == " ".join([
        S.EXCEL_FAILED_SHEETS.format(count=2, names="「a」、「c」", error="used by another process"),
        S.EXCEL_FAILED_SHEETS.format(count=1, names="「b」", error="KeyError: 'Q10'"),
        S.EXCEL_LOCKED_HINT,                        # only for the ones that could not be saved
    ])
    assert feedback.text.objectName() == "statusError"

    # a sheet that could not be read is not a file open in another program: no such hint
    text = report([], 0, 0, [], [{"sheet": "x", "error": "KeyError: 'Q10'", "when": "read"}])
    assert text == S.EXCEL_FAILED_SHEETS.format(count=1, names="「x」", error="KeyError: 'Q10'")
    feedback.deleteLater()


def test_the_import_buttons_wait_until_the_import_is_over(qapp, window, charts_dir, choose_file, monkeypatch):
    """Two imports of one workbook at once used to lose each other's files."""
    import threading

    gate = threading.Event()
    real = window.store._import_sheets

    def slow(path):
        gate.wait(10)
        return real(path)

    monkeypatch.setattr(window.store, "_import_sheets", slow)
    page = window.list_page
    asked = choose_file(write_workbook(charts_dir.parent / "book.xlsx", {"a": SINE}))
    click(page.btn_import)
    spin(qapp, 0.2)
    assert page.feedback.text.text() == S.EXCEL_READING
    assert not page.btn_import.isEnabled() and not page.btn_import_empty.isEnabled()
    click(page.btn_import)                                   # disabled: no second file dialog
    assert len(asked) == 1

    gate.set()
    assert imported_feedback(qapp, window) == S.EXCEL_IMPORTED.format(count=1, new=1, replaced=0, names="「a」")
    assert page.btn_import.isEnabled() and page.btn_import_empty.isEnabled()


def test_in_name_order_a_card_moves_to_its_place_once_its_title_is_known(qapp, window, charts_dir):
    """What an Excel import does: charts appear whose titles are known only
    after their checks. By file name they sort before the kana titles (a Latin
    letter comes first), by title somewhere else entirely."""
    chart_named(charts_dir, "aardvark", "アームレスト", age=0)
    chart_named(charts_dir, "switch", "スイッチ", age=10)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    click(window.list_page.sort._tabs["name"])
    # a slow chart, so that the state before its check is over can be looked at
    write_chart(charts_dir, "new", SLOW.replace('Chart("Sine vs clock")', 'Chart("クロック")'))
    wait_until(qapp, lambda: "timingchart_new" in window.list_page._chart_cards)
    card = window.list_page._chart_cards["timingchart_new"]
    assert titles(window) == ["timingchart_new", "アームレスト", "スイッチ"]   # by its file name until it is checked
    wait_until(qapp, lambda: card.title.text() == "クロック")
    qapp.processEvents()
    assert titles(window) == ["アームレスト", "クロック", "スイッチ"]     # moved to where its title belongs
    assert window.list_page._chart_cards["timingchart_new"] is card        # the same card, moved, not made again


def test_the_draft_card_stays_on_top_whatever_the_sort(qapp, window, charts_dir):
    from gui import draft
    from gui.pages.list_page import ChartCard, DraftCard

    chart_named(charts_dir, "aaa", "Aardvark", age=0)
    chart_named(charts_dir, "zzz", "Zebra", age=50)
    window.store.save_draft(draft.Draft(description=" unfinished"))
    for key, descending in (("name", False), ("name", True), ("time", False), ("time", True)):
        window.store.set_sort(key, descending)
        wait_until(qapp, lambda: settled(window))
        assert [type(card) for card in laid_out(window)] == [DraftCard, ChartCard, ChartCard], (key, descending)
    window.store.clear_draft()


def test_a_new_order_is_read_from_the_top(qapp, window, charts_dir):
    for index in range(14):
        chart_named(charts_dir, f"c{index:02}", f"Chart {index}", age=index)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    page = window.list_page
    bar = page.scroll.verticalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(bar.maximum())                               # scrolled to the bottom of the list
    qapp.processEvents()
    assert bar.value() == bar.maximum()
    click(page.sort._tabs["name"])
    assert bar.value() == 0


def test_cards_fit_the_window_however_long_a_title_is(qapp, window, charts_dir):
    """A long title used to make every card wider than the window, which pushed
    the buttons on its right, 「⋯」 among them, out of view."""
    from gui.pages.list_page import _plain_tool_tip

    long_title = "アームレストECUの起動から操作までのタイミングを、とても長いタイトルで示したチャート" * 2
    stem = "long_file_name_that_needs_eliding_in_a_narrow_window"      # 70 characters: elided on any font
    chart_named(charts_dir, stem, long_title, age=0)
    write_chart(charts_dir, "broken", BROKEN_SYNTAX)
    window.resize(760, 560)                                   # the smallest the window gets
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    page = window.list_page
    viewport = page.scroll.viewport().width()
    card = page._chart_cards[f"timingchart_{stem}"]
    assert card.width() <= viewport
    more = card.more                                          # the way to コードを表示 / 削除 / ...
    assert not more.isHidden()
    assert more.mapTo(card, QPoint(0, 0)).x() + more.width() <= card.width()
    assert card.title.text().endswith("…") and card.title.toolTip() == _plain_tool_tip(long_title)
    # elided in the middle. How much of the end is kept depends on the font:
    # "timing…dow.py" here, "ti…py" on Windows at this width.
    assert "…" in card.file_name.text() and card.file_name.toolTip() == _plain_tool_tip(f"timingchart_{stem}.py")
    broken = page._chart_cards["timingchart_broken"]
    assert broken.width() <= viewport
    assert "…" in broken.error.text() and broken.error.toolTip() == _plain_tool_tip(broken_error(broken))


def broken_error(card):
    """The error a card shows, in full: as its tool tip has it, unescaped."""
    from gui.pages.list_page import _plain_tool_tip

    entry_error = card._full["error"]
    assert card.error.toolTip() == _plain_tool_tip(entry_error)
    return entry_error


def test_a_long_unfinished_description_does_not_hide_the_way_back_to_it(qapp, window, charts_dir):
    """「続きから始める」 and 「やめる」 are the whole point of the draft card: a
    trainee who wrote two sentences must still be able to reach them."""
    from gui.pages.list_page import DraftCard, _plain_tool_tip

    description = "クロックは周期 1 ms で、DATA はクロックの立ち上がりから 10 µs 後に 1 になり、30 µs 後に 0 に戻る。" * 2
    chart_named(charts_dir, "jp", "12ビットDACステップ出力とおもしろアナログ正弦波の比較", age=0)
    window.store.save_draft(draft.Draft(description=description))
    window.resize(1040, 760)                                  # the default size
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    page = window.list_page
    viewport = page.scroll.viewport().width()
    draft_card = page._draft_card
    assert isinstance(draft_card, DraftCard)
    assert draft_card.width() <= viewport
    for name in ("btn_resume", "btn_discard"):
        widget = getattr(draft_card, name)
        assert widget.mapTo(draft_card, QPoint(0, 0)).x() + widget.width() <= draft_card.width(), name
    assert draft_card.summary.text().endswith("…")
    assert draft_card.summary.toolTip() == _plain_tool_tip(" ".join(description.split()))
    chart_card = page._chart_cards["timingchart_jp"]
    assert chart_card.width() <= viewport                     # one wide card used to stretch them all
    assert not chart_card.more.isHidden()
    assert chart_card.more.mapTo(chart_card, QPoint(0, 0)).x() + chart_card.more.width() <= chart_card.width()
    window.store.clear_draft()


def test_a_title_that_fits_is_shown_in_full_in_a_wide_window(qapp, window, charts_dir):
    chart_named(charts_dir, "jp_title", "12ビットDACステップ出力とおもしろアナログ正弦波の比較", age=0)
    window.resize(1200, 760)                                 # at the default width this title is elided (with its tool tip)
    window.route("list", None)
    wait_until(qapp, lambda: settled(window))
    card = window.list_page._chart_cards["timingchart_jp_title"]
    assert card.title.text() == "12ビットDACステップ出力とおもしろアナログ正弦波の比較" and card.title.toolTip() == ""
    assert not card.more.isHidden() and card.more.mapTo(card, QPoint(0, 0)).x() + card.more.width() <= card.width()
