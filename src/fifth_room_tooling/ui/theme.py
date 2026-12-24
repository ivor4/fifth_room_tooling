"""Cohesive Fifth Room Studio visual themes (Dark & Light) for PySide6."""

from dataclasses import dataclass
from enum import StrEnum

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


class ThemeName(StrEnum):
    """Supported application visual themes."""

    DARK = "dark"
    LIGHT = "light"


@dataclass(frozen=True)
class ThemeTokens:
    """Typed color tokens shared by the QSS stylesheet, QPalette, and Qt item models."""

    name: ThemeName
    window_bg: str
    panel_bg: str
    surface_bg: str
    surface_alt_bg: str
    elevated_bg: str
    header_bg: str
    border: str
    border_subtle: str
    splitter: str
    text_primary: str
    text_secondary: str
    text_muted: str
    text_disabled: str
    accent: str
    accent_secondary: str
    accent_hover: str
    accent_pressed: str
    selection_bg: str
    selection_text: str
    readonly_cell_bg: str
    readonly_cell_fg: str
    invalid_cell_bg: str
    invalid_cell_fg: str
    error_bg: str
    error_fg: str
    error_border: str
    warning_bg: str
    warning_fg: str
    warning_border: str
    ok_bg: str
    ok_fg: str
    ok_border: str


DARK_THEME = ThemeTokens(
    name=ThemeName.DARK,
    window_bg="#0F131A",
    panel_bg="#141923",
    surface_bg="#181F2C",
    surface_alt_bg="#1D2535",
    elevated_bg="#232D40",
    header_bg="#151B27",
    border="#2B364A",
    border_subtle="#20293A",
    splitter="#1E2736",
    text_primary="#E6EDF7",
    text_secondary="#B2C0D4",
    text_muted="#7E8EA8",
    text_disabled="#4E5B70",
    accent="#38BDF8",
    accent_secondary="#6366F1",
    accent_hover="#56CCF9",
    accent_pressed="#0EA5E9",
    selection_bg="#1E3A5F",
    selection_text="#F8FAFC",
    readonly_cell_bg="#131924",
    readonly_cell_fg="#8394AE",
    invalid_cell_bg="#3A1C24",
    invalid_cell_fg="#FCA5A5",
    error_bg="#2D161C",
    error_fg="#FCA5A5",
    error_border="#881337",
    warning_bg="#2C2313",
    warning_fg="#FCD34D",
    warning_border="#92400E",
    ok_bg="#112A22",
    ok_fg="#6EE7B7",
    ok_border="#065F46",
)

LIGHT_THEME = ThemeTokens(
    name=ThemeName.LIGHT,
    window_bg="#EEF2F7",
    panel_bg="#F6F8FC",
    surface_bg="#FFFFFF",
    surface_alt_bg="#F4F7FB",
    elevated_bg="#E7EDF6",
    header_bg="#EBF0F7",
    border="#CBD5E1",
    border_subtle="#E2E8F0",
    splitter="#D5DEE9",
    text_primary="#0F172A",
    text_secondary="#334155",
    text_muted="#64748B",
    text_disabled="#94A3B8",
    accent="#0284C7",
    accent_secondary="#4F46E5",
    accent_hover="#0369A1",
    accent_pressed="#075985",
    selection_bg="#DBEAFE",
    selection_text="#0F172A",
    readonly_cell_bg="#F1F5F9",
    readonly_cell_fg="#64748B",
    invalid_cell_bg="#FEE2E2",
    invalid_cell_fg="#B91C1C",
    error_bg="#FEF2F2",
    error_fg="#B91C1C",
    error_border="#FCA5A5",
    warning_bg="#FFFBEB",
    warning_fg="#B45309",
    warning_border="#FCD34D",
    ok_bg="#ECFDF5",
    ok_fg="#047857",
    ok_border="#6EE7B7",
)

_THEMES: dict[ThemeName, ThemeTokens] = {
    ThemeName.DARK: DARK_THEME,
    ThemeName.LIGHT: LIGHT_THEME,
}


def get_theme_tokens(theme: ThemeName) -> ThemeTokens:
    """Return the ThemeTokens for the requested ThemeName."""
    return _THEMES[theme]


def build_palette(t: ThemeTokens) -> QPalette:
    """Build a QPalette matching the given ThemeTokens."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(t.window_bg))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(t.text_primary))
    palette.setColor(QPalette.ColorRole.Base, QColor(t.surface_bg))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(t.surface_alt_bg))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(t.elevated_bg))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(t.text_primary))
    palette.setColor(QPalette.ColorRole.Text, QColor(t.text_primary))
    palette.setColor(QPalette.ColorRole.Button, QColor(t.panel_bg))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(t.text_primary))
    palette.setColor(QPalette.ColorRole.BrightText, QColor(t.accent))
    palette.setColor(QPalette.ColorRole.Link, QColor(t.accent))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(t.selection_bg))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(t.selection_text))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(t.text_muted))

    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(t.text_disabled)
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(t.text_disabled)
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor(t.text_disabled)
    )
    return palette


def build_stylesheet(t: ThemeTokens) -> str:
    """Generate the complete Qt Style Sheet (QSS) for the given ThemeTokens."""
    return f"""
QWidget {{
    background-color: {t.window_bg};
    color: {t.text_primary};
    font-family: "Segoe UI", "Inter", "Helvetica Neue", sans-serif;
    font-size: 10pt;
}}

QMainWindow {{
    background-color: {t.window_bg};
}}

/* Menu Bar & Popups */
QMenuBar {{
    background-color: {t.panel_bg};
    color: {t.text_primary};
    border-bottom: 1px solid {t.border_subtle};
    padding: 3px 6px;
    spacing: 4px;
}}

QMenuBar::item {{
    background: transparent;
    padding: 5px 10px;
    border-radius: 5px;
}}

QMenuBar::item:selected {{
    background-color: {t.elevated_bg};
    color: {t.accent};
}}

QMenu {{
    background-color: {t.panel_bg};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 7px;
    padding: 5px;
}}

QMenu::item {{
    padding: 6px 26px 6px 14px;
    border-radius: 5px;
}}

QMenu::item:selected {{
    background-color: {t.selection_bg};
    color: {t.selection_text};
}}

QMenu::item:disabled {{
    color: {t.text_disabled};
}}

QMenu::separator {{
    height: 1px;
    background-color: {t.border_subtle};
    margin: 4px 8px;
}}

/* Toolbar */
QToolBar {{
    background-color: {t.panel_bg};
    border: none;
    border-bottom: 1px solid {t.border};
    padding: 5px 8px;
    spacing: 4px;
}}

QToolBar::separator {{
    width: 1px;
    background-color: {t.border};
    margin: 4px 6px;
}}

QToolButton {{
    background-color: transparent;
    color: {t.text_primary};
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 5px 10px;
    font-weight: 500;
}}

QToolButton:hover {{
    background-color: {t.elevated_bg};
    border-color: {t.border};
    color: {t.accent};
}}

QToolButton:pressed {{
    background-color: {t.selection_bg};
    border-color: {t.accent};
}}

QToolButton:disabled {{
    color: {t.text_disabled};
}}

/* Search Bar */
QLineEdit#searchInput {{
    background-color: {t.surface_bg};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 14px;
    padding: 5px 12px;
    selection-background-color: {t.selection_bg};
    selection-color: {t.selection_text};
}}

QLineEdit#searchInput:focus {{
    border: 1px solid {t.accent};
    background-color: {t.surface_alt_bg};
}}

/* Cards & Labels */
QWidget#tableCard, QWidget#validationCard {{
    background-color: {t.panel_bg};
    border: 1px solid {t.border_subtle};
    border-radius: 8px;
}}

QLabel {{
    background-color: transparent;
}}

QLabel#tableTitleLabel {{
    color: {t.text_primary};
    font-size: 11.5pt;
    font-weight: 700;
}}

QLabel#tableInfoLabel {{
    color: {t.text_muted};
    font-size: 9.5pt;
}}

QLabel#sectionTitleLabel {{
    color: {t.text_secondary};
    font-size: 10pt;
    font-weight: 600;
}}

QLabel#validationBadge {{
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 9pt;
    font-weight: 600;
    border: 1px solid {t.border};
    background-color: {t.surface_bg};
    color: {t.text_muted};
}}

QLabel#validationBadge[state="ok"] {{
    background-color: {t.ok_bg};
    color: {t.ok_fg};
    border-color: {t.ok_border};
}}

QLabel#validationBadge[state="warning"] {{
    background-color: {t.warning_bg};
    color: {t.warning_fg};
    border-color: {t.warning_border};
}}

QLabel#validationBadge[state="error"] {{
    background-color: {t.error_bg};
    color: {t.error_fg};
    border-color: {t.error_border};
}}

/* Sidebar Tree */
QTreeWidget#sidebarTree {{
    background-color: {t.panel_bg};
    color: {t.text_primary};
    border: 1px solid {t.border_subtle};
    border-radius: 8px;
    padding: 4px;
    outline: none;
}}

QTreeWidget#sidebarTree::item {{
    padding: 5px 8px;
    border-radius: 5px;
    margin: 1px 2px;
}}

QTreeWidget#sidebarTree::item:hover {{
    background-color: {t.elevated_bg};
}}

QTreeWidget#sidebarTree::item:selected {{
    background-color: {t.selection_bg};
    color: {t.selection_text};
    border-left: 3px solid {t.accent};
    font-weight: 600;
}}

/* Tables & Headers */
QTableView {{
    background-color: {t.surface_bg};
    alternate-background-color: {t.surface_alt_bg};
    color: {t.text_primary};
    gridline-color: {t.border_subtle};
    border: 1px solid {t.border};
    border-radius: 6px;
    selection-background-color: {t.selection_bg};
    selection-color: {t.selection_text};
    outline: none;
}}

QTableView::item {{
    padding: 4px 8px;
}}

QTableView::item:selected {{
    background-color: {t.selection_bg};
    color: {t.selection_text};
}}

QHeaderView::section {{
    background-color: {t.header_bg};
    color: {t.text_secondary};
    padding: 6px 8px;
    border: none;
    border-right: 1px solid {t.border_subtle};
    border-bottom: 2px solid {t.border};
    font-weight: 600;
}}

QHeaderView::section:hover {{
    color: {t.accent};
    background-color: {t.elevated_bg};
}}

QTableCornerButton::section {{
    background-color: {t.header_bg};
    border: none;
    border-right: 1px solid {t.border_subtle};
    border-bottom: 2px solid {t.border};
}}

/* ComboBox & In-Cell Editors */
QComboBox {{
    background-color: {t.elevated_bg};
    color: {t.text_primary};
    border: 1px solid {t.accent};
    border-radius: 4px;
    padding: 2px 8px;
    selection-background-color: {t.selection_bg};
    selection-color: {t.selection_text};
}}

QComboBox::drop-down {{
    border: none;
    width: 22px;
}}

QComboBox QAbstractItemView {{
    background-color: {t.panel_bg};
    color: {t.text_primary};
    border: 1px solid {t.accent};
    selection-background-color: {t.selection_bg};
    selection-color: {t.selection_text};
    outline: none;
}}

QLineEdit {{
    background-color: {t.elevated_bg};
    color: {t.text_primary};
    border: 1px solid {t.accent};
    border-radius: 3px;
    padding: 2px 6px;
    selection-background-color: {t.selection_bg};
    selection-color: {t.selection_text};
}}

/* Splitters */
QSplitter::handle {{
    background-color: {t.splitter};
    border-radius: 2px;
}}

QSplitter::handle:horizontal {{
    width: 5px;
    margin: 4px 2px;
}}

QSplitter::handle:vertical {{
    height: 5px;
    margin: 2px 4px;
}}

QSplitter::handle:hover {{
    background-color: {t.accent};
}}

/* Scrollbars */
QScrollBar:vertical {{
    background-color: {t.panel_bg};
    width: 10px;
    margin: 0px;
    border-radius: 5px;
}}

QScrollBar::handle:vertical {{
    background-color: {t.border};
    min-height: 28px;
    border-radius: 5px;
    margin: 2px;
}}

QScrollBar::handle:vertical:hover {{
    background-color: {t.accent};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background-color: {t.panel_bg};
    height: 10px;
    margin: 0px;
    border-radius: 5px;
}}

QScrollBar::handle:horizontal {{
    background-color: {t.border};
    min-width: 28px;
    border-radius: 5px;
    margin: 2px;
}}

QScrollBar::handle:horizontal:hover {{
    background-color: {t.accent};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* Status Bar & Progress Bar */
QStatusBar {{
    background-color: {t.panel_bg};
    color: {t.text_secondary};
    border-top: 1px solid {t.border};
    padding: 2px 8px;
}}

QStatusBar::item {{
    border: none;
}}

QProgressBar {{
    background-color: {t.surface_bg};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 7px;
    text-align: center;
    font-size: 8.5pt;
    font-weight: 600;
    min-height: 14px;
}}

QProgressBar::chunk {{
    border-radius: 6px;
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 {t.accent},
        stop: 1 {t.accent_secondary}
    );
}}

/* Tooltips, Lists & Buttons */
QDialog {{
    background-color: {t.window_bg};
}}

QListWidget {{
    background-color: {t.surface_bg};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 6px;
    padding: 4px;
    outline: none;
}}

QListWidget::item {{
    padding: 5px 8px;
    border-radius: 4px;
    margin: 1px 0px;
}}

QListWidget::item:hover {{
    background-color: {t.elevated_bg};
}}

QListWidget::item:selected {{
    background-color: {t.selection_bg};
    color: {t.selection_text};
    border-left: 3px solid {t.accent};
}}

QToolTip {{
    background-color: {t.elevated_bg};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 5px;
    padding: 5px 8px;
}}

QPushButton {{
    background-color: {t.elevated_bg};
    color: {t.text_primary};
    border: 1px solid {t.border};
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 500;
}}

QPushButton:hover {{
    border-color: {t.accent};
    color: {t.accent};
}}

QPushButton:pressed {{
    background-color: {t.selection_bg};
}}

QPushButton:disabled {{
    background-color: {t.panel_bg};
    color: {t.text_disabled};
    border-color: {t.border_subtle};
}}

/* Bottom Tool Tabs (Validation & Find All References) */
QTabWidget#bottomToolTabs::pane {{
    background-color: {t.panel_bg};
    border: 1px solid {t.border_subtle};
    border-radius: 8px;
    top: -1px;
}}

QTabWidget#bottomToolTabs > QTabBar::tab {{
    background-color: {t.surface_bg};
    color: {t.text_secondary};
    border: 1px solid {t.border_subtle};
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 5px 12px;
    margin-right: 3px;
    font-weight: 500;
}}

QTabWidget#bottomToolTabs > QTabBar::tab:selected {{
    background-color: {t.panel_bg};
    color: {t.accent};
    border-color: {t.border};
    font-weight: 600;
}}

QTabWidget#bottomToolTabs > QTabBar::tab:hover:!selected {{
    background-color: {t.elevated_bg};
    color: {t.text_primary};
}}
"""


def apply_theme(app: QApplication, theme: ThemeName = ThemeName.DARK) -> ThemeTokens:
    """Apply the selected Fifth Room Studio theme to a QApplication instance."""
    tokens = get_theme_tokens(theme)
    app.setStyle("Fusion")
    app.setPalette(build_palette(tokens))
    app.setStyleSheet(build_stylesheet(tokens))
    return tokens

