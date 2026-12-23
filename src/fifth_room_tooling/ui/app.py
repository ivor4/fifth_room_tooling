"""Desktop application entry point for Fifth Room Tooling."""

import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtWidgets import QApplication

from fifth_room_tooling.config import get_default_config
from fifth_room_tooling.ui.main_window import MainWindow
from fifth_room_tooling.ui.theme import ThemeName, apply_theme


def create_application(
    argv: Sequence[str] | None = None,
    *,
    theme: ThemeName = ThemeName.DARK,
) -> QApplication:
    """Return an existing QApplication or create a new one with the studio theme applied."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    args = list(argv) if argv is not None else list(sys.argv)
    app = QApplication(args)
    apply_theme(app, theme)
    return app


def main(argv: Sequence[str] | None = None) -> int:
    """Launch the Fifth Room Tooling desktop application."""
    args = list(argv) if argv is not None else list(sys.argv)
    app = create_application(args)
    config = get_default_config()
    window = MainWindow(config=config)
    window.show()

    if len(args) > 1:
        candidate = Path(args[1])
        if candidate.exists():
            window.open_excel_file(candidate)

    return app.exec()

