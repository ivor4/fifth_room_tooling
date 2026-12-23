"""Headless PySide6 smoke tests for MainWindow, background workers, editing, and CSV export."""

import os
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from openpyxl import load_workbook
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.io.csv_exporter import CSV_TABLE_FILENAMES
from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.main_window import MainWindow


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
    assert predicate(), "Timed out waiting for Qt background worker condition."


def test_main_window_loads_sample_edits_validates_and_exports_csv(
    qt_app: QApplication,
    tmp_path: Path,
) -> None:
    sample_file = DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx"
    window = MainWindow()
    try:
        window.open_excel_file(sample_file)
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)

        assert window.database is not None
        assert window.issues_model.rowCount() == 0
        assert window.table_model.spec is not None
        assert window.table_model.spec.key == "ITEMS"
        assert window.table_model.rowCount() == 5

        # Inspect derived tables & read-only columns
        window.select_table("MEMENTO_PARENTS")
        children_idx = window.table_model.index(1, 6)
        assert window.table_model.data(children_idx) == "MEMENTO_BOX_1|MEMENTO_BOX_2"
        assert not (window.table_model.flags(children_idx) & Qt.ItemFlag.ItemIsEditable)

        window.select_table("EVENT_COMBIS")
        assert window.table_model.rowCount() == 6
        event_combi_flags = window.table_model.flags(window.table_model.index(0, 1))
        assert not (event_combi_flags & Qt.ItemFlag.ItemIsEditable)

        # Typed combobox columns reject out-of-catalog edits via setData
        window.select_table("ITEMS")
        default_sprite_idx = window.table_model.index(2, 5)
        assert not window.table_model.setData(default_sprite_idx, "SPRITE_MISSING_TEST")
        assert window.issues_model.rowCount() == 0

        # Legacy broken reference already in the database is preserved and surfaced in validation
        window.database.items[2].default_sprite_id = "SPRITE_MISSING_TEST"
        window.table_model.refresh()
        window.revalidate()
        assert window.issues_model.rowCount() >= 1
        first_issue = window.issues_model.issue_at(0)
        assert first_issue is not None
        assert first_issue.code == "BROKEN_REFERENCE"

        # Restore valid sprite reference via model edit -> validation clears
        assert window.table_model.setData(default_sprite_idx, "SPRITE_BOX_CLOSED")
        assert window.issues_model.rowCount() == 0

        # Add row inserts before ITEM_LAST sentinel
        window.add_row_to_current_table()
        assert window.table_model.rowCount() == 6
        assert window.database.items[-1].item_id == "ITEM_LAST"
        assert window.database.items[-2].item_id == "ITEM_NEW"

        # Export all 30 UPPERCASE CSVs asynchronously via QThreadPool
        assert window._act_export.text() == "Exportar todos los CSV..."
        out_dir = tmp_path / "ui_csv_export"
        window.export_csv_directory(out_dir)
        _wait_until(
            qt_app,
            lambda: not window._active_workers and window.last_export_summary is not None,
        )

        assert window.last_export_summary is not None
        assert not window.last_export_summary.has_errors
        assert window.last_export_summary.files_written_count == len(CSV_TABLE_FILENAMES)
        assert window.last_export_summary.total_rows > 0

        for filename in CSV_TABLE_FILENAMES:
            assert (out_dir / filename).exists(), f"Missing exported file {filename}"
    finally:
        window.close()


def test_main_window_reports_readable_error_on_invalid_workbook(
    qt_app: QApplication,
    sample_workbook_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wb = load_workbook(sample_workbook_path)
    del wb["SPRITES"]
    wb.save(sample_workbook_path)
    wb.close()

    shown_errors: list[tuple[str, str]] = []

    def _fake_critical(_parent: object, title: str, text: str) -> QMessageBox.StandardButton:
        shown_errors.append((title, text))
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QMessageBox, "critical", _fake_critical)

    window = MainWindow()
    try:
        window.open_excel_file(sample_workbook_path)
        _wait_until(qt_app, lambda: len(shown_errors) == 1 and not window._active_workers)

        assert window.database is None
        title, message = shown_errors[0]
        assert "Excel" in title
        assert "SPRITES" in message
    finally:
        window.close()

