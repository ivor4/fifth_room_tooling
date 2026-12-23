"""Unit tests for domain models, derived values, mutations, and referential validation."""

from pathlib import Path

from fifth_room_tooling.domain.models import Event, Item, Memento
from fifth_room_tooling.domain.types import EventRef, NullableBool, ValidationSeverity
from fifth_room_tooling.services.database_service import (
    delete_row,
    insert_row,
    load_from_excel,
    update_row,
    validate_database,
)


def test_event_ref_parse_and_format_roundtrip() -> None:
    pos = EventRef.parse("EVENT_FIRST")
    assert pos == EventRef(event_id="EVENT_FIRST", negated=False)
    assert pos.format() == "EVENT_FIRST"

    neg = EventRef.parse("(NOT)EVENT_FIRST")
    assert neg == EventRef(event_id="EVENT_FIRST", negated=True)
    assert neg.format() == "(NOT)EVENT_FIRST"


def test_nullable_bool_parsing() -> None:
    assert NullableBool.parse("true") is NullableBool.TRUE
    assert NullableBool.parse("FALSE") is NullableBool.FALSE
    assert NullableBool.parse(" none ") is NullableBool.NONE


def test_derived_memento_children_and_event_combis(sample_workbook_path: Path) -> None:
    result = load_from_excel(sample_workbook_path)
    db = result.database
    assert result.is_valid

    assert db.get_memento_children("MEMENTO_PARENT_BOX") == [
        "MEMENTO_BOX_1",
        "MEMENTO_BOX_2",
    ]
    assert db.get_memento_children_joined("MEMENTO_PARENT_BOX") == "MEMENTO_BOX_1|MEMENTO_BOX_2"

    assert db.get_event_combinations() == [
        "EVENT_NONE",
        "EVENT_BOX_OPENED",
        "EVENT_LAST",
        "(NOT)EVENT_NONE",
        "(NOT)EVENT_BOX_OPENED",
        "(NOT)EVENT_LAST",
    ]


def test_validation_detects_broken_references_and_duplicates(sample_workbook_path: Path) -> None:
    db = load_from_excel(sample_workbook_path).database

    # Duplicate event ID
    db.events.append(Event(index=3, event_id="EVENT_BOX_OPENED"))
    # Broken sprite reference on an item
    db.items[2].default_sprite_id = "SPRITE_DOES_NOT_EXIST"
    # Negative delay_ms
    db.actions[1].delay_ms = -10

    report = validate_database(db)
    assert not report.is_valid
    error_codes = {issue.code for issue in report.errors}
    assert "DUPLICATE_ID" in error_codes
    assert "BROKEN_REFERENCE" in error_codes
    assert "NEGATIVE_DELAY_MS" in error_codes


def test_validation_warns_on_talker_index_and_unescaped_comma(sample_workbook_path: Path) -> None:
    db = load_from_excel(sample_workbook_path).database

    # Dialog DIALOG_GUIDE has 2 talkers (indices 0, 1); set TalkerIndex=2
    db.phrases[1].talker_index = 2
    # Raw comma instead of '%' escape
    db.phrases[1].text_spanish = "Hola, mundo"

    report = validate_database(db)
    assert report.is_valid  # warnings only
    warning_codes = {w.code for w in report.warnings}
    assert "TALKER_INDEX_OUT_OF_RANGE" in warning_codes
    assert "UNESCAPED_COMMA_IN_PHRASE" in warning_codes
    assert all(w.severity is ValidationSeverity.WARNING for w in report.warnings)


def test_service_insert_update_delete_reindexes_and_preserves_sentinels(
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database

    new_item = Item(
        index=999,
        item_id="ITEM_NEW_KEY",
        name_id="NAME_BOX",
        family_type="ITEM_FAMILY_TYPE_OBJECT",
        sprite_ids=["SPRITE_BOX_CLOSED"],
        default_sprite_id="SPRITE_BOX_CLOSED",
        pickable=True,
        idea=False,
        ext_usable=False,
        sprite_pickable_id="SPRITE_BOX_CLOSED",
        prefab_id="PREFAB_NONE",
        is_prefab_detail=False,
        action_condition_ids=["COND_OK"],
    )
    report = insert_row(db, "items", new_item)
    assert report.is_valid
    # Inserted right before ITEM_LAST sentinel and reindexed sequentially
    assert db.items[-1].item_id == "ITEM_LAST"
    assert db.items[-2].item_id == "ITEM_NEW_KEY"
    assert [it.index for it in db.items] == list(range(len(db.items)))

    # Add a memento and verify derived children updates automatically
    new_memento = Memento(
        index=0,
        memento_id="MEMENTO_BOX_3",
        parent_id="MEMENTO_PARENT_BOX",
        phrase_id="PHRASE_MEMENTO_2",
        final=True,
    )
    assert insert_row(db, "mementos", new_memento).is_valid
    assert db.get_memento_children("MEMENTO_PARENT_BOX") == [
        "MEMENTO_BOX_1",
        "MEMENTO_BOX_2",
        "MEMENTO_BOX_3",
    ]

    # Update & delete row
    new_item.pickable = False
    assert update_row(db, "items", len(db.items) - 2, new_item).is_valid
    assert db.items[-2].pickable is False

    assert delete_row(db, "items", len(db.items) - 2).is_valid
    assert "ITEM_NEW_KEY" not in {it.item_id for it in db.items}
    assert [it.index for it in db.items] == list(range(len(db.items)))
