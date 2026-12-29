"""Pure-Python schema introspection and typed CRUD operations over GameDatabase tables."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import EventRef
from fifth_room_tooling.services.reference_graph_service import (
    ReferenceUsage,
    find_references_to,
    is_sentinel_id,
)
from fifth_room_tooling.services.reference_service import (
    filter_catalog_options,
    find_row_index_by_id,
    get_column_options,
    get_column_rule,
    get_list_column_options,
    get_row_id,
    is_cell_value_valid,
    resolve_cell_references,
)
from fifth_room_tooling.services.table_schema_service import (
    ALL_TABLE_KEYS,
    TABLE_SPECS,
    TABLE_SPECS_BY_KEY,
    ColumnSpec,
    TableSpec,
    get_table_rows,
)


class TableCrudError(ValueError):
    """Raised when a table schema or row CRUD request is invalid."""


def resolve_table_spec(table_key: str, *, require_editable: bool = False) -> TableSpec:
    """Resolve a table key (case-insensitive) to its TableSpec or raise TableCrudError."""
    normalized = table_key.strip().upper()
    spec = TABLE_SPECS_BY_KEY.get(normalized)
    if spec is None:
        valid = ", ".join(ALL_TABLE_KEYS)
        raise TableCrudError(f"Unknown table '{table_key}'. Valid tables: {valid}")
    if require_editable and (
        not spec.editable or spec.table_attr is None or spec.default_row_factory is None
    ):
        raise TableCrudError(
            f"Table '{spec.key}' is read-only / derived and cannot be modified directly."
        )
    return spec


def _resolve_column_spec(
    columns: Sequence[ColumnSpec],
    table_key: str,
    column_name: str,
) -> ColumnSpec:
    exact = {col.header: col for col in columns}
    if column_name in exact:
        return exact[column_name]
    lowered = {col.header.casefold(): col for col in columns}
    match = lowered.get(column_name.strip().casefold())
    if match is not None:
        return match
    valid = ", ".join(col.header for col in columns)
    raise TableCrudError(
        f"Unknown column '{column_name}' in table '{table_key}'. Valid columns: {valid}"
    )


def list_tables_summary(db: GameDatabase) -> list[dict[str, Any]]:
    """Return metadata and current row counts for all 30 Fifth Room tables."""
    summaries: list[dict[str, Any]] = []
    for spec in TABLE_SPECS:
        cols = spec.columns_factory(db)
        rows = get_table_rows(db, spec)
        id_column = cols[1].header if len(cols) > 1 else cols[0].header
        summaries.append(
            {
                "table": spec.key,
                "group": spec.group,
                "editable": spec.editable,
                "row_count": len(rows),
                "id_column": id_column,
                "column_count": len(cols),
                "description": spec.description,
            }
        )
    return summaries


def describe_table_schema(
    db: GameDatabase,
    table_key: str,
    *,
    include_allowed_values: bool = False,
    max_allowed_values: int = 100,
) -> dict[str, Any]:
    """Describe all columns, types, FK targets, enums, and default template for `table_key`."""
    spec = resolve_table_spec(table_key)
    columns = spec.columns_factory(db)
    rows = get_table_rows(db, spec)
    default_row = (
        spec.default_row_factory(db) if spec.default_row_factory is not None else None
    )

    col_entries: list[dict[str, Any]] = []
    default_template: dict[str, str] = {}

    for col in columns:
        rule = get_column_rule(db, spec.key, col.header)
        default_val: str | None = None
        if default_row is not None and col.editable:
            default_val = col.getter(db, default_row)
            default_template[col.header] = default_val

        entry: dict[str, Any] = {
            "name": col.header,
            "editable": col.editable,
            "value_kind": col.value_kind,
            "is_numeric": col.is_numeric,
            "is_list": bool(
                (rule is not None and rule.is_list)
                or col.value_kind in ("list", "event_ref_list")
            ),
            "tooltip": col.tooltip,
            "target_table": rule.target_table if rule is not None else None,
            "is_event_ref": bool(rule is not None and rule.is_event_ref),
            "enum_options": (
                list(rule.enum_options)
                if (rule is not None and rule.enum_options is not None)
                else None
            ),
            "default_value": default_val,
        }

        if include_allowed_values and col.editable:
            opts = get_column_options(db, spec.key, col.header)
            if opts is None:
                opts = get_list_column_options(db, spec.key, col.header)
            if opts is not None:
                capped = opts[: max(1, max_allowed_values)]
                entry["allowed_values"] = capped
                entry["allowed_values_total"] = len(opts)
                entry["allowed_values_truncated"] = len(opts) > len(capped)

        col_entries.append(entry)

    return {
        "table": spec.key,
        "group": spec.group,
        "editable": spec.editable,
        "row_count": len(rows),
        "id_column": columns[1].header if len(columns) > 1 else columns[0].header,
        "description": spec.description,
        "columns": col_entries,
        "default_row_template": default_template,
    }


def get_allowed_values_for_column(
    db: GameDatabase,
    table_key: str,
    column_name: str,
    *,
    query: str = "",
    limit: int = 200,
) -> dict[str, Any]:
    """Return allowed catalog or enum values for `(table_key, column_name)` with optional filter."""
    spec = resolve_table_spec(table_key)
    columns = spec.columns_factory(db)
    col = _resolve_column_spec(columns, spec.key, column_name)
    rule = get_column_rule(db, spec.key, col.header)

    options = get_column_options(db, spec.key, col.header)
    is_list = False
    if options is None:
        options = get_list_column_options(db, spec.key, col.header)
        is_list = options is not None

    if options is None:
        return {
            "table": spec.key,
            "column": col.header,
            "restricted": False,
            "is_list": col.value_kind in ("list", "event_ref_list"),
            "value_kind": col.value_kind,
            "target_table": None,
            "is_event_ref": False,
            "total_matches": 0,
            "truncated": False,
            "values": [],
            "note": (
                "This column accepts free-form values matching its value_kind "
                f"({col.value_kind})."
            ),
        }

    filtered = filter_catalog_options(options, query)
    safe_limit = max(1, min(limit, 1000))
    sliced = filtered[:safe_limit]
    return {
        "table": spec.key,
        "column": col.header,
        "restricted": True,
        "is_list": is_list,
        "value_kind": col.value_kind,
        "target_table": rule.target_table if rule is not None else None,
        "is_event_ref": bool(rule is not None and rule.is_event_ref),
        "total_matches": len(filtered),
        "truncated": len(filtered) > len(sliced),
        "values": sliced,
    }


def serialize_row(
    db: GameDatabase,
    spec: TableSpec,
    columns: Sequence[ColumnSpec],
    row_obj: Any,
    row_index: int,
) -> dict[str, Any]:
    """Serialize a domain row into a JSON-friendly dictionary with index and primary ID."""
    return {
        "row_index": row_index,
        "row_id": get_row_id(db, spec.key, row_index),
        "values": {col.header: col.getter(db, row_obj) for col in columns},
    }


def query_table_rows(
    db: GameDatabase,
    table_key: str,
    *,
    search: str = "",
    filters: Mapping[str, str] | None = None,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, Any]:
    """Query, search, filter, and paginate rows from any Fifth Room table."""
    spec = resolve_table_spec(table_key)
    columns = spec.columns_factory(db)
    rows = get_table_rows(db, spec)

    resolved_filters: list[tuple[ColumnSpec, str]] = []
    if filters:
        for col_name, expected in filters.items():
            col = _resolve_column_spec(columns, spec.key, col_name)
            resolved_filters.append((col, str(expected).strip().casefold()))

    search_needle = search.strip().casefold()
    matched: list[dict[str, Any]] = []

    for row_index, row_obj in enumerate(rows):
        if resolved_filters:
            skip = False
            for col, expected_cf in resolved_filters:
                actual_cf = col.getter(db, row_obj).strip().casefold()
                if actual_cf != expected_cf:
                    skip = True
                    break
            if skip:
                continue

        if search_needle and not any(
            search_needle in col.getter(db, row_obj).casefold() for col in columns
        ):
            continue

        matched.append(serialize_row(db, spec, columns, row_obj, row_index))

    safe_offset = max(0, offset)
    safe_limit = max(1, min(limit, 200))
    page = matched[safe_offset : safe_offset + safe_limit]

    return {
        "table": spec.key,
        "editable": spec.editable,
        "total_rows": len(rows),
        "matched_rows": len(matched),
        "offset": safe_offset,
        "limit": safe_limit,
        "has_more": (safe_offset + len(page)) < len(matched),
        "rows": page,
    }


def resolve_row_position(
    db: GameDatabase,
    table_key: str,
    *,
    row_id: str | None = None,
    row_index: int | None = None,
) -> int:
    """Resolve a target row position from `row_id` and/or `row_index`."""
    spec = resolve_table_spec(table_key)
    rows = get_table_rows(db, spec)

    if row_id is None and row_index is None:
        raise TableCrudError(
            f"Provide either 'row_id' or 'row_index' to identify a row in '{spec.key}'."
        )

    pos_from_id: int | None = None
    if row_id is not None:
        cleaned_id = row_id.strip()
        if not cleaned_id:
            raise TableCrudError("'row_id' must not be empty.")
        pos_from_id = find_row_index_by_id(db, spec.key, cleaned_id)
        if pos_from_id is None:
            raise TableCrudError(f"Row with ID '{cleaned_id}' not found in table '{spec.key}'.")

    if row_index is not None:
        if row_index < 0 or row_index >= len(rows):
            raise TableCrudError(
                f"Row index {row_index} out of range for table '{spec.key}' (0..{len(rows) - 1})."
            )
        if pos_from_id is not None and pos_from_id != row_index:
            raise TableCrudError(
                f"Conflicting row identifiers in '{spec.key}': "
                f"row_id '{row_id}' is at index {pos_from_id}, not {row_index}."
            )
        return row_index

    assert pos_from_id is not None
    return pos_from_id


def get_table_row(
    db: GameDatabase,
    table_key: str,
    *,
    row_id: str | None = None,
    row_index: int | None = None,
) -> dict[str, Any]:
    """Return a single serialized row along with its resolved outgoing FK references."""
    spec = resolve_table_spec(table_key)
    columns = spec.columns_factory(db)
    rows = get_table_rows(db, spec)
    pos = resolve_row_position(db, spec.key, row_id=row_id, row_index=row_index)
    row_obj = rows[pos]
    payload = serialize_row(db, spec, columns, row_obj, pos)

    outgoing_refs: dict[str, list[dict[str, Any]]] = {}
    for col in columns:
        cell_val = payload["values"][col.header]
        targets = resolve_cell_references(db, spec.key, col.header, cell_val)
        if targets:
            outgoing_refs[col.header] = [
                {
                    "target_table": t.target_table,
                    "lookup_id": t.lookup_id,
                    "display_value": t.display_value,
                    "exists": t.exists,
                    "target_row_index": t.row_index,
                }
                for t in targets
            ]

    payload["table"] = spec.key
    payload["outgoing_references"] = outgoing_refs
    return payload


def _coerce_input_to_cell_str(col: ColumnSpec, raw_value: Any) -> str:
    if isinstance(raw_value, bool):
        if col.value_kind == "yn_bool":
            return "Y" if raw_value else "N"
        return "TRUE" if raw_value else "FALSE"
    if raw_value is None:
        if col.value_kind == "nullable_bool":
            return "NONE"
        return ""
    if isinstance(raw_value, (list, tuple)):
        return ", ".join(str(item).strip() for item in raw_value if str(item).strip())
    return str(raw_value)


def _validate_cell_against_catalog(
    db: GameDatabase,
    table_key: str,
    col: ColumnSpec,
    str_value: str,
) -> None:
    if is_cell_value_valid(db, table_key, col.header, str_value):
        return

    rule = get_column_rule(db, table_key, col.header)
    if rule is None:
        return

    if rule.enum_options is not None:
        allowed = ", ".join(rule.enum_options)
        raise TableCrudError(
            f"Invalid value {str_value!r} for {table_key}.{col.header}. Allowed values: {allowed}."
        )

    if rule.target_table is not None:
        opts = get_list_column_options(db, table_key, col.header) if rule.is_list else (
            get_column_options(db, table_key, col.header)
        )
        sample = ", ".join((opts or [])[:10])
        if rule.is_list:
            tokens = [tok.strip() for tok in str_value.split(rule.list_separator) if tok.strip()]
            valid_set = set(opts or [])
            bad_tokens = []
            for tok in tokens:
                check_tok = EventRef.parse(tok).format() if rule.is_event_ref else tok
                if check_tok not in valid_set:
                    bad_tokens.append(tok)
            raise TableCrudError(
                f"Invalid reference(s) {bad_tokens} in list column {table_key}.{col.header} "
                f"(target table: {rule.target_table}). Sample valid IDs: {sample}. "
                f"Use get_column_allowed_values(table='{table_key}', column='{col.header}') "
                "to inspect valid options."
            )
        raise TableCrudError(
            f"Invalid reference {str_value!r} for {table_key}.{col.header} "
            f"(target table: {rule.target_table}). Sample valid IDs: {sample}. "
            f"Use get_column_allowed_values(table='{table_key}', column='{col.header}') "
            "to inspect valid options."
        )


def apply_values_to_row(
    db: GameDatabase,
    table_key: str,
    row_obj: Any,
    values: Mapping[str, Any],
    *,
    validate_catalog: bool = True,
) -> Any:
    """Return a validated, updated copy of `row_obj` with `values` applied atomically."""
    spec = resolve_table_spec(table_key, require_editable=True)
    columns = spec.columns_factory(db)
    if not values:
        raise TableCrudError("Provide at least one column value in 'values'.")

    candidate = deepcopy(row_obj)
    for col_name, raw_val in values.items():
        col = _resolve_column_spec(columns, spec.key, col_name)
        if not col.editable or col.setter is None:
            raise TableCrudError(
                f"Column '{col.header}' in table '{spec.key}' is read-only and cannot be edited."
            )
        cell_str = _coerce_input_to_cell_str(col, raw_val)
        if validate_catalog:
            _validate_cell_against_catalog(db, spec.key, col, cell_str)
        try:
            col.setter(candidate, cell_str)
        except ValueError as exc:
            raise TableCrudError(
                f"Invalid value for {spec.key}.{col.header}: {exc}"
            ) from exc

    return candidate


def build_row_from_values(
    db: GameDatabase,
    table_key: str,
    values: Mapping[str, Any],
    *,
    validate_catalog: bool = True,
) -> Any:
    """Construct a new validated domain row for `table_key` starting from its default factory."""
    spec = resolve_table_spec(table_key, require_editable=True)
    assert spec.default_row_factory is not None
    default_row = spec.default_row_factory(db)
    if not values:
        return default_row
    return apply_values_to_row(
        db,
        spec.key,
        default_row,
        values,
        validate_catalog=validate_catalog,
    )


def find_deletion_blockers(
    db: GameDatabase,
    table_key: str,
    positions: Sequence[int],
) -> tuple[list[str], dict[str, list[ReferenceUsage]]]:
    """Identify sentinel IDs and incoming cross-table references for candidate deletions."""
    spec = resolve_table_spec(table_key, require_editable=True)
    sentinels: list[str] = []
    incoming: dict[str, list[ReferenceUsage]] = {}

    for pos in sorted(set(positions)):
        rid = get_row_id(db, spec.key, pos)
        if not rid:
            continue
        if is_sentinel_id(rid) or rid in ("LAST_VARMAP_VAL", "LAST_SERVICE"):
            sentinels.append(rid)
        usages = find_references_to(db, spec.key, rid)
        if usages:
            incoming[rid] = usages

    return sentinels, incoming
