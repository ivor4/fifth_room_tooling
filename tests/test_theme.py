"""Tests for Fifth Room Studio Dark & Light themes and live theme switching."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.main_window import MainWindow
from fifth_room_tooling.ui.theme import (
    DARK_THEME,
    LIGHT_THEME,
    ThemeName,
    apply_theme,
    build_palette,
    build_stylesheet,
    get_theme_tokens,
)


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    return create_application(["pytest"])


def test_theme_tokens_and_stylesheet_generation() -> None:
    assert get_theme_tokens(ThemeName.DARK) is DARK_THEME
    assert get_theme_tokens(ThemeName.LIGHT) is LIGHT_THEME

    dark_qss = build_stylesheet(DARK_THEME)
    light_qss = build_stylesheet(LIGHT_THEME)
    assert DARK_THEME.accent in dark_qss
    assert LIGHT_THEME.accent in light_qss
    assert "QTableView" in dark_qss
    assert "QComboBox" in dark_qss
    assert "validationBadge" in dark_qss

    palette = build_palette(DARK_THEME)
    assert palette.window().color().name().lower() == DARK_THEME.window_bg.lower()


def test_mainwindow_defaults_to_dark_theme_and_toggles_cleanly(qt_app: QApplication) -> None:
    window = MainWindow()
    try:
        assert window.active_theme is ThemeName.DARK
        assert window._act_theme_dark.isChecked()
        assert not window._act_theme_light.isChecked()
        assert DARK_THEME.window_bg in qt_app.styleSheet()

        window.set_theme(ThemeName.LIGHT)
        assert window.active_theme is ThemeName.LIGHT
        assert window._act_theme_light.isChecked()
        assert not window._act_theme_dark.isChecked()
        assert LIGHT_THEME.window_bg in qt_app.styleSheet()

        # Restore dark theme
        tokens = apply_theme(qt_app, ThemeName.DARK)
        assert tokens is DARK_THEME
        window.set_theme(ThemeName.DARK)
        assert window.active_theme is ThemeName.DARK
    finally:
        window.close()

