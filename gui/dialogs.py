"""gui/dialogs.py: confirmation and message boxes.

Kept in one place so the wording is Japanese and consistent, and so headless
tests can replace :func:`confirm` instead of waiting for a human.
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox

from . import strings as S


def confirm(parent, title, text, yes_text, no_text=S.CANCEL):
    """Ask a yes/no question. Returns True only for the yes button.

    The safe answer is the default: these questions ask for something
    destructive (delete, overwrite), so pressing Enter must not confirm it.
    """
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    yes = box.addButton(yes_text, QMessageBox.ButtonRole.AcceptRole)
    no = box.addButton(no_text, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(no)
    box.exec()
    return box.clickedButton() is yes


def warn(parent, title, text):
    QMessageBox.warning(parent, title, text)
