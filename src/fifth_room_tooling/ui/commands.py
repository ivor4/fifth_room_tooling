"""Qt QUndoCommand implementations for atomic cell edits and row mutations."""

from collections.abc import Callable, Sequence
from copy import deepcopy
from typing import Any

from PySide6.QtGui import QUndoCommand

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.services.database_service import (
    delete_rows_at,
    insert_rows_at,
    restore_deleted_rows,
)


class EditCellCommand(QUndoCommand):
    """Undoable single-cell mutation on a domain row."""

    def __init__(
        self,
        db: GameDatabase,
        table_key: str,
        column_header: str,
        row_obj: Any,
        setter: Callable[[Any, str], None],
        old_value: str,
        new_value: str,
        on_after_change: Callable[[], None],
    ) -> None:
        super().__init__(f"Editar {table_key}.{column_header}")
        self._db = db
        self._row_obj = row_obj
        self._setter = setter
        self._old_value = old_value
        self._new_value = new_value
        self._on_after_change = on_after_change

    def redo(self) -> None:
        self._setter(self._row_obj, self._new_value)
        self._db.recalculate_derived_values()
        self._on_after_change()

    def undo(self) -> None:
        self._setter(self._row_obj, self._old_value)
        self._db.recalculate_derived_values()
        self._on_after_change()


class InsertRowsCommand(QUndoCommand):
    """Undoable atomic insertion of one or more rows (used for Add and Paste)."""

    def __init__(
        self,
        db: GameDatabase,
        table_key: str,
        table_attr: str,
        position: int,
        rows_to_insert: Sequence[Any],
        on_after_change: Callable[[str, list[int]], None],
        *,
        description: str | None = None,
    ) -> None:
        count = len(rows_to_insert)
        label = description or f"Insertar {count} fila(s) en {table_key}"
        super().__init__(label)
        self._db = db
        self._table_key = table_key
        self._table_attr = table_attr
        self._position = position
        self._rows_snapshot = [deepcopy(r) for r in rows_to_insert]
        self._on_after_change = on_after_change

    def redo(self) -> None:
        insert_rows_at(self._db, self._table_attr, self._position, self._rows_snapshot)
        inserted_positions = list(range(self._position, self._position + len(self._rows_snapshot)))
        self._on_after_change(self._table_key, inserted_positions)

    def undo(self) -> None:
        positions = list(range(self._position, self._position + len(self._rows_snapshot)))
        delete_rows_at(self._db, self._table_attr, positions)
        self._on_after_change(self._table_key, [])


class DeleteRowsCommand(QUndoCommand):
    """Undoable atomic deletion of one or more rows."""

    def __init__(
        self,
        db: GameDatabase,
        table_key: str,
        table_attr: str,
        positions: Sequence[int],
        on_after_change: Callable[[str, list[int]], None],
    ) -> None:
        unique_positions = sorted(set(positions))
        super().__init__(f"Eliminar {len(unique_positions)} fila(s) en {table_key}")
        self._db = db
        self._table_key = table_key
        self._table_attr = table_attr
        self._positions = unique_positions
        self._removed_rows: list[tuple[int, Any]] = []
        self._on_after_change = on_after_change

    def redo(self) -> None:
        self._removed_rows, _report = delete_rows_at(self._db, self._table_attr, self._positions)
        self._on_after_change(self._table_key, [])

    def undo(self) -> None:
        restore_deleted_rows(self._db, self._table_attr, self._removed_rows)
        restored_positions = [pos for pos, _ in self._removed_rows]
        self._on_after_change(self._table_key, restored_positions)

