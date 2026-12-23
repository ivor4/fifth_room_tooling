"""Desktop UI components (PySide6) built on top of services/ and domain/."""

from fifth_room_tooling.ui.app import create_application, main
from fifth_room_tooling.ui.main_window import MainWindow

__all__ = ["MainWindow", "create_application", "main"]
