"""The look must not depend on the desktop theme.

On a dark theme (KDE, or Windows in dark mode) Qt gives every widget a light
default text colour, which turned text white on this app's white boxes. These
tests apply a dark palette the way a dark desktop does, then look at the real
pixels of the rendered window.
"""

import numpy as np
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPalette
from PySide6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit

from chart_samples import SINE, write_chart
from conftest import stop_watching, wait_until
from gui.theme import light_palette
from gui.widgets import CodeDialog

DARK = "#111827"


def dark_palette():
    """The palette a dark desktop theme hands to an application."""
    palette = QPalette()
    colors = {
        QPalette.ColorRole.Window: "#2b2b2b",
        QPalette.ColorRole.WindowText: "#ffffff",
        QPalette.ColorRole.Base: "#1f1f1f",
        QPalette.ColorRole.AlternateBase: "#353535",
        QPalette.ColorRole.Text: "#ffffff",
        QPalette.ColorRole.Button: "#353535",
        QPalette.ColorRole.ButtonText: "#ffffff",
        QPalette.ColorRole.PlaceholderText: "#808080",
        QPalette.ColorRole.Highlight: "#3daee9",
        QPalette.ColorRole.HighlightedText: "#ffffff",
    }
    for role, name in colors.items():
        palette.setColor(role, QColor(name))
    return palette


def _pixels(image):
    """A QImage as an (height, width, 3) array of colour values."""
    image = image.convertToFormat(QImage.Format.Format_RGB32)
    data = np.frombuffer(image.constBits(), dtype=np.uint8)
    return data.reshape(image.height(), image.width(), 4)[:, :, :3].astype(int)


def dark_pixels(image, widget=None, window=None, below=90):
    """How many pixels darker than `below` an image (or a widget's area in a
    window) has.

    Text is the only dark thing in the places this is used on, so "no dark
    pixels" means "text is invisible". Grey hint text needs `below=180`.
    """
    box = _pixels(image)
    if widget is not None:
        top_left = widget.mapTo(window, QPoint(0, 0))
        box = box[top_left.y():top_left.y() + widget.height(),
                  top_left.x():top_left.x() + widget.width()]
    return int((box.mean(axis=2) < below).sum())


def test_text_stays_visible_on_a_dark_desktop(qapp, tmp_path):
    import gui.app as app_module
    qapp.setPalette(dark_palette())      # what the desktop does before the app starts
    app_module.create_app([])            # the app's own setup comes after that
    write_chart(tmp_path, "sine", SINE)
    win = app_module.MainWindow(tmp_path)
    win.show()
    try:
        wait_until(qapp, lambda: win.store.entries
                   and all(e.checked for e in win.store.entries.values()))
        # the list's 並べ替え control: grey when not chosen, blue when chosen. Its text is
        # light enough that only a finer measure than the default sees it.
        sort = win.list_page.sort
        qapp.processEvents()
        assert dark_pixels(win.grab().toImage(), sort._tabs["time"], win, below=200) > 60, "並べ替え（選択中）"
        assert dark_pixels(win.grab().toImage(), sort._tabs["name"], win, below=200) > 60, "並べ替え（未選択）"
        assert dark_pixels(win.grab().toImage(), sort.btn_direction, win, below=200) > 10, "並べ替えの矢印"
        wizard = win.wizard_page
        win.route("new", None)
        wizard.desc_box.setPlainText("クロックは周期 1 ms。DATA は立ち上がりエッジで 1 になります。")
        wizard.name_box.setText("fan_on")
        qapp.processEvents()
        assert dark_pixels(win.grab().toImage(), wizard.desc_box, win) > 400, "説明ボックス"
        assert dark_pixels(win.grab().toImage(), wizard.name_box, win) > 40, "ファイル名"
        assert dark_pixels(win.grab().toImage(), wizard.save_as, win, below=180) > 10, "保存先"

        wizard.btn_next.click()
        qapp.processEvents()
        assert dark_pixels(win.grab().toImage(), wizard.message_box, win) > 400, "メッセージ"

        # the same default text colour is used by the card menu and by dialogs
        menu = win.list_page._chart_cards["timingchart_sine"].more.menu()
        menu.popup(QPoint(100, 100))
        qapp.processEvents()
        assert dark_pixels(menu.grab().toImage()) > 150, "メニュー"
        menu.hide()

        dialog = CodeDialog("def chart():\n    pass\n")
        dialog.show()
        qapp.processEvents()
        box = dialog.findChild(QPlainTextEdit)
        assert dark_pixels(dialog.grab().toImage(), box, dialog) > 60, "コードのダイアログ"
        dialog.close()

        message = QMessageBox(QMessageBox.Icon.Information, "確認", "「チャート」を削除しますか？")
        message.show()
        qapp.processEvents()
        assert dark_pixels(message.grab().toImage()) > 80, "メッセージボックス"
        message.close()
    finally:
        stop_watching(win.store)
        win.close()
        win.deleteLater()
        qapp.setPalette(light_palette())


def test_the_window_keeps_its_own_light_palette(qapp, tmp_path):
    import gui.app as app_module
    qapp.setPalette(dark_palette())
    app_module.create_app([])
    win = app_module.MainWindow(tmp_path)
    try:
        win.show()
        assert win.palette().color(QPalette.ColorRole.Text).name() == DARK

        # the desktop switches theme while the app is running
        qapp.setPalette(dark_palette())
        QApplication.sendEvent(win, QEvent(QEvent.Type.ApplicationPaletteChange))
        assert qapp.palette().color(QPalette.ColorRole.Text).name() == DARK
        assert win.palette().color(QPalette.ColorRole.WindowText).name() == DARK
    finally:
        stop_watching(win.store)
        win.close()
        win.deleteLater()


def test_every_text_widget_in_the_window_has_a_dark_text_colour(qapp, tmp_path):
    """A cheap check over the whole widget tree, for anything the pixel test missed."""
    import gui.app as app_module
    qapp.setPalette(dark_palette())
    app_module.create_app([])
    write_chart(tmp_path, "sine", SINE)
    win = app_module.MainWindow(tmp_path)
    try:
        win.show()
        wait_until(qapp, lambda: win.store.entries
                   and all(e.checked for e in win.store.entries.values()))
        for where in ("list", "new", "preview"):
            win.route(where, "timingchart_sine")
            qapp.processEvents()
            for widget in win.findChildren(QPlainTextEdit):
                assert widget.palette().color(QPalette.ColorRole.Text).name() == DARK, \
                    f"{where}: {widget.objectName() or type(widget).__name__}"
    finally:
        stop_watching(win.store)
        win.close()
        win.deleteLater()
        qapp.setPalette(light_palette())
