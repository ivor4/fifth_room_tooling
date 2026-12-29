"""Qt QUndoCommand implementations for atomic cell edits and row mutations."""

from collections.abc import Callable, Sequence
from copy import deepcopy
from typing import Any

from PySide6.QtGui import QUndoCommand

from fifth_room_tooling.domain.models import GameDatabase, Sound
from fifth_room_tooling.services.database_service import (
    compute_insert_position,
    delete_rows_at,
    insert_rows_at,
    restore_deleted_rows,
)
from fifth_room_tooling.services.dialog_option_service import (
    DialogOptionEditPayload,
    DialogOptionUndoSnapshot,
    apply_dialog_option_edit,
    revert_dialog_option_edit,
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


class UpdateRowSnapshotCommand(QUndoCommand):
    """Undoable atomic replacement of a single row (e.g. multi-field update via MCP)."""

    def __init__(
        self,
        db: GameDatabase,
        table_key: str,
        table_attr: str,
        position: int,
        before_row: Any,
        after_row: Any,
        on_after_change: Callable[[str, list[int]], None],
        *,
        description: str | None = None,
    ) -> None:
        super().__init__(description or f"Modificar fila {position} en {table_key}")
        self._db = db
        self._table_key = table_key
        self._table_attr = table_attr
        self._position = position
        self._before_row = deepcopy(before_row)
        self._after_row = deepcopy(after_row)
        self._on_after_change = on_after_change

    def redo(self) -> None:
        rows: list[Any] = getattr(self._db, self._table_attr)
        if 0 <= self._position < len(rows):
            rows[self._position] = deepcopy(self._after_row)
        self._db.recalculate_derived_values()
        self._on_after_change(self._table_key, [self._position])

    def undo(self) -> None:
        rows: list[Any] = getattr(self._db, self._table_attr)
        if 0 <= self._position < len(rows):
            rows[self._position] = deepcopy(self._before_row)
        self._db.recalculate_derived_values()
        self._on_after_change(self._table_key, [self._position])


class CreateAssociatedSoundCommand(QUndoCommand):
    """Undoable creation of a Sound row linked to an existing Phrase."""

    def __init__(
        self,
        db: GameDatabase,
        phrase_row_index: int,
        new_sound: Sound,
        on_after_change: Callable[[Sequence[str], str, list[int]], None],
    ) -> None:
        super().__init__(f"Crear sonido asociado {new_sound.sound_id}")
        self._db = db
        self._phrase_row_index = phrase_row_index
        self._new_sound = deepcopy(new_sound)
        self._old_sound_id: str = ""
        self._inserted_sound_pos: int | None = None
        self._on_after_change = on_after_change

    def redo(self) -> None:
        pos = compute_insert_position(self._db, "sounds", None, before_last_sentinel=True)
        self._inserted_sound_pos = pos
        self._db.sounds.insert(pos, deepcopy(self._new_sound))
        if 0 <= self._phrase_row_index < len(self._db.phrases):
            phrase = self._db.phrases[self._phrase_row_index]
            self._old_sound_id = phrase.sound_id
            phrase.sound_id = self._new_sound.sound_id
        self._db.recalculate_derived_values()
        self._on_after_change(("SOUNDS", "PHRASES"), "PHRASES", [self._phrase_row_index])

    def undo(self) -> None:
        if 0 <= self._phrase_row_index < len(self._db.phrases):
            self._db.phrases[self._phrase_row_index].sound_id = self._old_sound_id
        if self._inserted_sound_pos is not None and 0 <= self._inserted_sound_pos < len(
            self._db.sounds
        ):
            del self._db.sounds[self._inserted_sound_pos]
        self._db.recalculate_derived_values()
        self._on_after_change(("SOUNDS", "PHRASES"), "PHRASES", [self._phrase_row_index])


class ApplyDialogOptionEditCommand(QUndoCommand):
    """Undoable atomic commit of DialogOptionEditorDialog changes across tables."""

    def __init__(
        self,
        db: GameDatabase,
        option_id: str,
        payload: DialogOptionEditPayload,
        on_after_change: Callable[[Sequence[str], str, list[int]], None],
    ) -> None:
        super().__init__(f"Editar diálogo {option_id}")
        self._db = db
        self._payload = deepcopy(payload)
        self._snapshot: DialogOptionUndoSnapshot | None = None
        self._on_after_change = on_after_change

    def redo(self) -> None:
        self._snapshot = apply_dialog_option_edit(self._db, self._payload)
        affected: list[str] = ["DIALOG_OPTIONS"]
        if self._payload.new_phrases or self._payload.updated_phrases:
            affected.append("PHRASES")
        if self._payload.new_sounds:
            affected.append("SOUNDS")
        self._on_after_change(affected, "DIALOG_OPTIONS", [self._payload.option_row_index])

    def undo(self) -> None:
        if self._snapshot is None:
            return
        revert_dialog_option_edit(self._db, self._snapshot)
        affected: list[str] = ["DIALOG_OPTIONS"]
        if self._snapshot.inserted_phrase_count > 0 or self._snapshot.previous_phrases:
            affected.append("PHRASES")
        if self._snapshot.inserted_sound_count > 0:
            affected.append("SOUNDS")
        self._on_after_change(affected, "DIALOG_OPTIONS", [self._snapshot.option_row_index])
