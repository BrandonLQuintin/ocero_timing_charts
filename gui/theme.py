"""gui/theme.py: the look of the window: font stack, palette and style sheet.

The look must not depend on the desktop theme. On a dark theme (KDE, or Windows
in dark mode) Qt hands every widget a light default text colour, which turns
text white on this app's white boxes. So the app sets a complete light palette
itself and gives every styled surface an explicit text colour.
"""

from PySide6.QtGui import QColor, QPalette

# First family that is installed wins. Windows first (the target), then the
# usual Linux/macOS Japanese fonts, so screenshots look right elsewhere too.
FONT_FAMILIES = (
    "Yu Gothic UI", "Meiryo", "Noto Sans CJK JP", "Noto Sans JP",
    "TakaoGothic", "IPAGothic", "Hiragino Sans",
)

TEXT = "#111827"
TEXT_DISABLED = "#9CA3AF"

_PALETTE = {
    QPalette.ColorRole.Window: "#F4F5F7",
    QPalette.ColorRole.WindowText: TEXT,
    QPalette.ColorRole.Base: "#FFFFFF",
    QPalette.ColorRole.AlternateBase: "#F9FAFB",
    QPalette.ColorRole.Text: TEXT,
    QPalette.ColorRole.Button: "#FFFFFF",
    QPalette.ColorRole.ButtonText: "#1F2937",
    QPalette.ColorRole.BrightText: "#FFFFFF",
    QPalette.ColorRole.Light: "#FFFFFF",
    QPalette.ColorRole.Midlight: "#F9FAFB",
    QPalette.ColorRole.Mid: "#E5E7EB",
    QPalette.ColorRole.Dark: TEXT_DISABLED,
    QPalette.ColorRole.Shadow: "#6B7280",
    QPalette.ColorRole.Highlight: "#2563EB",
    QPalette.ColorRole.HighlightedText: "#FFFFFF",
    QPalette.ColorRole.ToolTipBase: "#111827",
    QPalette.ColorRole.ToolTipText: "#FFFFFF",
    QPalette.ColorRole.Link: "#2563EB",
    QPalette.ColorRole.LinkVisited: "#1D4ED8",
    QPalette.ColorRole.PlaceholderText: TEXT_DISABLED,
}
# QPalette::Accent only exists from Qt 6.6 on; requirements allow 6.5
_ACCENT = getattr(QPalette.ColorRole, "Accent", None)
if _ACCENT is not None:
    _PALETTE[_ACCENT] = "#2563EB"


def light_palette():
    """A complete light palette, whatever the desktop theme is."""
    palette = QPalette()
    for role, name in _PALETTE.items():
        palette.setColor(role, QColor(name))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text,
                 QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(TEXT_DISABLED))
    return palette


STYLE_SHEET = """
/* ---- baseline: never depend on the desktop theme's text colour ---- */
QWidget { color: #111827; }

/* ---- roles (set with setObjectName) ---- */
QMainWindow, QWidget#page { background: #F4F5F7; color: #111827; }
QLabel { background: transparent; }
QLabel#pageTitle { font-size: 20pt; font-weight: 700; color: #111827; }
QLabel#heading { font-size: 14pt; font-weight: 600; color: #111827; }
QLabel#subtitle { font-size: 10.5pt; color: #6B7280; }
QLabel#hint { font-size: 9.5pt; color: #6B7280; }
QLabel#example { font-size: 10pt; color: #374151; background: #FFFFFF;
                 border: 1px solid #E3E6EB; border-radius: 8px; padding: 10px 14px; }
QLabel#cardTitle { font-size: 12.5pt; font-weight: 600; color: #111827; }
QLabel#fileName { font-family: "Consolas", "Cascadia Mono", "Menlo", "DejaVu Sans Mono", monospace;
                  font-size: 9pt; color: #6B7280; }
QLabel#meta { font-size: 9.5pt; color: #6B7280; }
QLabel#errorText { font-size: 9.5pt; color: #B91C1C; }
QLabel#status { font-size: 10pt; color: #374151; }
QLabel#statusError { font-size: 10pt; color: #B91C1C; }
QLabel#copied { font-size: 10pt; font-weight: 600; color: #059669; }
QLabel#zoomLabel { font-size: 9.5pt; color: #6B7280; }
QLabel#bannerOk { background: #ECFDF5; color: #065F46; border: 1px solid #A7F3D0;
                  border-radius: 8px; padding: 12px 16px; font-size: 12.5pt; font-weight: 700; }
QLabel#bannerError { background: #FEF2F2; color: #991B1B; border: 1px solid #FECACA;
                     border-radius: 8px; padding: 12px 16px; font-size: 12.5pt; font-weight: 700; }

/* ---- cards ---- */
QFrame#card { background: #FFFFFF; border: 1px solid #E3E6EB; border-radius: 12px; }
QFrame#card:hover { border: 1px solid #93C5FD; }
QFrame#cardError { background: #FEF2F2; border: 1px solid #FECACA; border-radius: 12px; }
QFrame#cardDraft { background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 12px; }
QLabel#thumb { background: #F9FAFB; border: 1px solid #E5E7EB; border-radius: 8px;
               color: #9CA3AF; font-size: 9.5pt; }
QLabel#picture { background: #FFFFFF; border: 1px solid #E3E6EB; border-radius: 8px; }

/* ---- inputs ---- */
QPlainTextEdit { background: #FFFFFF; color: #111827; border: 1px solid #D1D5DB;
                 border-radius: 8px; padding: 8px; selection-background-color: #BFDBFE;
                 selection-color: #111827; }
QPlainTextEdit:focus { border: 1px solid #2563EB; }
QPlainTextEdit:read-only { background: #F9FAFB; color: #111827; }
QPlainTextEdit#code { font-family: "Consolas", "Cascadia Mono", "Menlo", "DejaVu Sans Mono",
                      monospace; font-size: 9.5pt; }
QLineEdit { background: #FFFFFF; color: #111827; border: 1px solid #D1D5DB; border-radius: 8px;
            padding: 7px 10px; selection-background-color: #BFDBFE; selection-color: #111827; }
QLineEdit:focus { border: 1px solid #2563EB; }
QRadioButton { color: #111827; spacing: 8px; }

/* ---- buttons ---- */
QPushButton[variant="primary"] { background: #2563EB; color: #FFFFFF; border: none;
                                 border-radius: 8px; padding: 9px 20px; font-weight: 600; }
QPushButton[variant="primary"]:hover { background: #1D4ED8; }
QPushButton[variant="primary"]:pressed { background: #1E40AF; }
QPushButton[variant="primary"]:disabled { background: #A5B4FC; }
QPushButton[variant="secondary"] { background: #FFFFFF; color: #1F2937; border: 1px solid #D1D5DB;
                                   border-radius: 8px; padding: 8px 16px; }
QPushButton[variant="secondary"]:hover { background: #F9FAFB; border: 1px solid #9CA3AF; }
QPushButton[variant="secondary"]:pressed { background: #F3F4F6; }
QPushButton[variant="secondary"]:disabled { color: #9CA3AF; border-color: #E5E7EB; }
QPushButton[variant="danger"] { background: #FFFFFF; color: #DC2626; border: 1px solid #FECACA;
                                border-radius: 8px; padding: 8px 16px; }
QPushButton[variant="danger"]:hover { background: #FEF2F2; border: 1px solid #F87171; }
QPushButton[variant="link"] { background: transparent; border: none; color: #2563EB;
                              padding: 4px 6px; text-align: left; }
QPushButton[variant="link"]:hover { color: #1D4ED8; text-decoration: underline; }
QPushButton[variant="link"]:disabled { color: #9CA3AF; }
/* the list's 並べ替え: two tabs and the direction arrow */
QWidget#sortControl QPushButton[variant="tab"] { background: transparent; border: none; color: #6B7280;
                              border-radius: 6px; padding: 4px 10px; font-size: 9.5pt; }
/* hover #E5E7EB and pressed #D1D5DB: #F3F4F6 would vanish into the page's own #F4F5F7 */
QWidget#sortControl QPushButton[variant="tab"]:hover { background: #E5E7EB; color: #111827; }
QWidget#sortControl QPushButton[variant="tab"]:pressed { background: #D1D5DB; }
QWidget#sortControl QPushButton[variant="tab"]:checked { background: #DBEAFE; color: #1D4ED8; font-weight: 600; }
QWidget#sortControl QPushButton[variant="tab"]:checked:hover { background: #BFDBFE; color: #1E40AF; }
QWidget#sortControl QPushButton[variant="tab"]:focus,
QWidget#sortControl QPushButton[variant="direction"]:focus { outline: 2px solid #93C5FD; }
QWidget#sortControl QPushButton[variant="direction"] { background: transparent; border: none; color: #374151;
                              border-radius: 6px; padding: 4px 6px; min-width: 24px; font-size: 12pt; }
QWidget#sortControl QPushButton[variant="direction"]:hover { background: #E5E7EB; color: #111827; }
QWidget#sortControl QPushButton[variant="direction"]:pressed { background: #D1D5DB; }
QPushButton#back { background: transparent; border: none; color: #374151; padding: 6px 8px;
                   font-size: 11pt; }
QPushButton#back:hover { color: #2563EB; }
QToolButton#more { background: transparent; border: none; border-radius: 6px;
                   font-size: 14pt; padding: 2px 12px; color: #374151; }
QToolButton#more:hover { background: #F3F4F6; }
QToolButton#more::menu-indicator { image: none; width: 0px; }

QMenu { background: #FFFFFF; color: #111827; border: 1px solid #E5E7EB; border-radius: 8px; padding: 6px; }
QMenu::item { padding: 6px 28px 6px 14px; border-radius: 6px; }
QMenu::item:selected { background: #EFF6FF; color: #1D4ED8; }
QMenu::item:disabled { color: #9CA3AF; }

/* ---- wizard stepper ---- */
QLabel#stepDot { font-size: 10pt; font-weight: 700; background: #E5E7EB; color: #9CA3AF;
                 border-radius: 14px; }
QLabel#stepDot[state="current"] { background: #2563EB; color: #FFFFFF; }
QLabel#stepDot[state="done"] { background: #DBEAFE; color: #1D4ED8; }
QLabel#stepName { font-size: 10.5pt; font-weight: 600; color: #9CA3AF; }
QLabel#stepName[state="current"], QLabel#stepName[state="done"] { color: #111827; }
QFrame#stepLine { background: #E5E7EB; border: none; }
QFrame#stepLine[state="done"] { background: #93C5FD; }

/* ---- scroll areas and preview ---- */
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QWidget#cardsHost { background: transparent; }
QGraphicsView#preview { background: #FFFFFF; border: 1px solid #E3E6EB; border-radius: 8px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #D1D5DB; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #9CA3AF; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

QMessageBox { background: #FFFFFF; color: #111827; }
QDialog { background: #F4F5F7; color: #111827; }
QToolTip { background: #111827; color: #FFFFFF; border: none; padding: 6px 8px; }
"""
