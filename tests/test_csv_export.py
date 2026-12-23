"""Unit tests for per-table uppercase CSV export and edit-to-export workflow."""

import csv
from pathlib import Path

from fifth_room_tooling.domain.models import Event, Phrase
from fifth_room_tooling.io.csv_exporter import CSV_TABLE_FILENAMES
from fifth_room_tooling.services.database_service import (
    export_all_to_csv_dir,
    export_to_csv_dir,
    insert_row,
    load_from_excel,
)


def _read_csv_rows(path: Path) -> list[list[str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle, delimiter=","))


def test_export_creates_all_uppercase_csv_files_with_expected_conventions(
    sample_workbook_path: Path,
    tmp_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database
    out_dir = tmp_path / "csv_out"

    written = export_to_csv_dir(db, out_dir)
    assert len(written) == len(CSV_TABLE_FILENAMES)

    for expected_name in CSV_TABLE_FILENAMES:
        csv_path = out_dir / expected_name
        assert csv_path.exists(), f"Missing exported CSV: {expected_name}"
        assert csv_path.stem == csv_path.stem.upper()

    # Check ITEMS preserves ', ' separator and sentinel rows
    items_rows = _read_csv_rows(out_dir / "ITEMS.csv")
    assert items_rows[0][1] == "ITEM_ID"
    assert items_rows[1][1] == "ITEM_NONE"
    assert items_rows[-1][1] == "ITEM_LAST"
    assert items_rows[3][4] == "SPRITE_BOX_CLOSED, SPRITE_BOX_OPEN"
    assert items_rows[3][6] == "TRUE"

    # Check PHRASES preserves '%' comma escape verbatim
    phrases_rows = _read_csv_rows(out_dir / "PHRASES.csv")
    assert phrases_rows[2][7] == "Hello% friend!"
    assert phrases_rows[2][8] == "¡Hola% amigo!"

    # Check ROOMS preserves N = -1 for ROOM_NONE
    rooms_rows = _read_csv_rows(out_dir / "ROOMS.csv")
    assert rooms_rows[1][0] == "-1"
    assert rooms_rows[1][1] == "ROOM_NONE"

    # Check MEMENTO_PARENTS exports derived Children joined by '|' (not Err:509)
    mp_rows = _read_csv_rows(out_dir / "MEMENTO_PARENTS.csv")
    assert mp_rows[0][-1] == "Children"
    assert mp_rows[2][-1] == "MEMENTO_BOX_1|MEMENTO_BOX_2"

    # Check EVENT_COMBIS exports derived positive and (NOT) entries
    ec_rows = _read_csv_rows(out_dir / "EVENT_COMBIS.csv")
    assert ec_rows[0] == ["N", "EVENT_COMBI_ID"]
    assert [row[1] for row in ec_rows[1:]] == [
        "EVENT_NONE",
        "EVENT_BOX_OPENED",
        "EVENT_LAST",
        "(NOT)EVENT_NONE",
        "(NOT)EVENT_BOX_OPENED",
        "(NOT)EVENT_LAST",
    ]


def test_modify_and_export_updates_derived_csv_tables(
    sample_workbook_path: Path,
    tmp_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database

    # Add a new event and a new phrase before *_LAST sentinels
    assert insert_row(db, "events", Event(index=0, event_id="EVENT_SECRET_FOUND")).is_valid
    assert insert_row(
        db,
        "phrases",
        Phrase(
            index=0,
            phrase_id="PHRASE_SECRET",
            talker_index=0,
            sound_id="SOUND_NONE",
            animation_trigger_talker_1="ANIMATION_TRIGGER_ZERO",
            animation_trigger_talker_2="ANIMATION_TRIGGER_ZERO",
            animation_trigger_talker_3="ANIMATION_TRIGGER_ZERO",
            text_english="Secret% indeed!",
            text_spanish="¡Secreto% sin duda!",
        ),
    ).is_valid

    out_dir = tmp_path / "csv_modified"
    export_to_csv_dir(db, out_dir)

    ec_rows = _read_csv_rows(out_dir / "EVENT_COMBIS.csv")
    combis = [row[1] for row in ec_rows[1:]]
    assert "EVENT_SECRET_FOUND" in combis
    assert "(NOT)EVENT_SECRET_FOUND" in combis

    phrases_rows = _read_csv_rows(out_dir / "PHRASES.csv")
    assert phrases_rows[-1][1] == "PHRASE_DIALOG_LAST"
    assert phrases_rows[-2][1] == "PHRASE_SECRET"
    assert phrases_rows[-2][8] == "¡Secreto% sin duda!"


def test_batch_export_summary_and_progress_callback(
    sample_workbook_path: Path,
    tmp_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database
    out_dir = tmp_path / "batch_report"
    progress_events: list[tuple[int, int, str]] = []

    summary = export_all_to_csv_dir(
        db,
        out_dir,
        on_progress=lambda cur, total, tbl: progress_events.append((cur, total, tbl)),
    )

    assert not summary.has_errors
    assert summary.files_written_count == len(CSV_TABLE_FILENAMES)
    assert len(progress_events) == len(CSV_TABLE_FILENAMES)
    assert progress_events[0][0] == 1
    assert progress_events[-1][0] == len(CSV_TABLE_FILENAMES)
    assert summary.row_counts["ITEMS"] == len(db.items)
    assert summary.row_counts["EVENT_COMBIS"] == len(db.get_event_combinations())
    assert summary.total_rows == sum(summary.row_counts.values())
    assert summary.total_rows > 0

    for filename in CSV_TABLE_FILENAMES:
        csv_file = out_dir / filename
        assert csv_file.exists()
        raw = csv_file.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), "CSV must be UTF-8 without BOM"
