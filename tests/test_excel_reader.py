"""Unit and regression tests for reading Fifth Room .xlsx workbooks."""

from pathlib import Path

import pytest
from openpyxl import load_workbook

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.domain.types import EventRef, NullableBool
from fifth_room_tooling.io.errors import ExcelImportError, MissingSheetError, TableParseError
from fifth_room_tooling.io.excel_reader import read_excel_workbook
from fifth_room_tooling.services.database_service import load_from_excel


def test_load_minimal_valid_sample_from_data_samples() -> None:
    sample_file = DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx"
    assert sample_file.exists(), "Expected committed fixture data/samples/minimal_valid.xlsx"

    result = load_from_excel(sample_file, strict_parse=True)
    assert result.is_valid
    assert result.all_issues == []

    db = result.database
    assert len(db.items) == 5
    assert db.items[2].sprite_ids == ["SPRITE_BOX_CLOSED", "SPRITE_BOX_OPEN"]
    assert db.action_conditions[1].needed_events == [EventRef("EVENT_BOX_OPENED", negated=True)]
    assert db.actions[3].delay_ms == 250
    assert db.actions[3].option_bool_nullable_1 is NullableBool.TRUE
    assert db.actions[3].option_bool_nullable_2 is NullableBool.FALSE
    assert db.rooms[0].room_id == "ROOM_NONE"
    assert db.rooms[0].index == -1
    # '%' comma escape preserved verbatim
    assert db.phrases[1].text_spanish == "¡Hola% amigo!"
    # Err:509 in EVENTS ignored cleanly and derived in domain
    assert db.get_memento_children_joined("MEMENTO_PARENT_BOX") == "MEMENTO_BOX_1|MEMENTO_BOX_2"


def test_missing_file_raises_excel_import_error(tmp_path: Path) -> None:
    with pytest.raises(ExcelImportError):
        read_excel_workbook(tmp_path / "does_not_exist.xlsx")


def test_missing_required_sheet_raises_missing_sheet_error(sample_workbook_path: Path) -> None:
    wb = load_workbook(sample_workbook_path)
    del wb["ROOMS"]
    wb.save(sample_workbook_path)
    wb.close()

    with pytest.raises(MissingSheetError) as exc_info:
        read_excel_workbook(sample_workbook_path)
    assert "ROOMS" in exc_info.value.missing_sheets


def test_missing_required_column_raises_table_parse_error(sample_workbook_path: Path) -> None:
    wb = load_workbook(sample_workbook_path)
    wb["SPRITES"]["D1"] = "WRONG_HEADER"
    wb.save(sample_workbook_path)
    wb.close()

    with pytest.raises(TableParseError) as exc_info:
        read_excel_workbook(sample_workbook_path)
    assert "ATLAS" in str(exc_info.value)


def test_invalid_cell_types_are_reported_never_silent(sample_workbook_path: Path) -> None:
    wb = load_workbook(sample_workbook_path)
    # Invalid boolean in ITEMS.PICKABLE
    wb["ITEMS"]["G4"] = "MAYBE"
    # Invalid int in PHRASES.TalkerIndex
    wb["PHRASES"]["C3"] = "not_an_int"
    # Invalid NullableBool in ACTION_CONDS / ACTIONS
    wb["ACTION_CONDS"]["T14"] = "INVALID_NB"
    wb.save(sample_workbook_path)
    wb.close()

    result = load_from_excel(sample_workbook_path, strict_parse=False)
    assert not result.is_valid
    codes = {issue.code for issue in result.parse_issues}
    assert {"INVALID_BOOL", "INVALID_INT", "INVALID_NULLABLE_BOOL"} <= codes

    with pytest.raises(TableParseError) as exc_info:
        read_excel_workbook(sample_workbook_path, strict=True)
    assert len(exc_info.value.issues) >= 3


def test_merged_cells_are_flagged_as_error(sample_workbook_path: Path) -> None:
    wb = load_workbook(sample_workbook_path)
    wb["NAMES"].merge_cells("C2:D2")
    wb.save(sample_workbook_path)
    wb.close()

    result = load_from_excel(sample_workbook_path, strict_parse=False)
    assert not result.is_valid
    assert any(i.code == "MERGED_CELLS_NOT_SUPPORTED" for i in result.parse_issues)


def test_uncached_formula_cells_in_n_and_varmap_array_are_handled(
    sample_workbook_path: Path,
) -> None:
    wb = load_workbook(sample_workbook_path)
    # Simulate openpyxl/Google Sheets uncached formulas (evaluate to None under data_only=True)
    wb["ITEMS"]["A3"] = None
    wb["VARMAP"]["E3"] = None  # EVENTS_OCCURRED derived array size
    wb.save(sample_workbook_path)
    wb.close()

    result = load_from_excel(sample_workbook_path, strict_parse=True)
    assert result.is_valid
    assert any(w.code == "UNCACHED_INDEX_FORMULA" for w in result.warnings)
    events_varmap = next(v for v in result.database.varmap if v.enum_id == "EVENTS_OCCURRED")
    assert events_varmap.array_size == 16
