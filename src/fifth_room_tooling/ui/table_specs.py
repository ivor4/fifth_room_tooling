"""Re-export declarative table specifications from the pure services layer."""

from fifth_room_tooling.services.table_schema_service import (
    ALL_TABLE_KEYS,
    EDITABLE_TABLE_KEYS,
    TABLE_SPECS,
    TABLE_SPECS_BY_KEY,
    ColumnSpec,
    ColumnValueKind,
    TableSpec,
    get_table_rows,
)

__all__ = [
    "ALL_TABLE_KEYS",
    "ColumnSpec",
    "ColumnValueKind",
    "EDITABLE_TABLE_KEYS",
    "TABLE_SPECS",
    "TABLE_SPECS_BY_KEY",
    "TableSpec",
    "get_table_rows",
]
