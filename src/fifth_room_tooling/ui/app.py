"""Desktop application entry point for Fifth Room Tooling."""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import replace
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
    app.setQuitOnLastWindowClosed(True)
    apply_theme(app, theme)
    return app


def _parse_cli_args(args: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="fifth-room-tooling",
        description="Fifth Room Tooling desktop editor with embedded MCP server.",
    )
    parser.add_argument(
        "csv_dir_pos",
        nargs="?",
        default=None,
        help="Optional CSV directory to open automatically at startup.",
    )
    parser.add_argument(
        "--csv-dir",
        dest="csv_dir_opt",
        default=None,
        help="Optional CSV directory to open automatically at startup.",
    )
    parser.add_argument(
        "--mcp-port",
        type=int,
        default=None,
        help="Override localhost MCP server port (default: 17577 or FIFTH_ROOM_MCP_PORT).",
    )
    parser.add_argument(
        "--no-mcp",
        action="store_true",
        help="Disable starting the embedded localhost MCP server.",
    )
    ns, _unknown = parser.parse_known_args(list(args[1:]))
    return ns


def main(argv: Sequence[str] | None = None) -> int:
    """Launch the Fifth Room Tooling desktop application with its embedded MCP server."""
    args = list(argv) if argv is not None else list(sys.argv)
    parsed = _parse_cli_args(args)
    app = create_application(args)

    config = get_default_config()
    if parsed.mcp_port is not None:
        config = replace(config, mcp_port=parsed.mcp_port)
    if parsed.no_mcp:
        config = replace(config, mcp_enabled=False)

    window = MainWindow(config=config, auto_start_mcp=config.mcp_enabled)
    app.aboutToQuit.connect(window.stop_mcp_server)
    window.show()

    raw_dir = parsed.csv_dir_opt or parsed.csv_dir_pos
    if raw_dir:
        candidate = Path(raw_dir)
        if candidate.is_dir():
            window.open_csv_directory(candidate)

    try:
        return app.exec()
    finally:
        window.stop_mcp_server()
