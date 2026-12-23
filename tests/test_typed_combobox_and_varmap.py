"""Unit and offscreen Qt tests for typed cell comboboxes and VARMAP enum validation."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QComboBox, QStyleOptionViewItem, QWidget

from fifth_room_tooling.domain.types import VARMAP_MODULE_ACCESS_VALUES
from fifth_room_tooling.services.database_service import load_from_excel, validate_database
from fifth_room_tooling.services.reference_service import (
    get_column_options,
    is_cell_value_valid,
    is_column_searchable,
)
from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.delegates import TypedComboBoxDelegate
from fifth_room_tooling.ui.models import CELL_INVALID_ROLE, COLUMN_OPTIONS_ROLE, DatabaseTableModel
from fifth_room_tooling.ui.table_specs import TABLE_SPECS_BY_KEY


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    return create_application(["pytest"])


def test_varmap_domain_validation_flags_invalid_module_access(
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database
    assert validate_database(db).is_valid

    # Allowed VARMAP values pass domain validation
    for allowed in VARMAP_MODULE_ACCESS_VALUES:
        db.varmap[0].module_access["GameMaster"] = allowed
        assert validate_database(db).is_valid

    # Out-of-enum VARMAP value produces INVALID_VARMAP_ACCESS error
    db.varmap[0].module_access["GameMaster"] = "RW"
    report = validate_database(db)
    assert not report.is_valid
    assert any(
        issue.code == "INVALID_VARMAP_ACCESS"
        and issue.table == "VARMAP"
        and issue.column == "GameMaster"
        for issue in report.errors
    )


def test_reference_service_catalog_options_and_validation(sample_workbook_path: Path) -> None:
    db = load_from_excel(sample_workbook_path).database

    # VARMAP module columns are restricted strictly to the 5 allowed values and non-searchable
    varmap_opts = get_column_options(db, "VARMAP", "GameMaster")
    assert varmap_opts == list(VARMAP_MODULE_ACCESS_VALUES)
    assert not is_column_searchable(db, "VARMAP", "GameMaster")

    # SERVICES module columns are NOT restricted to VARMAP enum (SERVICES uses X/W/-)
    assert get_column_options(db, "SERVICES", "GameMaster") is None

    # ITEMS.DefaultSprite offers SPRITES catalog and is searchable
    sprite_opts = get_column_options(db, "ITEMS", "DefaultSprite")
    assert sprite_opts is not None
    assert "SPRITE_BOX_CLOSED" in sprite_opts
    assert "SPRITE_BOX_OPEN" in sprite_opts
    assert is_column_searchable(db, "ITEMS", "DefaultSprite")

    # UNCHAIN_CONDITIONS.IgnoreIfEvent offers EVENT_COMBIS (positive + (NOT))
    event_opts = get_column_options(db, "UNCHAIN_CONDITIONS", "IgnoreIfEvent")
    assert event_opts is not None
    assert "(NOT)EVENT_BOX_OPENED" in event_opts

    # List columns do not open single-select combobox, but still validate tokens
    assert get_column_options(db, "ITEMS", "Sprites") is None
    assert is_cell_value_valid(db, "ITEMS", "Sprites", "SPRITE_BOX_CLOSED, SPRITE_BOX_OPEN")
    assert not is_cell_value_valid(db, "ITEMS", "Sprites", "SPRITE_BOX_CLOSED, SPRITE_UNKNOWN")


def test_varmap_combobox_delegate_and_model_rejection(
    qt_app: QApplication,
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database
    model = DatabaseTableModel()
    model.set_table(db, TABLE_SPECS_BY_KEY["VARMAP"])

    # Column 7 is the first VARMAP module column (GameMaster)
    gm_col = 7
    assert model.column_header(gm_col) == "GameMaster"
    idx = model.index(0, gm_col)
    assert model.data(idx, COLUMN_OPTIONS_ROLE) == list(VARMAP_MODULE_ACCESS_VALUES)

    parent = QWidget()
    delegate = TypedComboBoxDelegate(parent)
    editor = delegate.createEditor(parent, QStyleOptionViewItem(), idx)
    assert isinstance(editor, QComboBox)
    assert not editor.isEditable()
    items = [editor.itemText(i) for i in range(editor.count())]
    assert items == ["-", "R", "W", "R E", "W E"]

    # Selecting 'W E' commits cleanly to domain model
    delegate.setEditorData(editor, idx)
    editor.setCurrentIndex(items.index("W E"))
    delegate.setModelData(editor, model, idx)
    assert db.varmap[0].module_access["GameMaster"] == "W E"

    # Attempting to commit an invalid value directly is rejected and emits edit_error
    errors: list[str] = []
    model.edit_error.connect(errors.append)
    assert not model.setData(idx, "INVALID_PERM")
    assert db.varmap[0].module_access["GameMaster"] == "W E"
    assert len(errors) == 1

    parent.deleteLater()


def test_typed_fk_combobox_preserves_and_flags_legacy_invalid_value(
    qt_app: QApplication,
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database
    # Simulate a legacy invalid sprite loaded from Excel
    db.items[2].default_sprite_id = "SPRITE_LEGACY_BROKEN"

    model = DatabaseTableModel()
    model.set_table(db, TABLE_SPECS_BY_KEY["ITEMS"])

    default_sprite_idx = model.index(2, 5)
    assert model.data(default_sprite_idx, Qt.ItemDataRole.DisplayRole) == "SPRITE_LEGACY_BROKEN"
    assert model.data(default_sprite_idx, CELL_INVALID_ROLE) is True
    assert "fuera de catálogo" in str(model.data(default_sprite_idx, Qt.ItemDataRole.ToolTipRole))

    parent = QWidget()
    delegate = TypedComboBoxDelegate(parent)
    editor = delegate.createEditor(parent, QStyleOptionViewItem(), default_sprite_idx)
    assert isinstance(editor, QComboBox)
    assert editor.isEditable()
    assert editor.completer() is not None
    # Legacy invalid entry is preserved at index 0 with [Inválido] marker
    assert editor.itemText(0) == "SPRITE_LEGACY_BROKEN [Inválido]"
    assert editor.itemData(0, Qt.ItemDataRole.UserRole) == "SPRITE_LEGACY_BROKEN"

    # Leaving legacy value unchanged does not overwrite or error
    delegate.setEditorData(editor, default_sprite_idx)
    delegate.setModelData(editor, model, default_sprite_idx)
    assert db.items[2].default_sprite_id == "SPRITE_LEGACY_BROKEN"

    # Choosing a valid sprite updates the model and clears invalid flag
    valid_pos = editor.findData("SPRITE_BOX_OPEN", Qt.ItemDataRole.UserRole)
    assert valid_pos >= 0
    editor.setCurrentIndex(valid_pos)
    delegate.setModelData(editor, model, default_sprite_idx)
    assert db.items[2].default_sprite_id == "SPRITE_BOX_OPEN"
    assert model.data(default_sprite_idx, CELL_INVALID_ROLE) is False

    parent.deleteLater()

