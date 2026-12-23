"""Strict per-table CSV directory reader for Fifth Room master data tables."""

import csv
from dataclasses import dataclass, field
from pathlib import Path

from fifth_room_tooling.domain.models import (
    Action,
    ActionCondition,
    Animation,
    CardGame,
    CatalogEntry,
    Decision,
    DecisionOption,
    Dialog,
    DialogOption,
    Event,
    GameDatabase,
    Item,
    LocalizedName,
    Memento,
    MementoParent,
    Phrase,
    Prefab,
    Room,
    ServiceEntry,
    Sound,
    Sprite,
    UnchainCondition,
    VarMapEntry,
)
from fifth_room_tooling.domain.types import (
    EventRef,
    NullableBool,
    ValidationIssue,
    ValidationSeverity,
)
from fifth_room_tooling.io.csv_exporter import CSV_TABLE_FILENAMES
from fifth_room_tooling.io.errors import CsvImportError, CsvTableParseError, MissingCsvFilesError

REQUIRED_CSV_FILENAMES: tuple[str, ...] = CSV_TABLE_FILENAMES

_DERIVED_VARMAP_IDS: frozenset[str] = frozenset(
    {
        "EVENTS_OCCURRED",
        "UNLOCKED_MEMENTO",
        "UNWATCHED_PARENT_MEMENTO",
        "PICKABLE_ITEM_OWNER",
        "PLAYER_ACTUAL_WAYPOINT",
    }
)


@dataclass
class CsvReadResult:
    """Output of reading a folder of exported CSV files, including non-fatal parse issues."""

    database: GameDatabase
    parse_issues: list[ValidationIssue] = field(default_factory=list)


@dataclass(frozen=True)
class _RawCsvTable:
    table: str
    filename: str
    headers: list[str]
    col_index: dict[str, int]
    rows: list[tuple[int, list[str]]]


def _cell_str(value: str) -> str:
    return value.strip()


def _split_csv_tokens(value: str) -> list[str]:
    text = value.strip()
    if not text:
        return []
    return [token.strip() for token in text.split(",") if token.strip()]


def _parse_int(
    value: str,
    *,
    issues: list[ValidationIssue],
    table: str,
    csv_line: int,
    column: str,
    default: int = 0,
    allow_empty_as_positional: bool = False,
) -> int:
    stripped = value.strip()
    if not stripped:
        if allow_empty_as_positional:
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.WARNING,
                    code="EMPTY_INDEX_CELL",
                    sheet="CSV",
                    table=table,
                    row_index=csv_line,
                    column=column,
                    message=(
                        f"CSV {table}!{column} (line {csv_line}) is empty; "
                        f"using positional value {default}."
                    ),
                )
            )
            return default
        issues.append(
            ValidationIssue(
                severity=ValidationSeverity.ERROR,
                code="INVALID_INT",
                sheet="CSV",
                table=table,
                row_index=csv_line,
                column=column,
                message=f"Expected integer in '{column}' at CSV line {csv_line}, got empty cell.",
            )
        )
        return default
    try:
        return int(stripped)
    except ValueError:
        issues.append(
            ValidationIssue(
                severity=ValidationSeverity.ERROR,
                code="INVALID_INT",
                sheet="CSV",
                table=table,
                row_index=csv_line,
                column=column,
                message=f"Expected integer in '{column}' at CSV line {csv_line}, got {value!r}.",
            )
        )
        return default


def _parse_bool(
    value: str,
    *,
    issues: list[ValidationIssue],
    table: str,
    csv_line: int,
    column: str,
    default: bool = False,
) -> bool:
    upper = value.strip().upper()
    if upper == "TRUE":
        return True
    if upper == "FALSE":
        return False
    issues.append(
        ValidationIssue(
            severity=ValidationSeverity.ERROR,
            code="INVALID_BOOL",
            sheet="CSV",
            table=table,
            row_index=csv_line,
            column=column,
            message=f"Expected TRUE/FALSE in '{column}' at CSV line {csv_line}, got {value!r}.",
        )
    )
    return default


def _parse_yn_bool(
    value: str,
    *,
    issues: list[ValidationIssue],
    table: str,
    csv_line: int,
    column: str,
) -> bool:
    upper = value.strip().upper()
    if upper == "Y":
        return True
    if upper == "N":
        return False
    issues.append(
        ValidationIssue(
            severity=ValidationSeverity.ERROR,
            code="INVALID_YN_FLAG",
            sheet="CSV",
            table=table,
            row_index=csv_line,
            column=column,
            message=f"Expected 'Y' or 'N' in '{column}' at CSV line {csv_line}, got {value!r}.",
        )
    )
    return False


def _parse_nullable_bool(
    value: str,
    *,
    issues: list[ValidationIssue],
    table: str,
    csv_line: int,
    column: str,
) -> NullableBool:
    stripped = value.strip()
    if not stripped:
        return NullableBool.NONE
    try:
        return NullableBool.parse(stripped)
    except ValueError:
        issues.append(
            ValidationIssue(
                severity=ValidationSeverity.ERROR,
                code="INVALID_NULLABLE_BOOL",
                sheet="CSV",
                table=table,
                row_index=csv_line,
                column=column,
                message=(
                    f"Expected TRUE/FALSE/NONE in '{column}' at CSV line {csv_line}, got {value!r}."
                ),
            )
        )
        return NullableBool.NONE


def _read_raw_csv(
    directory: Path,
    table: str,
    filename: str,
    required_columns: tuple[str, ...],
    *,
    encoding: str,
) -> _RawCsvTable:
    file_path = directory / filename
    try:
        with file_path.open("r", encoding=encoding, newline="") as handle:
            reader = csv.reader(handle, delimiter=",")
            all_rows = list(reader)
    except OSError as exc:
        raise CsvTableParseError(
            f"Failed to read CSV file '{file_path}': {exc}",
            table=table,
            filename=filename,
        ) from exc

    if not all_rows:
        raise CsvTableParseError(
            f"CSV file '{filename}' for table '{table}' is empty (missing header row).",
            table=table,
            filename=filename,
        )

    headers = [h.strip() for h in all_rows[0]]
    col_index: dict[str, int] = {}
    for idx, header in enumerate(headers):
        if header and header not in col_index:
            col_index[header] = idx

    missing_cols = [col for col in required_columns if col not in col_index]
    if missing_cols:
        raise CsvTableParseError(
            f"CSV file '{filename}' for table '{table}' is missing required column(s): "
            f"{', '.join(missing_cols)}.",
            table=table,
            filename=filename,
        )

    data_rows: list[tuple[int, list[str]]] = []
    for line_no, raw_row in enumerate(all_rows[1:], start=2):
        if not raw_row or not any(cell.strip() for cell in raw_row):
            continue
        data_rows.append((line_no, raw_row))

    return _RawCsvTable(
        table=table,
        filename=filename,
        headers=headers,
        col_index=col_index,
        rows=data_rows,
    )


def _get(raw: _RawCsvTable, row: list[str], column: str) -> str:
    idx = raw.col_index[column]
    return row[idx] if idx < len(row) else ""


def _parse_catalog(
    raw: _RawCsvTable,
    key_column: str,
    issues: list[ValidationIssue],
    *,
    comment_column: str | None = None,
) -> list[CatalogEntry]:
    entries: list[CatalogEntry] = []
    has_comment = comment_column is not None and comment_column in raw.col_index
    for pos, (line_no, vals) in enumerate(raw.rows):
        idx = _parse_int(
            _get(raw, vals, "N"),
            issues=issues,
            table=raw.table,
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        entry_id = _cell_str(_get(raw, vals, key_column))
        comment = (
            _get(raw, vals, comment_column)
            if (has_comment and comment_column is not None)
            else ""
        )
        entries.append(CatalogEntry(index=idx, entry_id=entry_id, comment=comment))
    return entries


def read_csv_directory(
    directory: Path,
    *,
    strict: bool = False,
    encoding: str = "utf-8-sig",
) -> CsvReadResult:
    """Read all 30 exported UPPERCASE .csv files from `directory` into a GameDatabase.

    Raises:
        CsvImportError: if `directory` does not exist or is not a directory.
        MissingCsvFilesError: if any of the 30 required CSV files is absent.
        CsvTableParseError: if a CSV file is unreadable, lacks required columns, or
            `strict=True` and any cell-level ERROR issue is encountered.
    """
    if not directory.exists() or not directory.is_dir():
        raise CsvImportError(f"CSV directory not found or is not a directory: {directory}")

    missing_files = [name for name in REQUIRED_CSV_FILENAMES if not (directory / name).is_file()]
    if missing_files:
        raise MissingCsvFilesError(missing_files)

    issues: list[ValidationIssue] = []
    db = GameDatabase()

    # 1. VARMAP
    varmap_raw = _read_raw_csv(
        directory,
        "VARMAP",
        "VARMAP.csv",
        ("N", "ENUM_ID", "TYPE", "SAFE", "ARRAY", "DEFVALUE", "SAVE", "Separator"),
        encoding=encoding,
    )
    sep_idx = varmap_raw.col_index["Separator"]
    varmap_modules = [h for h in varmap_raw.headers[sep_idx + 1 :] if h]
    db.varmap_modules = varmap_modules
    uncached_varmap_arrays: set[str] = set()
    for pos, (line_no, vals) in enumerate(varmap_raw.rows):
        enum_id = _cell_str(_get(varmap_raw, vals, "ENUM_ID"))
        idx = _parse_int(
            _get(varmap_raw, vals, "N"),
            issues=issues,
            table="VARMAP",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        safe = _parse_int(
            _get(varmap_raw, vals, "SAFE"),
            issues=issues,
            table="VARMAP",
            csv_line=line_no,
            column="SAFE",
        )
        raw_array = _get(varmap_raw, vals, "ARRAY")
        if not raw_array.strip() and enum_id in _DERIVED_VARMAP_IDS:
            array_size = 0
            uncached_varmap_arrays.add(enum_id)
        else:
            array_size = _parse_int(
                raw_array,
                issues=issues,
                table="VARMAP",
                csv_line=line_no,
                column="ARRAY",
            )
        save_flag = _parse_yn_bool(
            _get(varmap_raw, vals, "SAVE"),
            issues=issues,
            table="VARMAP",
            csv_line=line_no,
            column="SAVE",
        )
        mod_access = {mod: _cell_str(_get(varmap_raw, vals, mod)) for mod in varmap_modules}
        db.varmap.append(
            VarMapEntry(
                index=idx,
                enum_id=enum_id,
                var_type=_cell_str(_get(varmap_raw, vals, "TYPE")),
                safe=safe,
                array_size=array_size,
                default_value=_cell_str(_get(varmap_raw, vals, "DEFVALUE")),
                save=save_flag,
                module_access=mod_access,
            )
        )

    # 2. SERVICES
    services_raw = _read_raw_csv(
        directory,
        "SERVICES",
        "SERVICES.csv",
        ("N", "SERVICE_ID", "SPECIAL_DELEGATE", "SERVICE_ROUTE", "Description", "Separator"),
        encoding=encoding,
    )
    svc_sep_idx = services_raw.col_index["Separator"]
    service_modules = [h for h in services_raw.headers[svc_sep_idx + 1 :] if h]
    db.service_modules = service_modules
    for pos, (line_no, vals) in enumerate(services_raw.rows):
        idx = _parse_int(
            _get(services_raw, vals, "N"),
            issues=issues,
            table="SERVICES",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        mod_access = {mod: _cell_str(_get(services_raw, vals, mod)) for mod in service_modules}
        db.services.append(
            ServiceEntry(
                index=idx,
                service_id=_cell_str(_get(services_raw, vals, "SERVICE_ID")),
                special_delegate=_cell_str(_get(services_raw, vals, "SPECIAL_DELEGATE")),
                service_route=_cell_str(_get(services_raw, vals, "SERVICE_ROUTE")),
                description=_get(services_raw, vals, "Description"),
                module_access=mod_access,
            )
        )

    # 3. ITEMS
    items_raw = _read_raw_csv(
        directory,
        "ITEMS",
        "ITEMS.csv",
        (
            "N",
            "ITEM_ID",
            "Name",
            "FamilyType",
            "Sprites",
            "DefaultSprite",
            "PICKABLE",
            "IDEA",
            "EXTUSABLE",
            "SpritePickable",
            "PrefabID",
            "IsPrefabDetail",
            "ActionConditions",
        ),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(items_raw.rows):
        idx = _parse_int(
            _get(items_raw, vals, "N"),
            issues=issues,
            table="ITEMS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.items.append(
            Item(
                index=idx,
                item_id=_cell_str(_get(items_raw, vals, "ITEM_ID")),
                name_id=_cell_str(_get(items_raw, vals, "Name")),
                family_type=_cell_str(_get(items_raw, vals, "FamilyType")),
                sprite_ids=_split_csv_tokens(_get(items_raw, vals, "Sprites")),
                default_sprite_id=_cell_str(_get(items_raw, vals, "DefaultSprite")),
                pickable=_parse_bool(
                    _get(items_raw, vals, "PICKABLE"),
                    issues=issues,
                    table="ITEMS",
                    csv_line=line_no,
                    column="PICKABLE",
                ),
                idea=_parse_bool(
                    _get(items_raw, vals, "IDEA"),
                    issues=issues,
                    table="ITEMS",
                    csv_line=line_no,
                    column="IDEA",
                ),
                ext_usable=_parse_bool(
                    _get(items_raw, vals, "EXTUSABLE"),
                    issues=issues,
                    table="ITEMS",
                    csv_line=line_no,
                    column="EXTUSABLE",
                ),
                sprite_pickable_id=_cell_str(_get(items_raw, vals, "SpritePickable")),
                prefab_id=_cell_str(_get(items_raw, vals, "PrefabID")),
                is_prefab_detail=_parse_bool(
                    _get(items_raw, vals, "IsPrefabDetail"),
                    issues=issues,
                    table="ITEMS",
                    csv_line=line_no,
                    column="IsPrefabDetail",
                ),
                action_condition_ids=_split_csv_tokens(_get(items_raw, vals, "ActionConditions")),
            )
        )

    # 4. ACTION_CONDITIONS
    conds_raw = _read_raw_csv(
        directory,
        "ACTION_CONDITIONS",
        "ACTION_CONDITIONS.csv",
        (
            "N",
            "ACTION_COND_ID",
            "NeededEvents",
            "NeededMomentDay",
            "srcChar",
            "srcItem",
            "Action_OK",
            "ActionWaypointTag",
            "TriggeredActions",
        ),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(conds_raw.rows):
        idx = _parse_int(
            _get(conds_raw, vals, "N"),
            issues=issues,
            table="ACTION_CONDITIONS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.action_conditions.append(
            ActionCondition(
                index=idx,
                cond_id=_cell_str(_get(conds_raw, vals, "ACTION_COND_ID")),
                needed_events=[
                    EventRef.parse(tok)
                    for tok in _split_csv_tokens(_get(conds_raw, vals, "NeededEvents"))
                ],
                needed_moment_day=_cell_str(_get(conds_raw, vals, "NeededMomentDay")),
                src_char=_cell_str(_get(conds_raw, vals, "srcChar")),
                src_item=_cell_str(_get(conds_raw, vals, "srcItem")),
                action_ok=_cell_str(_get(conds_raw, vals, "Action_OK")),
                action_waypoint_tag=_cell_str(_get(conds_raw, vals, "ActionWaypointTag")),
                triggered_actions=_split_csv_tokens(_get(conds_raw, vals, "TriggeredActions")),
            )
        )

    # 5. UNCHAIN_CONDITIONS
    unchains_raw = _read_raw_csv(
        directory,
        "UNCHAIN_CONDITIONS",
        "UNCHAIN_CONDITIONS.csv",
        (
            "N",
            "UNCHAIN_ID",
            "OnlyByRequest",
            "Repeat (reloaded several times in same Scene)",
            "IsOneShot (not linked to scene items)",
            "IgnoreIfEvent",
            "NeededEvents",
            "NeededMomentDay",
            "TriggeredActions",
        ),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(unchains_raw.rows):
        idx = _parse_int(
            _get(unchains_raw, vals, "N"),
            issues=issues,
            table="UNCHAIN_CONDITIONS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.unchain_conditions.append(
            UnchainCondition(
                index=idx,
                unchain_id=_cell_str(_get(unchains_raw, vals, "UNCHAIN_ID")),
                only_by_request=_parse_bool(
                    _get(unchains_raw, vals, "OnlyByRequest"),
                    issues=issues,
                    table="UNCHAIN_CONDITIONS",
                    csv_line=line_no,
                    column="OnlyByRequest",
                ),
                repeat=_parse_bool(
                    _get(unchains_raw, vals, "Repeat (reloaded several times in same Scene)"),
                    issues=issues,
                    table="UNCHAIN_CONDITIONS",
                    csv_line=line_no,
                    column="Repeat (reloaded several times in same Scene)",
                ),
                is_one_shot=_parse_bool(
                    _get(unchains_raw, vals, "IsOneShot (not linked to scene items)"),
                    issues=issues,
                    table="UNCHAIN_CONDITIONS",
                    csv_line=line_no,
                    column="IsOneShot (not linked to scene items)",
                ),
                ignore_if_event=EventRef.parse(
                    _cell_str(_get(unchains_raw, vals, "IgnoreIfEvent"))
                ),
                needed_events=[
                    EventRef.parse(tok)
                    for tok in _split_csv_tokens(_get(unchains_raw, vals, "NeededEvents"))
                ],
                needed_moment_day=_cell_str(_get(unchains_raw, vals, "NeededMomentDay")),
                triggered_actions=_split_csv_tokens(_get(unchains_raw, vals, "TriggeredActions")),
            )
        )

    # 6. ACTIONS
    actions_raw = _read_raw_csv(
        directory,
        "ACTIONS",
        "ACTIONS.csv",
        (
            "N",
            "ACTION_ID",
            "WaitForEnd",
            "Type",
            "TargetItem",
            "TargetSprite",
            "TargetCharacter",
            "TargetMemento",
            "TargetEvents",
            "TargetDecision",
            "TargetMomentOfDay",
            "TargetDialogue",
            "TargetDialogueOption",
            "TargetPhrase",
            "TriggerAnimation",
            "TargetAnimation",
            "TargetSound",
            "TargetScene",
            "TargetWaypointTag",
            "OptionBoolNullable1",
            "OptionBoolNullable2",
            "OptionInt",
            "Delay (ms)",
            "CustomFunction",
            "TargetCardGame",
        ),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(actions_raw.rows):
        idx = _parse_int(
            _get(actions_raw, vals, "N"),
            issues=issues,
            table="ACTIONS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.actions.append(
            Action(
                index=idx,
                action_id=_cell_str(_get(actions_raw, vals, "ACTION_ID")),
                wait_for_end=_parse_bool(
                    _get(actions_raw, vals, "WaitForEnd"),
                    issues=issues,
                    table="ACTIONS",
                    csv_line=line_no,
                    column="WaitForEnd",
                ),
                action_type=_cell_str(_get(actions_raw, vals, "Type")),
                target_item=_cell_str(_get(actions_raw, vals, "TargetItem")),
                target_sprite=_cell_str(_get(actions_raw, vals, "TargetSprite")),
                target_character=_cell_str(_get(actions_raw, vals, "TargetCharacter")),
                target_memento=_cell_str(_get(actions_raw, vals, "TargetMemento")),
                target_events=[
                    EventRef.parse(tok)
                    for tok in _split_csv_tokens(_get(actions_raw, vals, "TargetEvents"))
                ],
                target_decision=_cell_str(_get(actions_raw, vals, "TargetDecision")),
                target_moment_of_day=_cell_str(_get(actions_raw, vals, "TargetMomentOfDay")),
                target_dialogue=_cell_str(_get(actions_raw, vals, "TargetDialogue")),
                target_dialogue_option=_cell_str(
                    _get(actions_raw, vals, "TargetDialogueOption")
                ),
                target_phrase=_cell_str(_get(actions_raw, vals, "TargetPhrase")),
                trigger_animation=_cell_str(_get(actions_raw, vals, "TriggerAnimation")),
                target_animation=_cell_str(_get(actions_raw, vals, "TargetAnimation")),
                target_sound=_cell_str(_get(actions_raw, vals, "TargetSound")),
                target_scene=_cell_str(_get(actions_raw, vals, "TargetScene")),
                target_waypoint_tag=_cell_str(_get(actions_raw, vals, "TargetWaypointTag")),
                option_bool_nullable_1=_parse_nullable_bool(
                    _get(actions_raw, vals, "OptionBoolNullable1"),
                    issues=issues,
                    table="ACTIONS",
                    csv_line=line_no,
                    column="OptionBoolNullable1",
                ),
                option_bool_nullable_2=_parse_nullable_bool(
                    _get(actions_raw, vals, "OptionBoolNullable2"),
                    issues=issues,
                    table="ACTIONS",
                    csv_line=line_no,
                    column="OptionBoolNullable2",
                ),
                option_int=_parse_int(
                    _get(actions_raw, vals, "OptionInt"),
                    issues=issues,
                    table="ACTIONS",
                    csv_line=line_no,
                    column="OptionInt",
                ),
                delay_ms=_parse_int(
                    _get(actions_raw, vals, "Delay (ms)"),
                    issues=issues,
                    table="ACTIONS",
                    csv_line=line_no,
                    column="Delay (ms)",
                ),
                custom_function=_cell_str(_get(actions_raw, vals, "CustomFunction")),
                target_card_game=_cell_str(_get(actions_raw, vals, "TargetCardGame")),
            )
        )

    # 7. SPRITES
    sprites_raw = _read_raw_csv(
        directory,
        "SPRITES",
        "SPRITES.csv",
        ("N", "SPRITE_ID", "PATH", "ATLAS"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(sprites_raw.rows):
        idx = _parse_int(
            _get(sprites_raw, vals, "N"),
            issues=issues,
            table="SPRITES",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.sprites.append(
            Sprite(
                index=idx,
                sprite_id=_cell_str(_get(sprites_raw, vals, "SPRITE_ID")),
                path=_cell_str(_get(sprites_raw, vals, "PATH")),
                atlas=_cell_str(_get(sprites_raw, vals, "ATLAS")),
            )
        )

    # 8. SOUNDS
    sounds_raw = _read_raw_csv(
        directory,
        "SOUNDS",
        "SOUNDS.csv",
        ("N", "SOUND_ID", "Effect", "PATH"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(sounds_raw.rows):
        idx = _parse_int(
            _get(sounds_raw, vals, "N"),
            issues=issues,
            table="SOUNDS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.sounds.append(
            Sound(
                index=idx,
                sound_id=_cell_str(_get(sounds_raw, vals, "SOUND_ID")),
                effect=_cell_str(_get(sounds_raw, vals, "Effect")),
                path=_cell_str(_get(sounds_raw, vals, "PATH")),
            )
        )

    # 9. DIALOGS
    dialogs_raw = _read_raw_csv(
        directory,
        "DIALOGS",
        "DIALOGS.csv",
        ("N", "DIALOG_ID", "Talkers", "Options"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(dialogs_raw.rows):
        idx = _parse_int(
            _get(dialogs_raw, vals, "N"),
            issues=issues,
            table="DIALOGS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.dialogs.append(
            Dialog(
                index=idx,
                dialog_id=_cell_str(_get(dialogs_raw, vals, "DIALOG_ID")),
                talker_item_ids=_split_csv_tokens(_get(dialogs_raw, vals, "Talkers")),
                option_ids=_split_csv_tokens(_get(dialogs_raw, vals, "Options")),
            )
        )

    # 10. DIALOG_OPTIONS
    dialog_opts_raw = _read_raw_csv(
        directory,
        "DIALOG_OPTIONS",
        "DIALOG_OPTIONS.csv",
        (
            "N",
            "DIALOG_OPTION_ID",
            "NeededEvents",
            "NeededMomentOfDay",
            "ActionsTriggered",
            "DialogTriggered",
            "IsRandomized",
            "Phrases",
        ),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(dialog_opts_raw.rows):
        idx = _parse_int(
            _get(dialog_opts_raw, vals, "N"),
            issues=issues,
            table="DIALOG_OPTIONS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.dialog_options.append(
            DialogOption(
                index=idx,
                option_id=_cell_str(_get(dialog_opts_raw, vals, "DIALOG_OPTION_ID")),
                needed_events=[
                    EventRef.parse(tok)
                    for tok in _split_csv_tokens(_get(dialog_opts_raw, vals, "NeededEvents"))
                ],
                needed_moment_of_day=_cell_str(_get(dialog_opts_raw, vals, "NeededMomentOfDay")),
                actions_triggered=_split_csv_tokens(
                    _get(dialog_opts_raw, vals, "ActionsTriggered")
                ),
                dialog_triggered=_cell_str(_get(dialog_opts_raw, vals, "DialogTriggered")),
                is_randomized=_parse_bool(
                    _get(dialog_opts_raw, vals, "IsRandomized"),
                    issues=issues,
                    table="DIALOG_OPTIONS",
                    csv_line=line_no,
                    column="IsRandomized",
                ),
                phrase_ids=_split_csv_tokens(_get(dialog_opts_raw, vals, "Phrases")),
            )
        )

    # 11. DECISIONS
    decisions_raw = _read_raw_csv(
        directory,
        "DECISIONS",
        "DECISIONS.csv",
        ("N", "DECISION_ID", "OPTIONS"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(decisions_raw.rows):
        idx = _parse_int(
            _get(decisions_raw, vals, "N"),
            issues=issues,
            table="DECISIONS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.decisions.append(
            Decision(
                index=idx,
                decision_id=_cell_str(_get(decisions_raw, vals, "DECISION_ID")),
                option_ids=_split_csv_tokens(_get(decisions_raw, vals, "OPTIONS")),
            )
        )

    # 12. DECISION_OPTIONS
    decision_opts_raw = _read_raw_csv(
        directory,
        "DECISION_OPTIONS",
        "DECISION_OPTIONS.csv",
        ("N", "DECISION_OPTION_ID", "Phrase", "ActionsTriggered"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(decision_opts_raw.rows):
        idx = _parse_int(
            _get(decision_opts_raw, vals, "N"),
            issues=issues,
            table="DECISION_OPTIONS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.decision_options.append(
            DecisionOption(
                index=idx,
                option_id=_cell_str(_get(decision_opts_raw, vals, "DECISION_OPTION_ID")),
                phrase_id=_cell_str(_get(decision_opts_raw, vals, "Phrase")),
                actions_triggered=_split_csv_tokens(
                    _get(decision_opts_raw, vals, "ActionsTriggered")
                ),
            )
        )

    # 13. NAMES
    names_raw = _read_raw_csv(
        directory,
        "NAMES",
        "NAMES.csv",
        ("N", "NAME_ID", "Name_English", "Name_Spanish"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(names_raw.rows):
        idx = _parse_int(
            _get(names_raw, vals, "N"),
            issues=issues,
            table="NAMES",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.names.append(
            LocalizedName(
                index=idx,
                name_id=_cell_str(_get(names_raw, vals, "NAME_ID")),
                name_english=_get(names_raw, vals, "Name_English"),
                name_spanish=_get(names_raw, vals, "Name_Spanish"),
            )
        )

    # 14. PHRASES
    phrases_raw = _read_raw_csv(
        directory,
        "PHRASES",
        "PHRASES.csv",
        (
            "N",
            "PHRASE_ID",
            "TalkerIndex",
            "Sound",
            "AnimationTriggerTalker1",
            "AnimationTriggerTalker2",
            "AnimationTriggerTalker3",
            "Text_English",
            "Text_Spanish",
        ),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(phrases_raw.rows):
        idx = _parse_int(
            _get(phrases_raw, vals, "N"),
            issues=issues,
            table="PHRASES",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        talker_idx = _parse_int(
            _get(phrases_raw, vals, "TalkerIndex"),
            issues=issues,
            table="PHRASES",
            csv_line=line_no,
            column="TalkerIndex",
        )
        db.phrases.append(
            Phrase(
                index=idx,
                phrase_id=_cell_str(_get(phrases_raw, vals, "PHRASE_ID")),
                talker_index=talker_idx,
                sound_id=_cell_str(_get(phrases_raw, vals, "Sound")),
                animation_trigger_talker_1=_cell_str(
                    _get(phrases_raw, vals, "AnimationTriggerTalker1")
                ),
                animation_trigger_talker_2=_cell_str(
                    _get(phrases_raw, vals, "AnimationTriggerTalker2")
                ),
                animation_trigger_talker_3=_cell_str(
                    _get(phrases_raw, vals, "AnimationTriggerTalker3")
                ),
                text_english=_get(phrases_raw, vals, "Text_English"),
                text_spanish=_get(phrases_raw, vals, "Text_Spanish"),
            )
        )

    # 15. ROOMS (N starts at -1 for ROOM_NONE)
    rooms_raw = _read_raw_csv(
        directory,
        "ROOMS",
        "ROOMS.csv",
        (
            "N",
            "ROOM_ID",
            "BackgroundSprite",
            "BackgroundMusic",
            "NeededBackgrounds_Sprites",
            "NeededItems",
            "NeededPrefabs",
            "NeededSounds",
            "BackgroundActionConditions (6s)",
            "OnEntryConditions",
            "OnExitConditions",
        ),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(rooms_raw.rows):
        idx = _parse_int(
            _get(rooms_raw, vals, "N"),
            issues=issues,
            table="ROOMS",
            csv_line=line_no,
            column="N",
            default=pos - 1,
            allow_empty_as_positional=True,
        )
        db.rooms.append(
            Room(
                index=idx,
                room_id=_cell_str(_get(rooms_raw, vals, "ROOM_ID")),
                background_sprites=_split_csv_tokens(_get(rooms_raw, vals, "BackgroundSprite")),
                background_music=_split_csv_tokens(_get(rooms_raw, vals, "BackgroundMusic")),
                needed_background_sprites=_split_csv_tokens(
                    _get(rooms_raw, vals, "NeededBackgrounds_Sprites")
                ),
                needed_items=_split_csv_tokens(_get(rooms_raw, vals, "NeededItems")),
                needed_prefabs=_split_csv_tokens(_get(rooms_raw, vals, "NeededPrefabs")),
                needed_sounds=_split_csv_tokens(_get(rooms_raw, vals, "NeededSounds")),
                background_action_conditions_6s=_split_csv_tokens(
                    _get(rooms_raw, vals, "BackgroundActionConditions (6s)")
                ),
                on_entry_conditions=_split_csv_tokens(_get(rooms_raw, vals, "OnEntryConditions")),
                on_exit_conditions=_split_csv_tokens(_get(rooms_raw, vals, "OnExitConditions")),
            )
        )

    # 16-23. TYPES catalogs
    db.character_types = _parse_catalog(
        _read_raw_csv(
            directory,
            "CHARACTER_TYPES",
            "CHARACTER_TYPES.csv",
            ("N", "CHARACTER_TYPE_ID"),
            encoding=encoding,
        ),
        "CHARACTER_TYPE_ID",
        issues,
    )
    db.item_use_animations = _parse_catalog(
        _read_raw_csv(
            directory,
            "ITEM_USE_ANIMATIONS",
            "ITEM_USE_ANIMATIONS.csv",
            ("N", "ANIMATION_ID"),
            encoding=encoding,
        ),
        "ANIMATION_ID",
        issues,
    )
    db.interactions = _parse_catalog(
        _read_raw_csv(
            directory,
            "INTERACTIONS",
            "INTERACTIONS.csv",
            ("N", "INTERACTION_ID"),
            encoding=encoding,
        ),
        "INTERACTION_ID",
        issues,
    )
    db.action_types = _parse_catalog(
        _read_raw_csv(
            directory,
            "ACTION_TYPES",
            "ACTION_TYPES.csv",
            ("N", "ACTION_TYPE_ID"),
            encoding=encoding,
        ),
        "ACTION_TYPE_ID",
        issues,
    )
    db.animation_triggers = _parse_catalog(
        _read_raw_csv(
            directory,
            "ANIMATION_TRIGGERS",
            "ANIMATION_TRIGGERS.csv",
            ("N", "ANIMATION_TRIGGER_ID"),
            encoding=encoding,
        ),
        "ANIMATION_TRIGGER_ID",
        issues,
        comment_column="Comment",
    )
    db.item_family_types = _parse_catalog(
        _read_raw_csv(
            directory,
            "ITEM_FAMILY_TYPES",
            "ITEM_FAMILY_TYPES.csv",
            ("N", "ITEM_FAMILY_TYPE_ID"),
            encoding=encoding,
        ),
        "ITEM_FAMILY_TYPE_ID",
        issues,
    )
    db.moment_types = _parse_catalog(
        _read_raw_csv(
            directory,
            "MOMENT_TYPES",
            "MOMENT_TYPES.csv",
            ("N", "MOMENT_TYPE_ID"),
            encoding=encoding,
        ),
        "MOMENT_TYPE_ID",
        issues,
    )
    db.custom_functions = _parse_catalog(
        _read_raw_csv(
            directory,
            "CUSTOM_FUNCTIONS",
            "CUSTOM_FUNCTIONS.csv",
            ("N", "CUSTOM_FUNCTION_ID"),
            encoding=encoding,
        ),
        "CUSTOM_FUNCTION_ID",
        issues,
    )

    # 24. EVENTS
    events_raw = _read_raw_csv(
        directory,
        "EVENTS",
        "EVENTS.csv",
        ("N", "EVENT_ID"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(events_raw.rows):
        idx = _parse_int(
            _get(events_raw, vals, "N"),
            issues=issues,
            table="EVENTS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.events.append(Event(index=idx, event_id=_cell_str(_get(events_raw, vals, "EVENT_ID"))))

    # 25. MEMENTO_PARENTS (Children is derived from MEMENTOS)
    memento_parents_raw = _read_raw_csv(
        directory,
        "MEMENTO_PARENTS",
        "MEMENTO_PARENTS.csv",
        ("N", "MEMENTO_PARENT_ID", "Name", "Sprite", "AssocItem", "AssocChar"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(memento_parents_raw.rows):
        idx = _parse_int(
            _get(memento_parents_raw, vals, "N"),
            issues=issues,
            table="MEMENTO_PARENTS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.memento_parents.append(
            MementoParent(
                index=idx,
                parent_id=_cell_str(_get(memento_parents_raw, vals, "MEMENTO_PARENT_ID")),
                name_id=_cell_str(_get(memento_parents_raw, vals, "Name")),
                sprite_id=_cell_str(_get(memento_parents_raw, vals, "Sprite")),
                assoc_item_id=_cell_str(_get(memento_parents_raw, vals, "AssocItem")),
                assoc_char_id=_cell_str(_get(memento_parents_raw, vals, "AssocChar")),
            )
        )

    # 26. MEMENTOS
    mementos_raw = _read_raw_csv(
        directory,
        "MEMENTOS",
        "MEMENTOS.csv",
        ("N", "MEMENTO_ID", "Parent", "Phrase", "Final"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(mementos_raw.rows):
        idx = _parse_int(
            _get(mementos_raw, vals, "N"),
            issues=issues,
            table="MEMENTOS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.mementos.append(
            Memento(
                index=idx,
                memento_id=_cell_str(_get(mementos_raw, vals, "MEMENTO_ID")),
                parent_id=_cell_str(_get(mementos_raw, vals, "Parent")),
                phrase_id=_cell_str(_get(mementos_raw, vals, "Phrase")),
                final=_parse_bool(
                    _get(mementos_raw, vals, "Final"),
                    issues=issues,
                    table="MEMENTOS",
                    csv_line=line_no,
                    column="Final",
                ),
            )
        )

    # 27. EVENT_COMBIS (validate schema; runtime combinations are derived from EVENTS)
    _read_raw_csv(
        directory,
        "EVENT_COMBIS",
        "EVENT_COMBIS.csv",
        ("N", "EVENT_COMBI_ID"),
        encoding=encoding,
    )

    # 28. PREFABS
    prefabs_raw = _read_raw_csv(
        directory,
        "PREFABS",
        "PREFABS.csv",
        ("N", "DETAIL_ID", "PREFAB_ADDRESSABLE"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(prefabs_raw.rows):
        idx = _parse_int(
            _get(prefabs_raw, vals, "N"),
            issues=issues,
            table="PREFABS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.prefabs.append(
            Prefab(
                index=idx,
                detail_id=_cell_str(_get(prefabs_raw, vals, "DETAIL_ID")),
                prefab_addressable=_cell_str(_get(prefabs_raw, vals, "PREFAB_ADDRESSABLE")),
            )
        )

    # 29. ANIMATIONS
    anims_raw = _read_raw_csv(
        directory,
        "ANIMATIONS",
        "ANIMATIONS.csv",
        ("N", "ANIMATION_ID", "CAUSES_GAME_ANIM_MODE"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(anims_raw.rows):
        idx = _parse_int(
            _get(anims_raw, vals, "N"),
            issues=issues,
            table="ANIMATIONS",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.animations.append(
            Animation(
                index=idx,
                animation_id=_cell_str(_get(anims_raw, vals, "ANIMATION_ID")),
                causes_game_anim_mode=_parse_bool(
                    _get(anims_raw, vals, "CAUSES_GAME_ANIM_MODE"),
                    issues=issues,
                    table="ANIMATIONS",
                    csv_line=line_no,
                    column="CAUSES_GAME_ANIM_MODE",
                ),
            )
        )

    # 30. CARD_GAMES
    card_games_raw = _read_raw_csv(
        directory,
        "CARD_GAMES",
        "CARD_GAMES.csv",
        ("N", "CARD_GAME_ID", "Useless_"),
        encoding=encoding,
    )
    for pos, (line_no, vals) in enumerate(card_games_raw.rows):
        idx = _parse_int(
            _get(card_games_raw, vals, "N"),
            issues=issues,
            table="CARD_GAMES",
            csv_line=line_no,
            column="N",
            default=pos,
            allow_empty_as_positional=True,
        )
        db.card_games.append(
            CardGame(
                index=idx,
                card_game_id=_cell_str(_get(card_games_raw, vals, "CARD_GAME_ID")),
                useless=_parse_bool(
                    _get(card_games_raw, vals, "Useless_"),
                    issues=issues,
                    table="CARD_GAMES",
                    csv_line=line_no,
                    column="Useless_",
                ),
            )
        )

    if uncached_varmap_arrays:
        derived_sizes = db.compute_varmap_derived_array_sizes()
        for entry in db.varmap:
            if entry.enum_id in uncached_varmap_arrays:
                entry.array_size = derived_sizes[entry.enum_id]

    parse_errors = [i for i in issues if i.severity == ValidationSeverity.ERROR]
    if strict and parse_errors:
        raise CsvTableParseError(
            f"CSV directory '{directory.name}' failed strict parsing with "
            f"{len(parse_errors)} error(s).",
            issues=parse_errors,
        )

    return CsvReadResult(database=db, parse_issues=issues)

