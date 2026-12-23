"""Strict openpyxl reader for Fifth Room .xlsx workbooks."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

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
from fifth_room_tooling.io.errors import ExcelImportError, MissingSheetError, TableParseError

REQUIRED_SHEETS: tuple[str, ...] = (
    "VARMAP",
    "SERVICES",
    "ITEMS",
    "ACTION_CONDS",
    "SPRITES",
    "SOUNDS",
    "DIALOGS",
    "DECISIONS",
    "NAMES",
    "PHRASES",
    "ROOMS",
    "TYPES",
    "EVENTS",
    "PREFABS",
    "ANIMATIONS",
)

IGNORED_SHEETS: frozenset[str] = frozenset({"FN", "_TODO"})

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
class ExcelReadResult:
    """Output of reading an .xlsx workbook, including non-fatal cell parse issues."""

    database: GameDatabase
    parse_issues: list[ValidationIssue] = field(default_factory=list)


@dataclass(frozen=True)
class _RawTable:
    sheet: str
    table: str
    header_row: int
    headers: list[str]
    col_index: dict[str, int]
    rows: list[tuple[int, list[Any]]]


def _cell_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _cell_text_preserve(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _split_csv_tokens(value: Any) -> list[str]:
    text = _cell_str(value)
    if not text:
        return []
    return [token.strip() for token in text.split(",") if token.strip()]


def _parse_int(
    value: Any,
    *,
    issues: list[ValidationIssue],
    sheet: str,
    table: str,
    excel_row: int,
    column: str,
    default: int = 0,
    allow_none_as_uncached: bool = False,
) -> int:
    if value is None or (isinstance(value, str) and not value.strip()):
        if allow_none_as_uncached:
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.WARNING,
                    code="UNCACHED_INDEX_FORMULA",
                    sheet=sheet,
                    table=table,
                    row_index=excel_row,
                    column=column,
                    message=(
                        f"Cell {sheet}!{column} (Excel row {excel_row}) is empty (likely an "
                        f"uncached formula); using positional value {default}."
                    ),
                )
            )
            return default
        issues.append(
            ValidationIssue(
                severity=ValidationSeverity.ERROR,
                code="INVALID_INT",
                sheet=sheet,
                table=table,
                row_index=excel_row,
                column=column,
                message=f"Expected integer in '{column}' at Excel row {excel_row}, got empty cell.",
            )
        )
        return default
    if isinstance(value, bool):
        issues.append(
            ValidationIssue(
                severity=ValidationSeverity.ERROR,
                code="INVALID_INT",
                sheet=sheet,
                table=table,
                row_index=excel_row,
                column=column,
                message=(
                    f"Expected integer in '{column}' at Excel row {excel_row}, "
                    f"got boolean {value!r}."
                ),
            )
        )
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            pass
    issues.append(
        ValidationIssue(
            severity=ValidationSeverity.ERROR,
            code="INVALID_INT",
            sheet=sheet,
            table=table,
            row_index=excel_row,
            column=column,
            message=f"Expected integer in '{column}' at Excel row {excel_row}, got {value!r}.",
        )
    )
    return default


def _parse_bool(
    value: Any,
    *,
    issues: list[ValidationIssue],
    sheet: str,
    table: str,
    excel_row: int,
    column: str,
    default: bool = False,
) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        upper = value.strip().upper()
        if upper == "TRUE":
            return True
        if upper == "FALSE":
            return False
    issues.append(
        ValidationIssue(
            severity=ValidationSeverity.ERROR,
            code="INVALID_BOOL",
            sheet=sheet,
            table=table,
            row_index=excel_row,
            column=column,
            message=f"Expected TRUE/FALSE in '{column}' at Excel row {excel_row}, got {value!r}.",
        )
    )
    return default


def _parse_yn_bool(
    value: Any,
    *,
    issues: list[ValidationIssue],
    sheet: str,
    table: str,
    excel_row: int,
    column: str,
) -> bool:
    if isinstance(value, str):
        upper = value.strip().upper()
        if upper == "Y":
            return True
        if upper == "N":
            return False
    issues.append(
        ValidationIssue(
            severity=ValidationSeverity.ERROR,
            code="INVALID_YN_FLAG",
            sheet=sheet,
            table=table,
            row_index=excel_row,
            column=column,
            message=f"Expected 'Y' or 'N' in '{column}' at Excel row {excel_row}, got {value!r}.",
        )
    )
    return False


def _parse_nullable_bool(
    value: Any,
    *,
    issues: list[ValidationIssue],
    sheet: str,
    table: str,
    excel_row: int,
    column: str,
) -> NullableBool:
    if isinstance(value, bool):
        return NullableBool.TRUE if value else NullableBool.FALSE
    if value is None:
        return NullableBool.NONE
    try:
        return NullableBool.parse(str(value))
    except ValueError:
        issues.append(
            ValidationIssue(
                severity=ValidationSeverity.ERROR,
                code="INVALID_NULLABLE_BOOL",
                sheet=sheet,
                table=table,
                row_index=excel_row,
                column=column,
                message=(
                    f"Expected TRUE/FALSE/NONE in '{column}' at Excel row {excel_row}, "
                    f"got {value!r}."
                ),
            )
        )
        return NullableBool.NONE


def _extract_stacked_table(
    ws: Worksheet,
    sheet_name: str,
    table_name: str,
    key_column: str,
    required_columns: tuple[str, ...],
    *,
    max_col_override: int | None = None,
) -> _RawTable:
    """Locate a table whose column A is 'N' and column B is `key_column`."""
    header_row_idx: int | None = None
    for row_idx in range(1, ws.max_row + 1):
        col_a = _cell_str(ws.cell(row=row_idx, column=1).value)
        col_b = _cell_str(ws.cell(row=row_idx, column=2).value)
        if col_a == "N" and col_b == key_column:
            header_row_idx = row_idx
            break

    if header_row_idx is None:
        raise TableParseError(
            f"Could not find table '{table_name}' (header 'N' | '{key_column}') "
            f"in sheet '{sheet_name}'.",
            sheet=sheet_name,
            table=table_name,
        )

    max_col = max_col_override if max_col_override is not None else ws.max_column
    headers: list[str] = []
    col_index: dict[str, int] = {}
    for col_idx in range(1, max_col + 1):
        raw_header = _cell_str(ws.cell(row=header_row_idx, column=col_idx).value)
        if not raw_header:
            if col_idx > len(required_columns):
                break
            headers.append("")
            continue
        headers.append(raw_header)
        if raw_header not in col_index:
            col_index[raw_header] = col_idx - 1

    missing_cols = [col for col in required_columns if col not in col_index]
    if missing_cols:
        raise TableParseError(
            f"Table '{table_name}' in sheet '{sheet_name}' (row {header_row_idx}) is missing "
            f"required column(s): {', '.join(missing_cols)}.",
            sheet=sheet_name,
            table=table_name,
        )

    width = len(headers)
    rows: list[tuple[int, list[Any]]] = []
    for row_idx in range(header_row_idx + 1, ws.max_row + 1):
        col_a_val = ws.cell(row=row_idx, column=1).value
        col_b_val = ws.cell(row=row_idx, column=2).value
        col_a_str = _cell_str(col_a_val)
        col_b_str = _cell_str(col_b_val)

        if not col_a_str and not col_b_str:
            break
        if col_a_str == "N" and col_b_str != "":
            break

        row_values = [ws.cell(row=row_idx, column=c).value for c in range(1, width + 1)]
        rows.append((row_idx, row_values))

    return _RawTable(
        sheet=sheet_name,
        table=table_name,
        header_row=header_row_idx,
        headers=headers,
        col_index=col_index,
        rows=rows,
    )


def _get(raw: _RawTable, row_values: list[Any], column: str) -> Any:
    idx = raw.col_index[column]
    return row_values[idx] if idx < len(row_values) else None


def _parse_catalog(
    raw: _RawTable,
    key_column: str,
    issues: list[ValidationIssue],
    *,
    comment_column: str | None = None,
) -> list[CatalogEntry]:
    entries: list[CatalogEntry] = []
    has_comment = comment_column is not None and comment_column in raw.col_index
    for pos, (excel_row, vals) in enumerate(raw.rows):
        index = _parse_int(
            _get(raw, vals, "N"),
            issues=issues,
            sheet=raw.sheet,
            table=raw.table,
            excel_row=excel_row,
            column="N",
            default=pos,
            allow_none_as_uncached=True,
        )
        entry_id = _cell_str(_get(raw, vals, key_column))
        comment = (
            _cell_str(_get(raw, vals, comment_column))
            if (has_comment and comment_column is not None)
            else ""
        )
        entries.append(CatalogEntry(index=index, entry_id=entry_id, comment=comment))
    return entries


def read_excel_workbook(path: Path, *, strict: bool = False) -> ExcelReadResult:
    """Read a Fifth Room .xlsx workbook into a GameDatabase.

    Raises:
        ExcelImportError: if the file cannot be opened as a valid .xlsx archive.
        MissingSheetError: if any of the 15 required sheets is absent.
        TableParseError: if a required subtable/column is missing, or if `strict=True`
            and any cell-level ERROR issue is encountered.
    """
    if not path.exists():
        raise ExcelImportError(f"Workbook file not found: {path}")

    try:
        wb = load_workbook(filename=path, data_only=True, read_only=False)
    except Exception as exc:
        raise ExcelImportError(f"Failed to open workbook '{path}': {exc}") from exc

    issues: list[ValidationIssue] = []
    try:
        sheet_names = set(wb.sheetnames)
        missing_sheets = [s for s in REQUIRED_SHEETS if s not in sheet_names]
        if missing_sheets:
            raise MissingSheetError(missing_sheets)

        for sheet_name in REQUIRED_SHEETS:
            ws = wb[sheet_name]
            if ws.merged_cells.ranges:
                ranges_str = ", ".join(str(rng) for rng in ws.merged_cells.ranges)
                issues.append(
                    ValidationIssue(
                        severity=ValidationSeverity.ERROR,
                        code="MERGED_CELLS_NOT_SUPPORTED",
                        sheet=sheet_name,
                        table=sheet_name,
                        row_index=None,
                        column=None,
                        message=(
                            f"Sheet '{sheet_name}' contains merged cell range(s): {ranges_str}."
                        ),
                    )
                )

        db = GameDatabase()

        # 1. VARMAP
        varmap_raw = _extract_stacked_table(
            wb["VARMAP"],
            "VARMAP",
            "VARMAP",
            "ENUM_ID",
            ("N", "ENUM_ID", "TYPE", "SAFE", "ARRAY", "DEFVALUE", "SAVE", "Separator"),
        )
        sep_idx = varmap_raw.col_index["Separator"]
        varmap_modules = [h for h in varmap_raw.headers[sep_idx + 1 :] if h]
        db.varmap_modules = varmap_modules
        uncached_varmap_arrays: set[str] = set()
        for pos, (excel_row, vals) in enumerate(varmap_raw.rows):
            enum_id = _cell_str(_get(varmap_raw, vals, "ENUM_ID"))
            idx = _parse_int(
                _get(varmap_raw, vals, "N"),
                issues=issues,
                sheet="VARMAP",
                table="VARMAP",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            safe = _parse_int(
                _get(varmap_raw, vals, "SAFE"),
                issues=issues,
                sheet="VARMAP",
                table="VARMAP",
                excel_row=excel_row,
                column="SAFE",
            )
            raw_array = _get(varmap_raw, vals, "ARRAY")
            if raw_array is None and enum_id in _DERIVED_VARMAP_IDS:
                array_size = 0
                uncached_varmap_arrays.add(enum_id)
            else:
                array_size = _parse_int(
                    raw_array,
                    issues=issues,
                    sheet="VARMAP",
                    table="VARMAP",
                    excel_row=excel_row,
                    column="ARRAY",
                )
            save_flag = _parse_yn_bool(
                _get(varmap_raw, vals, "SAVE"),
                issues=issues,
                sheet="VARMAP",
                table="VARMAP",
                excel_row=excel_row,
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
        services_raw = _extract_stacked_table(
            wb["SERVICES"],
            "SERVICES",
            "SERVICES",
            "SERVICE_ID",
            (
                "N",
                "SERVICE_ID",
                "SPECIAL_DELEGATE",
                "SERVICE_ROUTE",
                "Description",
                "Separator",
            ),
        )
        svc_sep_idx = services_raw.col_index["Separator"]
        service_modules = [h for h in services_raw.headers[svc_sep_idx + 1 :] if h]
        db.service_modules = service_modules
        for pos, (excel_row, vals) in enumerate(services_raw.rows):
            idx = _parse_int(
                _get(services_raw, vals, "N"),
                issues=issues,
                sheet="SERVICES",
                table="SERVICES",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            mod_access = {mod: _cell_str(_get(services_raw, vals, mod)) for mod in service_modules}
            db.services.append(
                ServiceEntry(
                    index=idx,
                    service_id=_cell_str(_get(services_raw, vals, "SERVICE_ID")),
                    special_delegate=_cell_str(_get(services_raw, vals, "SPECIAL_DELEGATE")),
                    service_route=_cell_str(_get(services_raw, vals, "SERVICE_ROUTE")),
                    description=_cell_str(_get(services_raw, vals, "Description")),
                    module_access=mod_access,
                )
            )

        # 3. ITEMS
        items_raw = _extract_stacked_table(
            wb["ITEMS"],
            "ITEMS",
            "ITEMS",
            "ITEM_ID",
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
        )
        for pos, (excel_row, vals) in enumerate(items_raw.rows):
            idx = _parse_int(
                _get(items_raw, vals, "N"),
                issues=issues,
                sheet="ITEMS",
                table="ITEMS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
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
                        sheet="ITEMS",
                        table="ITEMS",
                        excel_row=excel_row,
                        column="PICKABLE",
                    ),
                    idea=_parse_bool(
                        _get(items_raw, vals, "IDEA"),
                        issues=issues,
                        sheet="ITEMS",
                        table="ITEMS",
                        excel_row=excel_row,
                        column="IDEA",
                    ),
                    ext_usable=_parse_bool(
                        _get(items_raw, vals, "EXTUSABLE"),
                        issues=issues,
                        sheet="ITEMS",
                        table="ITEMS",
                        excel_row=excel_row,
                        column="EXTUSABLE",
                    ),
                    sprite_pickable_id=_cell_str(_get(items_raw, vals, "SpritePickable")),
                    prefab_id=_cell_str(_get(items_raw, vals, "PrefabID")),
                    is_prefab_detail=_parse_bool(
                        _get(items_raw, vals, "IsPrefabDetail"),
                        issues=issues,
                        sheet="ITEMS",
                        table="ITEMS",
                        excel_row=excel_row,
                        column="IsPrefabDetail",
                    ),
                    action_condition_ids=_split_csv_tokens(
                        _get(items_raw, vals, "ActionConditions")
                    ),
                )
            )

        # 4. ACTION_CONDS (3 stacked tables)
        ws_ac = wb["ACTION_CONDS"]
        conds_raw = _extract_stacked_table(
            ws_ac,
            "ACTION_CONDS",
            "ACTION_CONDITIONS",
            "ACTION_COND_ID",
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
        )
        for pos, (excel_row, vals) in enumerate(conds_raw.rows):
            idx = _parse_int(
                _get(conds_raw, vals, "N"),
                issues=issues,
                sheet="ACTION_CONDS",
                table="ACTION_CONDITIONS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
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

        unchains_raw = _extract_stacked_table(
            ws_ac,
            "ACTION_CONDS",
            "UNCHAIN_CONDITIONS",
            "UNCHAIN_ID",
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
        )
        for pos, (excel_row, vals) in enumerate(unchains_raw.rows):
            idx = _parse_int(
                _get(unchains_raw, vals, "N"),
                issues=issues,
                sheet="ACTION_CONDS",
                table="UNCHAIN_CONDITIONS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.unchain_conditions.append(
                UnchainCondition(
                    index=idx,
                    unchain_id=_cell_str(_get(unchains_raw, vals, "UNCHAIN_ID")),
                    only_by_request=_parse_bool(
                        _get(unchains_raw, vals, "OnlyByRequest"),
                        issues=issues,
                        sheet="ACTION_CONDS",
                        table="UNCHAIN_CONDITIONS",
                        excel_row=excel_row,
                        column="OnlyByRequest",
                    ),
                    repeat=_parse_bool(
                        _get(unchains_raw, vals, "Repeat (reloaded several times in same Scene)"),
                        issues=issues,
                        sheet="ACTION_CONDS",
                        table="UNCHAIN_CONDITIONS",
                        excel_row=excel_row,
                        column="Repeat (reloaded several times in same Scene)",
                    ),
                    is_one_shot=_parse_bool(
                        _get(unchains_raw, vals, "IsOneShot (not linked to scene items)"),
                        issues=issues,
                        sheet="ACTION_CONDS",
                        table="UNCHAIN_CONDITIONS",
                        excel_row=excel_row,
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
                    triggered_actions=_split_csv_tokens(
                        _get(unchains_raw, vals, "TriggeredActions")
                    ),
                )
            )

        actions_raw = _extract_stacked_table(
            ws_ac,
            "ACTION_CONDS",
            "ACTIONS",
            "ACTION_ID",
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
        )
        for pos, (excel_row, vals) in enumerate(actions_raw.rows):
            idx = _parse_int(
                _get(actions_raw, vals, "N"),
                issues=issues,
                sheet="ACTION_CONDS",
                table="ACTIONS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.actions.append(
                Action(
                    index=idx,
                    action_id=_cell_str(_get(actions_raw, vals, "ACTION_ID")),
                    wait_for_end=_parse_bool(
                        _get(actions_raw, vals, "WaitForEnd"),
                        issues=issues,
                        sheet="ACTION_CONDS",
                        table="ACTIONS",
                        excel_row=excel_row,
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
                        sheet="ACTION_CONDS",
                        table="ACTIONS",
                        excel_row=excel_row,
                        column="OptionBoolNullable1",
                    ),
                    option_bool_nullable_2=_parse_nullable_bool(
                        _get(actions_raw, vals, "OptionBoolNullable2"),
                        issues=issues,
                        sheet="ACTION_CONDS",
                        table="ACTIONS",
                        excel_row=excel_row,
                        column="OptionBoolNullable2",
                    ),
                    option_int=_parse_int(
                        _get(actions_raw, vals, "OptionInt"),
                        issues=issues,
                        sheet="ACTION_CONDS",
                        table="ACTIONS",
                        excel_row=excel_row,
                        column="OptionInt",
                    ),
                    delay_ms=_parse_int(
                        _get(actions_raw, vals, "Delay (ms)"),
                        issues=issues,
                        sheet="ACTION_CONDS",
                        table="ACTIONS",
                        excel_row=excel_row,
                        column="Delay (ms)",
                    ),
                    custom_function=_cell_str(_get(actions_raw, vals, "CustomFunction")),
                    target_card_game=_cell_str(_get(actions_raw, vals, "TargetCardGame")),
                )
            )

        # 5. SPRITES
        sprites_raw = _extract_stacked_table(
            wb["SPRITES"],
            "SPRITES",
            "SPRITES",
            "SPRITE_ID",
            ("N", "SPRITE_ID", "PATH", "ATLAS"),
        )
        for pos, (excel_row, vals) in enumerate(sprites_raw.rows):
            idx = _parse_int(
                _get(sprites_raw, vals, "N"),
                issues=issues,
                sheet="SPRITES",
                table="SPRITES",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.sprites.append(
                Sprite(
                    index=idx,
                    sprite_id=_cell_str(_get(sprites_raw, vals, "SPRITE_ID")),
                    path=_cell_str(_get(sprites_raw, vals, "PATH")),
                    atlas=_cell_str(_get(sprites_raw, vals, "ATLAS")),
                )
            )

        # 6. SOUNDS
        sounds_raw = _extract_stacked_table(
            wb["SOUNDS"],
            "SOUNDS",
            "SOUNDS",
            "SOUND_ID",
            ("N", "SOUND_ID", "Effect", "PATH"),
        )
        for pos, (excel_row, vals) in enumerate(sounds_raw.rows):
            idx = _parse_int(
                _get(sounds_raw, vals, "N"),
                issues=issues,
                sheet="SOUNDS",
                table="SOUNDS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.sounds.append(
                Sound(
                    index=idx,
                    sound_id=_cell_str(_get(sounds_raw, vals, "SOUND_ID")),
                    effect=_cell_str(_get(sounds_raw, vals, "Effect")),
                    path=_cell_str(_get(sounds_raw, vals, "PATH")),
                )
            )

        # 7. DIALOGS (2 stacked tables)
        ws_dialogs = wb["DIALOGS"]
        dialogs_raw = _extract_stacked_table(
            ws_dialogs,
            "DIALOGS",
            "DIALOGS",
            "DIALOG_ID",
            ("N", "DIALOG_ID", "Talkers", "Options"),
        )
        for pos, (excel_row, vals) in enumerate(dialogs_raw.rows):
            idx = _parse_int(
                _get(dialogs_raw, vals, "N"),
                issues=issues,
                sheet="DIALOGS",
                table="DIALOGS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.dialogs.append(
                Dialog(
                    index=idx,
                    dialog_id=_cell_str(_get(dialogs_raw, vals, "DIALOG_ID")),
                    talker_item_ids=_split_csv_tokens(_get(dialogs_raw, vals, "Talkers")),
                    option_ids=_split_csv_tokens(_get(dialogs_raw, vals, "Options")),
                )
            )

        dialog_opts_raw = _extract_stacked_table(
            ws_dialogs,
            "DIALOGS",
            "DIALOG_OPTIONS",
            "DIALOG_OPTION_ID",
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
        )
        for pos, (excel_row, vals) in enumerate(dialog_opts_raw.rows):
            idx = _parse_int(
                _get(dialog_opts_raw, vals, "N"),
                issues=issues,
                sheet="DIALOGS",
                table="DIALOG_OPTIONS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.dialog_options.append(
                DialogOption(
                    index=idx,
                    option_id=_cell_str(_get(dialog_opts_raw, vals, "DIALOG_OPTION_ID")),
                    needed_events=[
                        EventRef.parse(tok)
                        for tok in _split_csv_tokens(_get(dialog_opts_raw, vals, "NeededEvents"))
                    ],
                    needed_moment_of_day=_cell_str(
                        _get(dialog_opts_raw, vals, "NeededMomentOfDay")
                    ),
                    actions_triggered=_split_csv_tokens(
                        _get(dialog_opts_raw, vals, "ActionsTriggered")
                    ),
                    dialog_triggered=_cell_str(_get(dialog_opts_raw, vals, "DialogTriggered")),
                    is_randomized=_parse_bool(
                        _get(dialog_opts_raw, vals, "IsRandomized"),
                        issues=issues,
                        sheet="DIALOGS",
                        table="DIALOG_OPTIONS",
                        excel_row=excel_row,
                        column="IsRandomized",
                    ),
                    phrase_ids=_split_csv_tokens(_get(dialog_opts_raw, vals, "Phrases")),
                )
            )

        # 8. DECISIONS (2 stacked tables)
        ws_decisions = wb["DECISIONS"]
        decisions_raw = _extract_stacked_table(
            ws_decisions,
            "DECISIONS",
            "DECISIONS",
            "DECISION_ID",
            ("N", "DECISION_ID", "OPTIONS"),
        )
        for pos, (excel_row, vals) in enumerate(decisions_raw.rows):
            idx = _parse_int(
                _get(decisions_raw, vals, "N"),
                issues=issues,
                sheet="DECISIONS",
                table="DECISIONS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.decisions.append(
                Decision(
                    index=idx,
                    decision_id=_cell_str(_get(decisions_raw, vals, "DECISION_ID")),
                    option_ids=_split_csv_tokens(_get(decisions_raw, vals, "OPTIONS")),
                )
            )

        decision_opts_raw = _extract_stacked_table(
            ws_decisions,
            "DECISIONS",
            "DECISION_OPTIONS",
            "DECISION_OPTION_ID",
            ("N", "DECISION_OPTION_ID", "Phrase", "ActionsTriggered"),
        )
        for pos, (excel_row, vals) in enumerate(decision_opts_raw.rows):
            idx = _parse_int(
                _get(decision_opts_raw, vals, "N"),
                issues=issues,
                sheet="DECISIONS",
                table="DECISION_OPTIONS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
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

        # 9. NAMES
        names_raw = _extract_stacked_table(
            wb["NAMES"],
            "NAMES",
            "NAMES",
            "NAME_ID",
            ("N", "NAME_ID", "Name_English", "Name_Spanish"),
        )
        for pos, (excel_row, vals) in enumerate(names_raw.rows):
            idx = _parse_int(
                _get(names_raw, vals, "N"),
                issues=issues,
                sheet="NAMES",
                table="NAMES",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.names.append(
                LocalizedName(
                    index=idx,
                    name_id=_cell_str(_get(names_raw, vals, "NAME_ID")),
                    name_english=_cell_text_preserve(_get(names_raw, vals, "Name_English")),
                    name_spanish=_cell_text_preserve(_get(names_raw, vals, "Name_Spanish")),
                )
            )

        # 10. PHRASES
        phrases_raw = _extract_stacked_table(
            wb["PHRASES"],
            "PHRASES",
            "PHRASES",
            "PHRASE_ID",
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
        )
        for pos, (excel_row, vals) in enumerate(phrases_raw.rows):
            idx = _parse_int(
                _get(phrases_raw, vals, "N"),
                issues=issues,
                sheet="PHRASES",
                table="PHRASES",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            talker_idx = _parse_int(
                _get(phrases_raw, vals, "TalkerIndex"),
                issues=issues,
                sheet="PHRASES",
                table="PHRASES",
                excel_row=excel_row,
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
                    text_english=_cell_text_preserve(_get(phrases_raw, vals, "Text_English")),
                    text_spanish=_cell_text_preserve(_get(phrases_raw, vals, "Text_Spanish")),
                )
            )

        # 11. ROOMS (N starts at -1 for ROOM_NONE)
        rooms_raw = _extract_stacked_table(
            wb["ROOMS"],
            "ROOMS",
            "ROOMS",
            "ROOM_ID",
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
        )
        for pos, (excel_row, vals) in enumerate(rooms_raw.rows):
            idx = _parse_int(
                _get(rooms_raw, vals, "N"),
                issues=issues,
                sheet="ROOMS",
                table="ROOMS",
                excel_row=excel_row,
                column="N",
                default=pos - 1,
                allow_none_as_uncached=True,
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
                    on_entry_conditions=_split_csv_tokens(
                        _get(rooms_raw, vals, "OnEntryConditions")
                    ),
                    on_exit_conditions=_split_csv_tokens(_get(rooms_raw, vals, "OnExitConditions")),
                )
            )

        # 12. TYPES (8 stacked catalogs in columns A..C; ignores auxiliary D..E NullableBool table)
        ws_types = wb["TYPES"]
        db.character_types = _parse_catalog(
            _extract_stacked_table(
                ws_types,
                "TYPES",
                "CHARACTER_TYPES",
                "CHARACTER_TYPE_ID",
                ("N", "CHARACTER_TYPE_ID"),
                max_col_override=2,
            ),
            "CHARACTER_TYPE_ID",
            issues,
        )
        db.item_use_animations = _parse_catalog(
            _extract_stacked_table(
                ws_types,
                "TYPES",
                "ITEM_USE_ANIMATIONS",
                "ANIMATION_ID",
                ("N", "ANIMATION_ID"),
                max_col_override=2,
            ),
            "ANIMATION_ID",
            issues,
        )
        db.interactions = _parse_catalog(
            _extract_stacked_table(
                ws_types,
                "TYPES",
                "INTERACTIONS",
                "INTERACTION_ID",
                ("N", "INTERACTION_ID"),
                max_col_override=2,
            ),
            "INTERACTION_ID",
            issues,
        )
        db.action_types = _parse_catalog(
            _extract_stacked_table(
                ws_types,
                "TYPES",
                "ACTION_TYPES",
                "ACTION_TYPE_ID",
                ("N", "ACTION_TYPE_ID"),
                max_col_override=2,
            ),
            "ACTION_TYPE_ID",
            issues,
        )
        db.animation_triggers = _parse_catalog(
            _extract_stacked_table(
                ws_types,
                "TYPES",
                "ANIMATION_TRIGGERS",
                "ANIMATION_TRIGGER_ID",
                ("N", "ANIMATION_TRIGGER_ID"),
                max_col_override=3,
            ),
            "ANIMATION_TRIGGER_ID",
            issues,
            comment_column="Comment",
        )
        db.item_family_types = _parse_catalog(
            _extract_stacked_table(
                ws_types,
                "TYPES",
                "ITEM_FAMILY_TYPES",
                "ITEM_FAMILY_TYPE_ID",
                ("N", "ITEM_FAMILY_TYPE_ID"),
                max_col_override=2,
            ),
            "ITEM_FAMILY_TYPE_ID",
            issues,
        )
        db.moment_types = _parse_catalog(
            _extract_stacked_table(
                ws_types,
                "TYPES",
                "MOMENT_TYPES",
                "MOMENT_TYPE_ID",
                ("N", "MOMENT_TYPE_ID"),
                max_col_override=2,
            ),
            "MOMENT_TYPE_ID",
            issues,
        )
        db.custom_functions = _parse_catalog(
            _extract_stacked_table(
                ws_types,
                "TYPES",
                "CUSTOM_FUNCTIONS",
                "CUSTOM_FUNCTION_ID",
                ("N", "CUSTOM_FUNCTION_ID"),
                max_col_override=2,
            ),
            "CUSTOM_FUNCTION_ID",
            issues,
        )

        # 13. EVENTS (Events, MementoParent [Children derived], Memento; EventsCombi derived)
        ws_events = wb["EVENTS"]
        events_raw = _extract_stacked_table(
            ws_events,
            "EVENTS",
            "EVENTS",
            "EVENT_ID",
            ("N", "EVENT_ID"),
        )
        for pos, (excel_row, vals) in enumerate(events_raw.rows):
            idx = _parse_int(
                _get(events_raw, vals, "N"),
                issues=issues,
                sheet="EVENTS",
                table="EVENTS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.events.append(
                Event(index=idx, event_id=_cell_str(_get(events_raw, vals, "EVENT_ID")))
            )

        memento_parents_raw = _extract_stacked_table(
            ws_events,
            "EVENTS",
            "MEMENTO_PARENTS",
            "MEMENTO_PARENT_ID",
            ("N", "MEMENTO_PARENT_ID", "Name", "Sprite", "AssocItem", "AssocChar"),
        )
        for pos, (excel_row, vals) in enumerate(memento_parents_raw.rows):
            idx = _parse_int(
                _get(memento_parents_raw, vals, "N"),
                issues=issues,
                sheet="EVENTS",
                table="MEMENTO_PARENTS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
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

        mementos_raw = _extract_stacked_table(
            ws_events,
            "EVENTS",
            "MEMENTOS",
            "MEMENTO_ID",
            ("N", "MEMENTO_ID", "Parent", "Phrase", "Final"),
        )
        for pos, (excel_row, vals) in enumerate(mementos_raw.rows):
            idx = _parse_int(
                _get(mementos_raw, vals, "N"),
                issues=issues,
                sheet="EVENTS",
                table="MEMENTOS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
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
                        sheet="EVENTS",
                        table="MEMENTOS",
                        excel_row=excel_row,
                        column="Final",
                    ),
                )
            )

        # 14. PREFABS
        prefabs_raw = _extract_stacked_table(
            wb["PREFABS"],
            "PREFABS",
            "PREFABS",
            "DETAIL_ID",
            ("N", "DETAIL_ID", "PREFAB_ADDRESSABLE"),
        )
        for pos, (excel_row, vals) in enumerate(prefabs_raw.rows):
            idx = _parse_int(
                _get(prefabs_raw, vals, "N"),
                issues=issues,
                sheet="PREFABS",
                table="PREFABS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.prefabs.append(
                Prefab(
                    index=idx,
                    detail_id=_cell_str(_get(prefabs_raw, vals, "DETAIL_ID")),
                    prefab_addressable=_cell_str(_get(prefabs_raw, vals, "PREFAB_ADDRESSABLE")),
                )
            )

        # 15. ANIMATIONS (2 stacked tables)
        ws_anims = wb["ANIMATIONS"]
        anims_raw = _extract_stacked_table(
            ws_anims,
            "ANIMATIONS",
            "ANIMATIONS",
            "ANIMATION_ID",
            ("N", "ANIMATION_ID", "CAUSES_GAME_ANIM_MODE"),
        )
        for pos, (excel_row, vals) in enumerate(anims_raw.rows):
            idx = _parse_int(
                _get(anims_raw, vals, "N"),
                issues=issues,
                sheet="ANIMATIONS",
                table="ANIMATIONS",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.animations.append(
                Animation(
                    index=idx,
                    animation_id=_cell_str(_get(anims_raw, vals, "ANIMATION_ID")),
                    causes_game_anim_mode=_parse_bool(
                        _get(anims_raw, vals, "CAUSES_GAME_ANIM_MODE"),
                        issues=issues,
                        sheet="ANIMATIONS",
                        table="ANIMATIONS",
                        excel_row=excel_row,
                        column="CAUSES_GAME_ANIM_MODE",
                    ),
                )
            )

        card_games_raw = _extract_stacked_table(
            ws_anims,
            "ANIMATIONS",
            "CARD_GAMES",
            "CARD_GAME_ID",
            ("N", "CARD_GAME_ID", "Useless_"),
        )
        for pos, (excel_row, vals) in enumerate(card_games_raw.rows):
            idx = _parse_int(
                _get(card_games_raw, vals, "N"),
                issues=issues,
                sheet="ANIMATIONS",
                table="CARD_GAMES",
                excel_row=excel_row,
                column="N",
                default=pos,
                allow_none_as_uncached=True,
            )
            db.card_games.append(
                CardGame(
                    index=idx,
                    card_game_id=_cell_str(_get(card_games_raw, vals, "CARD_GAME_ID")),
                    useless=_parse_bool(
                        _get(card_games_raw, vals, "Useless_"),
                        issues=issues,
                        sheet="ANIMATIONS",
                        table="CARD_GAMES",
                        excel_row=excel_row,
                        column="Useless_",
                    ),
                )
            )

        # Populate any uncached derived VARMAP array formulas from loaded counts
        if uncached_varmap_arrays:
            derived_sizes = db.compute_varmap_derived_array_sizes()
            for entry in db.varmap:
                if entry.enum_id in uncached_varmap_arrays:
                    entry.array_size = derived_sizes[entry.enum_id]

    finally:
        wb.close()

    parse_errors = [i for i in issues if i.severity == ValidationSeverity.ERROR]
    if strict and parse_errors:
        raise TableParseError(
            f"Workbook '{path.name}' failed strict parsing with {len(parse_errors)} error(s).",
            issues=parse_errors,
        )

    return ExcelReadResult(database=db, parse_issues=issues)
