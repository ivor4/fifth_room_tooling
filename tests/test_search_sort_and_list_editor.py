"""Tests for partial-substring search, numeric sorting on N, and reorderable list editor."""

import os
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QStyleOptionViewItem, QWidget

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.domain.models import Event, Room
from fifth_room_tooling.services.database_service import insert_row, load_from_excel
from fifth_room_tooling.services.reference_service import (
    filter_catalog_options,
    get_list_column_options,
)
from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.delegates import (
    ReferenceListCellEditor,
    SearchableComboBox,
    TypedComboBoxDelegate,
)
from fifth_room_tooling.ui.list_editor_dialog import ReferenceListEditorDialog
from fifth_room_tooling.ui.main_window import MainWindow
from fifth_room_tooling.ui.models import DatabaseTableModel
from fifth_room_tooling.ui.table_specs import TABLE_SPECS_BY_KEY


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


def test_partial_substring_search_across_typed_catalogs(
    qt_app: QApplication,
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database

    # Pure helper: partial substring and multi-token search (not prefix-only)
    action_ids = [a.action_id for a in db.actions]
    assert filter_catalog_options(action_ids, "box") == [
        "ACTION_EVENT_OPEN_BOX",
        "ACTION_EVENT_CLOSE_BOX",
        "ACTION_SET_BOX_OPEN",
    ]
    assert filter_catalog_options(action_ids, "open box") == [
        "ACTION_EVENT_OPEN_BOX",
        "ACTION_SET_BOX_OPEN",
    ]

    # SearchableComboBox in ACTIONS table for Type (ACTION_TYPE_*), TargetItem (ITEM_*),
    # TargetSound (SOUND_*)
    model = DatabaseTableModel()
    model.set_table(db, TABLE_SPECS_BY_KEY["ACTIONS"])
    parent = QWidget()
    delegate = TypedComboBoxDelegate(parent)

    # Column 3 = Type (ACTION_TYPES), Column 4 = TargetItem (ITEMS), Column 16 = TargetSound
    for col_idx, partial_query, expected_match in (
        (3, "dialogue", "ACTION_TYPE_START_DIALOGUE"),
        (4, "guide", "ITEM_NPC_GUIDE"),
        (16, "hello", "SOUND_HELLO"),
    ):
        cell_idx = model.index(1, col_idx)
        editor = delegate.createEditor(parent, QStyleOptionViewItem(), cell_idx)
        assert isinstance(editor, SearchableComboBox)
        editor.apply_search_query(partial_query)
        suggestions = editor.filtered_suggestions()
        assert expected_match in suggestions
        assert all(partial_query in s.lower() for s in suggestions)

    parent.deleteLater()


def test_column_n_sorts_numerically_not_lexicographically(qt_app: QApplication) -> None:
    window = MainWindow()
    try:
        window.open_excel_file(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        # Ensure EVENTS has > 12 rows so string sorting ('0', '1', '10', '11', '2') would fail
        for i in range(1, 13):
            insert_row(window.database, "events", Event(index=0, event_id=f"EVENT_NUM_{i:02d}"))

        window.select_table("EVENTS")
        window._proxy_model.sort(0, Qt.SortOrder.AscendingOrder)
        asc_values = [
            int(window._proxy_model.data(window._proxy_model.index(row, 0)))
            for row in range(window._proxy_model.rowCount())
        ]
        assert asc_values == sorted(asc_values)
        assert asc_values[:4] == [0, 1, 2, 3]
        assert asc_values[-1] >= 12

        window._proxy_model.sort(0, Qt.SortOrder.DescendingOrder)
        desc_values = [
            int(window._proxy_model.data(window._proxy_model.index(row, 0)))
            for row in range(window._proxy_model.rowCount())
        ]
        assert desc_values == sorted(desc_values, reverse=True)

        # Also check ROOMS where N starts at -1 (ROOM_NONE) and grows past 10
        for i in range(1, 12):
            insert_row(
                window.database,
                "rooms",
                Room(
                    index=0,
                    room_id=f"ROOM_TEST_{i:02d}",
                    background_sprites=["SPRITE_NONE"],
                    background_music=["SOUND_NONE"],
                    needed_background_sprites=["SPRITE_NONE"],
                    needed_items=["ITEM_NONE"],
                    needed_prefabs=["PREFAB_NONE"],
                    needed_sounds=["SOUND_NONE"],
                    background_action_conditions_6s=["UNCHAIN_NONE"],
                    on_entry_conditions=["UNCHAIN_NONE"],
                    on_exit_conditions=["UNCHAIN_NONE"],
                ),
            )
        window.select_table("ROOMS")
        window._proxy_model.sort(0, Qt.SortOrder.AscendingOrder)
        room_ns = [
            int(window._proxy_model.data(window._proxy_model.index(row, 0)))
            for row in range(window._proxy_model.rowCount())
        ]
        assert room_ns[0] == -1
        assert room_ns == sorted(room_ns)
    finally:
        window.close()


def test_list_editor_dialog_search_add_remove_reorder_and_swap(
    qt_app: QApplication,
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database
    action_options = get_list_column_options(db, "UNCHAIN_CONDITIONS", "TriggeredActions")
    assert action_options is not None

    dialog = ReferenceListEditorDialog(
        title="Editar TriggeredActions (ACTIONS)",
        target_table="ACTIONS",
        available_options=action_options,
        selected_values=["ACTION_EVENT_OPEN_BOX", "ACTION_SET_BOX_OPEN"],
    )
    try:
        # Partial search finds actions by interior substring
        dialog.filter_catalog("talk")
        assert dialog.visible_catalog_items() == ["ACTION_TALK_GUIDE"]

        # Add ACTION_TALK_GUIDE from filtered catalog
        dialog._catalog_list.setCurrentRow(0)
        dialog.add_selected_catalog_items()
        assert dialog.selected_values() == [
            "ACTION_EVENT_OPEN_BOX",
            "ACTION_SET_BOX_OPEN",
            "ACTION_TALK_GUIDE",
        ]

        # Move ACTION_TALK_GUIDE up by one position
        dialog._select_right_rows([2])
        dialog.move_selected_up()
        assert dialog.selected_values() == [
            "ACTION_EVENT_OPEN_BOX",
            "ACTION_TALK_GUIDE",
            "ACTION_SET_BOX_OPEN",
        ]

        # Swap first and last actions directly
        dialog._select_right_rows([0, 2])
        assert dialog._btn_swap.isEnabled()
        assert dialog.swap_selected_items()
        assert dialog.selected_values() == [
            "ACTION_SET_BOX_OPEN",
            "ACTION_TALK_GUIDE",
            "ACTION_EVENT_OPEN_BOX",
        ]

        # Move first item down
        dialog._select_right_rows([0])
        dialog.move_selected_down()
        assert dialog.selected_values() == [
            "ACTION_TALK_GUIDE",
            "ACTION_SET_BOX_OPEN",
            "ACTION_EVENT_OPEN_BOX",
        ]

        # Remove middle item
        dialog._select_right_rows([1])
        dialog.remove_selected_items()
        assert dialog.selected_values() == [
            "ACTION_TALK_GUIDE",
            "ACTION_EVENT_OPEN_BOX",
        ]
    finally:
        dialog.close()


def test_dialogs_dialog_options_and_unchainers_expose_list_editor_with_undo(
    qt_app: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = MainWindow()
    try:
        window.open_excel_file(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        # Verify DIALOGS, DIALOG_OPTIONS, UNCHAIN_CONDITIONS, and ACTION_CONDITIONS
        # all expose both the inline ReferenceListCellEditor and context-menu 'Editar lista...'
        checks = [
            ("DIALOGS", 2, 3, "DIALOG_OPTIONS"),
            ("DIALOG_OPTIONS", 2, 4, "ACTIONS"),
            ("UNCHAIN_CONDITIONS", 1, 8, "ACTIONS"),
            ("ACTION_CONDITIONS", 1, 8, "ACTIONS"),
        ]
        for table_key, row_idx, col_idx, target_table in checks:
            window.select_table(table_key)
            proxy_idx = window._proxy_model.mapFromSource(window.table_model.index(row_idx, col_idx))
            menu = window.build_context_menu_for_index(proxy_idx)
            assert any(a.text() == f"Editar lista ({target_table})..." for a in menu.actions())

            editor = window._table_delegate.createEditor(
                window._table_view,
                QStyleOptionViewItem(),
                proxy_idx,
            )
            assert isinstance(editor, ReferenceListCellEditor)
            editor.deleteLater()

        # Simulate accepting the dialog on UNCHAIN_CONDITIONS.TriggeredActions -> updates + undoable
        window.select_table("UNCHAIN_CONDITIONS")
        original = list(window.database.unchain_conditions[1].triggered_actions)
        proxy_unchain = window._proxy_model.mapFromSource(window.table_model.index(1, 8))

        def _fake_exec(self_dialog: ReferenceListEditorDialog) -> int:
            self_dialog.add_value("ACTION_TALK_GUIDE")
            self_dialog.swap_items(0, 1)
            return int(QDialog.DialogCode.Accepted)

        monkeypatch.setattr(ReferenceListEditorDialog, "exec", _fake_exec)
        assert window.open_list_editor_for_index(proxy_unchain)
        assert window.database.unchain_conditions[1].triggered_actions == [
            "ACTION_TALK_GUIDE",
            *original,
        ]

        # Undo restores previous action list atomically
        window.undo_stack.undo()
        assert window.database.unchain_conditions[1].triggered_actions == original
    finally:
        window.close()

