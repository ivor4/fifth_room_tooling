"""Offscreen Qt integration tests for CSV-first UI, Excel removal, and live MCP + Undo."""

import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.services.database_service import export_to_csv_dir, load_from_csv_dir
from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.main_window import MainWindow
from tests.test_csharp_codegen import _scaffold_gob3aq_tree
from tests.test_mcp_server import McpTestSession


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    return create_application(["pytest"])


def _wait_until(app: QApplication, predicate: Callable[[], bool], timeout_s: float = 5.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.01)
    app.processEvents()
    assert predicate(), "Timed out waiting for Qt condition."


def _run_http_while_pumping_qt(
    app: QApplication,
    fn: Callable[[], Any],
    timeout_s: float = 10.0,
) -> Any:
    """Execute an HTTP request in a worker thread while pumping the Qt event loop."""
    box: dict[str, Any] = {}
    done = threading.Event()

    def _worker() -> None:
        try:
            box["result"] = fn()
        except BaseException as exc:
            box["error"] = exc
        finally:
            done.set()

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    deadline = time.monotonic() + timeout_s
    while not done.is_set() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    thread.join(timeout=1.0)
    app.processEvents()
    assert done.is_set(), "Timed out waiting for MCP HTTP response while pumping Qt."
    if "error" in box:
        raise box["error"]
    return box["result"]


def test_excel_option_is_removed_and_csv_open_uses_ctrl_o(qt_app: QApplication) -> None:
    window = MainWindow()
    try:
        assert not hasattr(window, "_act_open")
        assert not hasattr(window, "open_excel_file")
        assert window._act_open_csv.text() == "Abrir carpeta CSV..."
        assert window._act_open_csv.shortcut() == QKeySequence("Ctrl+O")
        assert ".xlsx" not in window._table_title_label.text()

        # Verify no menu action mentions .xlsx
        for action in window.menuBar().actions():
            menu = action.menu()
            if menu is None:
                continue
            for sub in menu.actions():
                assert ".xlsx" not in sub.text().lower()
    finally:
        window.close()


def test_live_mainwindow_mcp_edits_sync_ui_support_undo_and_run_autogen(
    qt_app: QApplication,
    tmp_path: Path,
) -> None:
    seed_db = load_from_csv_dir(DEFAULT_SAMPLES_DIR / "minimal_valid_csv").database
    csv_dir, gob_root = _scaffold_gob3aq_tree(tmp_path, seed_db.varmap_modules)
    export_to_csv_dir(seed_db, csv_dir)

    window = MainWindow()
    try:
        # Start embedded MCP server on ephemeral port (no home discovery file during test)
        url = window.start_mcp_server(host="127.0.0.1", port=0, write_discovery_file=False)
        assert url is not None
        assert window.mcp_server_running
        assert url in window._mcp_status_label.text()

        session = McpTestSession(url)
        _run_http_while_pumping_qt(qt_app, session.initialize)

        # Before loading CSV folder, get_app_status reports database_loaded=False
        pre_status = _run_http_while_pumping_qt(qt_app, lambda: session.call_tool("get_app_status"))
        assert pre_status["database_loaded"] is False
        assert pre_status["autogenerate_ready"] is False

        # Open CSV folder -> immediately unlocks autogenerate & caches csv_dir
        window.open_csv_directory(csv_dir)
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None
        assert window.last_csv_export_dir == csv_dir
        assert window._act_update_autogen.isEnabled()

        status = _run_http_while_pumping_qt(qt_app, lambda: session.call_tool("get_app_status"))
        assert status["database_loaded"] is True
        assert status["autogenerate_ready"] is True
        assert status["csv_dir"] == str(csv_dir)

        # select_table via MCP updates live MainWindow table & selection
        _run_http_while_pumping_qt(
            qt_app,
            lambda: session.call_tool(
                "select_table", {"table": "SPRITES", "row_id": "SPRITE_GUIDE"}
            ),
        )
        assert window.table_model.spec is not None
        assert window.table_model.spec.key == "SPRITES"
        sel_rows = window._selected_source_rows()
        assert len(sel_rows) == 1
        assert window.database.sprites[sel_rows[0]].sprite_id == "SPRITE_GUIDE"

        # add_row via MCP updates live DB, UI, and QUndoStack
        items_before = len(window.database.items)
        added = _run_http_while_pumping_qt(
            qt_app,
            lambda: session.call_tool(
                "add_row",
                {
                    "table": "ITEMS",
                    "values": {
                        "ITEM_ID": "ITEM_LIVE_MCP",
                        "Name": "NAME_BOX",
                        "DefaultSprite": "SPRITE_BOX_CLOSED",
                        "PICKABLE": True,
                    },
                },
            ),
        )
        assert added["inserted_row"]["row_id"] == "ITEM_LIVE_MCP"
        assert len(window.database.items) == items_before + 1
        assert window.table_model.spec.key == "ITEMS"

        # update_row via MCP is atomic & undoable via Ctrl+Z
        _run_http_while_pumping_qt(
            qt_app,
            lambda: session.call_tool(
                "update_row",
                {
                    "table": "ITEMS",
                    "row_id": "ITEM_LIVE_MCP",
                    "values": {"DefaultSprite": "SPRITE_BOX_OPEN", "IDEA": True},
                },
            ),
        )
        live_item = next(i for i in window.database.items if i.item_id == "ITEM_LIVE_MCP")
        assert live_item.default_sprite_id == "SPRITE_BOX_OPEN"
        assert live_item.idea is True

        # Undo reverts update_row back to SPRITE_BOX_CLOSED & IDEA=False
        window.undo_stack.undo()
        qt_app.processEvents()
        live_item = next(i for i in window.database.items if i.item_id == "ITEM_LIVE_MCP")
        assert live_item.default_sprite_id == "SPRITE_BOX_CLOSED"
        assert live_item.idea is False

        # Redo reapplies update_row
        window.undo_stack.redo()
        qt_app.processEvents()
        live_item = next(i for i in window.database.items if i.item_id == "ITEM_LIVE_MCP")
        assert live_item.default_sprite_id == "SPRITE_BOX_OPEN"

        # update_autogenerated_files via MCP writes CSVs and C# files off the GUI thread
        autogen = _run_http_while_pumping_qt(
            qt_app, lambda: session.call_tool("update_autogenerated_files")
        )
        assert autogen["files_updated_count"] == 27 + len(window.database.varmap_modules)
        assert "ITEM_LIVE_MCP" in (csv_dir / "ITEMS.csv").read_text(encoding="utf-8")
        assert "ITEM_LIVE_MCP," in (
            gob_root / "Scripts" / "VARMAP" / "VARMAP_types_items.cs"
        ).read_text(encoding="utf-8")

        # delete_rows via MCP removes the item and Ctrl+Z restores it
        _run_http_while_pumping_qt(
            qt_app,
            lambda: session.call_tool(
                "delete_rows",
                {"table": "ITEMS", "row_ids": ["ITEM_LIVE_MCP"]},
            ),
        )
        assert len(window.database.items) == items_before
        window.undo_stack.undo()
        qt_app.processEvents()
        assert len(window.database.items) == items_before + 1
    finally:
        window.close()

    assert not window.mcp_server_running


def test_closing_window_stops_active_mcp_server_and_exits_event_loop(
    qt_app: QApplication,
) -> None:
    window = MainWindow()
    url = window.start_mcp_server(host="127.0.0.1", port=0, write_discovery_file=False)
    assert url is not None
    assert window.mcp_server_running

    # Open a live initialized session and leave it active while closing the window
    session = McpTestSession(url)
    _run_http_while_pumping_qt(qt_app, session.initialize)
    status = _run_http_while_pumping_qt(qt_app, lambda: session.call_tool("get_app_status"))
    assert status["mcp_url"] == url

    # Also verify stop -> restart works cleanly without leaving bridge stuck in shutdown mode
    window.stop_mcp_server()
    assert not window.mcp_server_running
    url2 = window.start_mcp_server(host="127.0.0.1", port=0, write_discovery_file=False)
    assert url2 is not None
    assert window.mcp_server_running
    session2 = McpTestSession(url2)
    _run_http_while_pumping_qt(qt_app, session2.initialize)
    status2 = _run_http_while_pumping_qt(qt_app, lambda: session2.call_tool("get_app_status"))
    assert status2["mcp_url"] == url2

    # Closing the window inside an active Qt event loop must stop MCP and quit QApplication
    window.show()
    QTimer.singleShot(50, window.close)
    exit_code = qt_app.exec()

    assert exit_code == 0
    assert not window.mcp_server_running
    assert window.mcp_server_url is None

    # Endpoint must no longer accept connections after window close
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with pytest.raises(urllib.error.URLError):
        opener.open(url2, timeout=1.0)
