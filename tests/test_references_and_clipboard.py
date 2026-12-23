"""Unit and offscreen Qt tests for reference resolution, 'Ir a...' menu, and row copy/paste."""

import os
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.domain.models import Sprite
from fifth_room_tooling.services.database_service import insert_row, load_from_excel
from fifth_room_tooling.services.reference_service import resolve_cell_references
from fifth_room_tooling.services.row_clipboard_service import (
    ColumnBinding,
    RowClipboardError,
    build_rows_from_clipboard,
    serialize_rows,
)
from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.main_window import MainWindow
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


def test_resolve_cell_references_single_list_negated_and_missing(
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database
    insert_row(db, "sprites", Sprite(index=0, sprite_id="SPRITE_BLANK", path="", atlas=""))

    # Single FK reference (e.g. SPRITE_BLANK)
    targets = resolve_cell_references(db, "ITEMS", "DefaultSprite", "SPRITE_BLANK")
    assert len(targets) == 1
    assert targets[0].target_table == "SPRITES"
    assert targets[0].exists
    assert targets[0].row_index is not None
    assert db.sprites[targets[0].row_index].sprite_id == "SPRITE_BLANK"

    # Missing reference is returned with exists=False
    missing = resolve_cell_references(db, "ITEMS", "DefaultSprite", "SPRITE_DOES_NOT_EXIST")
    assert len(missing) == 1
    assert missing[0].target_table == "SPRITES"
    assert not missing[0].exists
    assert missing[0].row_index is None

    # Comma-separated list column
    list_targets = resolve_cell_references(
        db, "ITEMS", "Sprites", "SPRITE_BOX_CLOSED, SPRITE_BOX_OPEN"
    )
    assert [t.lookup_id for t in list_targets] == ["SPRITE_BOX_CLOSED", "SPRITE_BOX_OPEN"]
    assert all(t.exists for t in list_targets)

    # Negated event reference resolves to EVENTS table
    neg_targets = resolve_cell_references(
        db, "ACTION_CONDITIONS", "NeededEvents", "(NOT)EVENT_BOX_OPENED"
    )
    assert len(neg_targets) == 1
    assert neg_targets[0].target_table == "EVENTS"
    assert neg_targets[0].lookup_id == "EVENT_BOX_OPENED"
    assert neg_targets[0].display_value == "(NOT)EVENT_BOX_OPENED"
    assert neg_targets[0].exists

    # Pipe-separated derived MEMENTO_PARENTS.Children resolves to MEMENTOS
    children_targets = resolve_cell_references(
        db, "MEMENTO_PARENTS", "Children", "MEMENTO_BOX_1|MEMENTO_BOX_2"
    )
    assert [t.target_table for t in children_targets] == ["MEMENTOS", "MEMENTOS"]
    assert [t.lookup_id for t in children_targets] == ["MEMENTO_BOX_1", "MEMENTO_BOX_2"]
    assert all(t.exists for t in children_targets)


def test_row_clipboard_service_roundtrip_and_validation(sample_workbook_path: Path) -> None:
    db = load_from_excel(sample_workbook_path).database
    spec = TABLE_SPECS_BY_KEY["ITEMS"]
    assert spec.default_row_factory is not None
    bindings = [
        ColumnBinding(c.header, c.getter, c.setter) for c in spec.columns_factory(db)
    ]

    serialized = serialize_rows(db, "ITEMS", bindings, [db.items[2]])
    pasted = build_rows_from_clipboard(
        db,
        "ITEMS",
        bindings,
        spec.default_row_factory,
        json_payload=serialized.json_payload,
    )
    assert len(pasted) == 1
    assert pasted[0].item_id == db.items[2].item_id
    assert pasted[0].sprite_ids == db.items[2].sprite_ids
    # Must be deep-copied (independent list instance)
    assert pasted[0].sprite_ids is not db.items[2].sprite_ids

    # Reject pasting into a different table when using structured payload
    with pytest.raises(RowClipboardError, match="no se pueden pegar"):
        build_rows_from_clipboard(
            db,
            "SPRITES",
            [
                ColumnBinding(c.header, c.getter, c.setter)
                for c in TABLE_SPECS_BY_KEY["SPRITES"].columns_factory(db)
            ],
            TABLE_SPECS_BY_KEY["SPRITES"].default_row_factory,  # type: ignore[arg-type]
            json_payload=serialized.json_payload,
        )

    # Reject TSV row with invalid combobox/catalog value
    bad_tsv = serialized.tsv_text.replace("SPRITE_BOX_CLOSED", "SPRITE_INVALID_CLIP", 1)
    # Replace in DefaultSprite (column index 5) explicitly
    cols = serialized.tsv_text.split("\t")
    cols[5] = "SPRITE_INVALID_CLIP"
    bad_tsv = "\t".join(cols)
    with pytest.raises(RowClipboardError, match="no está permitido"):
        build_rows_from_clipboard(
            db,
            "ITEMS",
            bindings,
            spec.default_row_factory,
            tsv_text=bad_tsv,
        )


def test_mainwindow_copy_paste_undo_and_goto_context_menu(qt_app: QApplication) -> None:
    window = MainWindow()
    try:
        window.open_excel_file(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        # Add SPRITE_BLANK and assign it to ITEM_BOX.DefaultSprite
        insert_row(
            window.database,
            "sprites",
            Sprite(index=0, sprite_id="SPRITE_BLANK", path="", atlas=""),
        )
        window.database.items[2].default_sprite_id = "SPRITE_BLANK"
        window.select_table("ITEMS")

        # 1. Context menu on DefaultSprite cell exposes enabled 'Ir a SPRITES: SPRITE_BLANK'
        src_idx = window.table_model.index(2, 5)
        proxy_idx = window._proxy_model.mapFromSource(src_idx)
        menu = window.build_context_menu_for_index(proxy_idx)
        goto_actions = [a for a in menu.actions() if a.text().startswith("Ir a SPRITES:")]
        assert len(goto_actions) == 1
        assert goto_actions[0].text() == "Ir a SPRITES: SPRITE_BLANK"
        assert goto_actions[0].isEnabled()

        # Triggering 'Ir a...' switches to SPRITES and selects SPRITE_BLANK
        goto_actions[0].trigger()
        assert window.table_model.spec is not None
        assert window.table_model.spec.key == "SPRITES"
        selected = window._selected_source_rows()
        assert len(selected) == 1
        assert window.database.sprites[selected[0]].sprite_id == "SPRITE_BLANK"

        # 2. Missing reference shows disabled informative action
        window.database.items[2].default_sprite_id = "SPRITE_GHOST"
        window.select_table("ITEMS")
        proxy_missing = window._proxy_model.mapFromSource(window.table_model.index(2, 5))
        missing_menu = window.build_context_menu_for_index(proxy_missing)
        missing_actions = [a for a in missing_menu.actions() if "SPRITE_GHOST" in a.text()]
        assert len(missing_actions) == 1
        assert not missing_actions[0].isEnabled()
        assert "no encontrado" in missing_actions[0].text()

        # Restore valid sprite before testing copy/paste
        window.database.items[2].default_sprite_id = "SPRITE_BLANK"
        window.table_model.refresh()

        # 3. Copy row 2 (ITEM_BOX) and paste -> inserts new row atomically & undoable
        initial_count = len(window.database.items)
        window._select_source_rows([2])
        assert window.copy_selected_rows()
        assert window.paste_rows()
        assert len(window.database.items) == initial_count + 1
        assert window.database.items[3].item_id == "ITEM_BOX"
        assert window.database.items[-1].item_id == "ITEM_LAST"

        # Undo removes pasted row; Redo re-inserts it
        window.undo_stack.undo()
        assert len(window.database.items) == initial_count
        window.undo_stack.redo()
        assert len(window.database.items) == initial_count + 1
    finally:
        window.close()

