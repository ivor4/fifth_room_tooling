"""Application use cases orchestrating loading, validation, editing, and CSV export."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import ValidationIssue, ValidationSeverity
from fifth_room_tooling.domain.validation import ValidationReport, validate_game_database
from fifth_room_tooling.io.csv_exporter import export_database_to_csv_dir
from fifth_room_tooling.io.excel_reader import read_excel_workbook

EDITABLE_TABLE_ATTRS: frozenset[str] = frozenset(
    {
        "varmap",
        "services",
        "items",
        "action_conditions",
        "unchain_conditions",
        "actions",
        "sprites",
        "sounds",
        "dialogs",
        "dialog_options",
        "decisions",
        "decision_options",
        "names",
        "phrases",
        "rooms",
        "character_types",
        "item_use_animations",
        "interactions",
        "action_types",
        "animation_triggers",
        "item_family_types",
        "moment_types",
        "custom_functions",
        "events",
        "memento_parents",
        "mementos",
        "prefabs",
        "animations",
        "card_games",
    }
)


@dataclass
class LoadResult:
    """Result of loading and validating a Fifth Room workbook."""

    database: GameDatabase
    parse_issues: list[ValidationIssue]
    validation_report: ValidationReport

    @property
    def all_issues(self) -> list[ValidationIssue]:
        """Return parse issues followed by domain validation issues."""
        return [*self.parse_issues, *self.validation_report.issues]

    @property
    def errors(self) -> list[ValidationIssue]:
        """Return all ERROR-level issues across parsing and domain validation."""
        return [i for i in self.all_issues if i.severity == ValidationSeverity.ERROR]

    @property
    def warnings(self) -> list[ValidationIssue]:
        """Return all WARNING-level issues across parsing and domain validation."""
        return [i for i in self.all_issues if i.severity == ValidationSeverity.WARNING]

    @property
    def is_valid(self) -> bool:
        """Return True when neither parsing nor domain validation produced any ERROR."""
        return not self.errors


def load_from_excel(path: Path, *, strict_parse: bool = False) -> LoadResult:
    """Load a GameDatabase from an .xlsx file and run referential validation."""
    read_result = read_excel_workbook(path, strict=strict_parse)
    report = validate_game_database(read_result.database)
    return LoadResult(
        database=read_result.database,
        parse_issues=read_result.parse_issues,
        validation_report=report,
    )


def validate_database(db: GameDatabase) -> ValidationReport:
    """Run domain validation on an in-memory GameDatabase."""
    return validate_game_database(db)


def export_to_csv_dir(
    db: GameDatabase,
    output_dir: Path,
    *,
    recalculate: bool = True,
    encoding: str = "utf-8",
) -> dict[str, Path]:
    """Export all tables of a GameDatabase as separate UPPERCASE .csv files."""
    return export_database_to_csv_dir(
        db,
        output_dir,
        recalculate=recalculate,
        encoding=encoding,
    )


def _get_table_rows(db: GameDatabase, table_attr: str) -> list[Any]:
    if table_attr not in EDITABLE_TABLE_ATTRS:
        raise ValueError(f"Unknown editable table attribute: {table_attr!r}")
    rows: list[Any] = getattr(db, table_attr)
    return rows


TABLE_ID_ATTRS: dict[str, str] = {
    "varmap": "enum_id",
    "services": "service_id",
    "items": "item_id",
    "action_conditions": "cond_id",
    "unchain_conditions": "unchain_id",
    "actions": "action_id",
    "sprites": "sprite_id",
    "sounds": "sound_id",
    "dialogs": "dialog_id",
    "dialog_options": "option_id",
    "decisions": "decision_id",
    "decision_options": "option_id",
    "names": "name_id",
    "phrases": "phrase_id",
    "rooms": "room_id",
    "character_types": "entry_id",
    "item_use_animations": "entry_id",
    "interactions": "entry_id",
    "action_types": "entry_id",
    "animation_triggers": "entry_id",
    "item_family_types": "entry_id",
    "moment_types": "entry_id",
    "custom_functions": "entry_id",
    "events": "event_id",
    "memento_parents": "parent_id",
    "mementos": "memento_id",
    "prefabs": "detail_id",
    "animations": "animation_id",
    "card_games": "card_game_id",
}


def _row_id_value(table_attr: str, row: Any) -> str:
    id_attr = TABLE_ID_ATTRS[table_attr]
    val = getattr(row, id_attr, "")
    return str(val)


def _is_last_sentinel(table_attr: str, row: Any) -> bool:
    row_id = _row_id_value(table_attr, row)
    return row_id.endswith("_LAST") or row_id in ("LAST_VARMAP_VAL", "LAST_SERVICE")


def insert_row(
    db: GameDatabase,
    table_attr: str,
    row: Any,
    *,
    before_last_sentinel: bool = True,
) -> ValidationReport:
    """Insert a row into a table, recalculate derived values, and revalidate."""
    rows = _get_table_rows(db, table_attr)
    if before_last_sentinel and rows and _is_last_sentinel(table_attr, rows[-1]):
        rows.insert(len(rows) - 1, row)
    else:
        rows.append(row)
    db.recalculate_derived_values()
    return validate_game_database(db)


def update_row(
    db: GameDatabase,
    table_attr: str,
    position: int,
    row: Any,
) -> ValidationReport:
    """Replace the row at `position`, recalculate derived values, and revalidate."""
    rows = _get_table_rows(db, table_attr)
    if position < 0 or position >= len(rows):
        raise IndexError(f"Row position {position} out of range for table '{table_attr}'.")
    rows[position] = row
    db.recalculate_derived_values()
    return validate_game_database(db)


def delete_row(
    db: GameDatabase,
    table_attr: str,
    position: int,
) -> ValidationReport:
    """Delete the row at `position`, recalculate derived values, and revalidate."""
    rows = _get_table_rows(db, table_attr)
    if position < 0 or position >= len(rows):
        raise IndexError(f"Row position {position} out of range for table '{table_attr}'.")
    del rows[position]
    db.recalculate_derived_values()
    return validate_game_database(db)
