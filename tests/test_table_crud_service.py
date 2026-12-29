"""Unit tests for pure-Python table schema introspection and typed CRUD service."""

from pathlib import Path

import pytest

from fifth_room_tooling.services.database_service import load_from_csv_dir
from fifth_room_tooling.services.table_crud_service import (
    TableCrudError,
    apply_values_to_row,
    build_row_from_values,
    describe_table_schema,
    find_deletion_blockers,
    get_allowed_values_for_column,
    get_table_row,
    list_tables_summary,
    query_table_rows,
)


def test_list_tables_and_schema_cover_all_30_tables_and_dynamic_columns(
    sample_csv_dir: Path,
) -> None:
    db = load_from_csv_dir(sample_csv_dir).database

    tables = list_tables_summary(db)
    assert len(tables) == 30
    by_key = {entry["table"]: entry for entry in tables}
    assert by_key["ITEMS"]["editable"] is True
    assert by_key["ITEMS"]["id_column"] == "ITEM_ID"
    assert by_key["EVENT_COMBIS"]["editable"] is False

    # Inspect ITEMS schema including allowed values
    items_schema = describe_table_schema(db, "items", include_allowed_values=True)
    assert items_schema["table"] == "ITEMS"
    cols_by_name = {c["name"]: c for c in items_schema["columns"]}
    assert cols_by_name["N"]["editable"] is False
    assert cols_by_name["DefaultSprite"]["target_table"] == "SPRITES"
    assert "SPRITE_BOX_CLOSED" in cols_by_name["DefaultSprite"]["allowed_values"]
    assert cols_by_name["PICKABLE"]["enum_options"] == ["TRUE", "FALSE"]
    assert items_schema["default_row_template"]["ITEM_ID"] == "ITEM_NEW"

    # Inspect dynamic module columns on VARMAP
    varmap_schema = describe_table_schema(db, "VARMAP")
    varmap_col_names = [c["name"] for c in varmap_schema["columns"]]
    assert "GameMaster" in varmap_col_names
    gm_col = next(c for c in varmap_schema["columns"] if c["name"] == "GameMaster")
    assert gm_col["enum_options"] == ["-", "R", "W", "R E", "W E"]


def test_get_allowed_values_query_and_free_text_columns(sample_csv_dir: Path) -> None:
    db = load_from_csv_dir(sample_csv_dir).database

    filtered = get_allowed_values_for_column(db, "ITEMS", "DefaultSprite", query="box")
    assert filtered["restricted"] is True
    assert filtered["target_table"] == "SPRITES"
    assert filtered["values"] == ["SPRITE_BOX_CLOSED", "SPRITE_BOX_OPEN"]

    # Negated events available for list event columns
    ev_opts = get_allowed_values_for_column(
        db, "ACTION_CONDITIONS", "NeededEvents", query="NOT BOX"
    )
    assert ev_opts["restricted"] is True
    assert ev_opts["is_list"] is True
    assert ev_opts["is_event_ref"] is True
    assert ev_opts["values"] == ["(NOT)EVENT_BOX_OPENED"]

    # Free-text column reports unrestricted
    free = get_allowed_values_for_column(db, "PHRASES", "Text_Spanish")
    assert free["restricted"] is False
    assert free["values"] == []


def test_query_get_build_apply_and_deletion_blockers(sample_csv_dir: Path) -> None:
    db = load_from_csv_dir(sample_csv_dir).database

    # Query with filters & search
    pickable = query_table_rows(db, "ITEMS", filters={"PICKABLE": "TRUE"})
    assert pickable["matched_rows"] == 1
    assert pickable["rows"][0]["row_id"] == "ITEM_BOX"

    # Get row with resolved outgoing FK references
    row_detail = get_table_row(db, "ITEMS", row_id="ITEM_BOX")
    assert row_detail["values"]["Name"] == "NAME_BOX"
    assert row_detail["outgoing_references"]["DefaultSprite"][0]["exists"] is True
    assert row_detail["outgoing_references"]["DefaultSprite"][0]["target_table"] == "SPRITES"

    # Build new row with Python-native booleans and lists
    new_item = build_row_from_values(
        db,
        "ITEMS",
        {
            "ITEM_ID": "ITEM_TEST_LANTERN",
            "Name": "NAME_BOX",
            "Sprites": ["SPRITE_BOX_CLOSED", "SPRITE_BOX_OPEN"],
            "DefaultSprite": "SPRITE_BOX_CLOSED",
            "PICKABLE": True,
        },
    )
    assert new_item.item_id == "ITEM_TEST_LANTERN"
    assert new_item.pickable is True
    assert new_item.sprite_ids == ["SPRITE_BOX_CLOSED", "SPRITE_BOX_OPEN"]

    # Reject unknown column, read-only column, and invalid FK reference atomically
    with pytest.raises(TableCrudError, match="Unknown column"):
        apply_values_to_row(db, "ITEMS", new_item, {"NON_EXISTENT": "x"})

    with pytest.raises(TableCrudError, match="read-only"):
        apply_values_to_row(db, "ITEMS", new_item, {"N": "99"})

    with pytest.raises(TableCrudError, match="Invalid reference"):
        apply_values_to_row(
            db,
            "ITEMS",
            new_item,
            {"ITEM_ID": "ITEM_SHOULD_NOT_MUTATE", "DefaultSprite": "SPRITE_INVALID_XYZ"},
        )
    assert new_item.item_id == "ITEM_TEST_LANTERN"

    # Deletion blockers detect both sentinels and incoming FK references
    sentinels, incoming = find_deletion_blockers(db, "ITEMS", [0, 2, 4])
    assert "ITEM_NONE" in sentinels
    assert "ITEM_LAST" in sentinels
    assert "ITEM_BOX" in incoming
    assert len(incoming["ITEM_BOX"]) >= 1

