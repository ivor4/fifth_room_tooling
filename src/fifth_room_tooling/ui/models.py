"""Qt QAbstractTableModel implementations for GameDatabase tables and validation issues."""

from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QUndoStack

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import ValidationIssue, ValidationSeverity
from fifth_room_tooling.services.reference_graph_service import ReferenceUsage
from fifth_room_tooling.services.reference_service import (
    ColumnReferenceRule,
    get_column_options,
    get_column_rule,
    get_list_column_options,
    get_list_column_target_table,
    get_table_ids,
    get_table_row_count,
    is_column_searchable,
    is_value_valid_for_rule,
)
from fifth_room_tooling.ui.commands import EditCellCommand
from fifth_room_tooling.ui.table_specs import ColumnSpec, TableSpec, get_table_rows
from fifth_room_tooling.ui.theme import DARK_THEME, ThemeTokens

_ModelIndex = QModelIndex | QPersistentModelIndex
_INVALID_INDEX = QModelIndex()

COLUMN_OPTIONS_ROLE: int = int(Qt.ItemDataRole.UserRole) + 10
COLUMN_SEARCHABLE_ROLE: int = int(Qt.ItemDataRole.UserRole) + 11
CELL_INVALID_ROLE: int = int(Qt.ItemDataRole.UserRole) + 12
COLUMN_HEADER_ROLE: int = int(Qt.ItemDataRole.UserRole) + 13
SORT_ROLE: int = int(Qt.ItemDataRole.UserRole) + 14
COLUMN_LIST_OPTIONS_ROLE: int = int(Qt.ItemDataRole.UserRole) + 15
COLUMN_LIST_TARGET_ROLE: int = int(Qt.ItemDataRole.UserRole) + 16


class DatabaseTableModel(QAbstractTableModel):
    """Editable Qt table model backed by one TableSpec of a GameDatabase."""

    database_mutated = Signal()
    edit_error = Signal(str)

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        theme_tokens: ThemeTokens = DARK_THEME,
    ) -> None:
        super().__init__(parent)
        self._database: GameDatabase | None = None
        self._spec: TableSpec | None = None
        self._columns: list[ColumnSpec] = []
        self._rows: list[Any] = []
        self._undo_stack: QUndoStack | None = None
        self._theme_tokens: ThemeTokens = theme_tokens
        self._col_rules: list[ColumnReferenceRule | None] = []
        self._valid_id_sets: dict[str, frozenset[str]] = {}
        self._target_table_lengths: dict[str, int] = {}
        self._column_options_cache: dict[int, list[str] | None] = {}
        self._list_options_cache: dict[int, list[str] | None] = {}
        self._invalid_fg_brush = QBrush(QColor(theme_tokens.invalid_cell_fg))
        self._invalid_bg_brush = QBrush(QColor(theme_tokens.invalid_cell_bg))
        self._readonly_fg_brush = QBrush(QColor(theme_tokens.readonly_cell_fg))
        self._readonly_bg_brush = QBrush(QColor(theme_tokens.readonly_cell_bg))

    def _rebuild_brushes(self) -> None:
        self._invalid_fg_brush = QBrush(QColor(self._theme_tokens.invalid_cell_fg))
        self._invalid_bg_brush = QBrush(QColor(self._theme_tokens.invalid_cell_bg))
        self._readonly_fg_brush = QBrush(QColor(self._theme_tokens.readonly_cell_fg))
        self._readonly_bg_brush = QBrush(QColor(self._theme_tokens.readonly_cell_bg))

    def set_theme_tokens(self, tokens: ThemeTokens) -> None:
        """Update semantic cell colors when switching visual themes."""
        self._theme_tokens = tokens
        self._rebuild_brushes()
        if self._rows and self._columns:
            top_left = self.index(0, 0)
            bottom_right = self.index(len(self._rows) - 1, len(self._columns) - 1)
            self.dataChanged.emit(
                top_left,
                bottom_right,
                [Qt.ItemDataRole.BackgroundRole, Qt.ItemDataRole.ForegroundRole],
            )

    @property
    def spec(self) -> TableSpec | None:
        """Return the currently bound TableSpec."""
        return self._spec

    @property
    def columns(self) -> list[ColumnSpec]:
        """Return the active list of ColumnSpec definitions."""
        return list(self._columns)

    def set_undo_stack(self, undo_stack: QUndoStack | None) -> None:
        """Attach a QUndoStack so cell edits become undoable/redoable."""
        self._undo_stack = undo_stack

    def column_header(self, col_idx: int) -> str | None:
        """Return the header name for a column index, or None if out of bounds."""
        if 0 <= col_idx < len(self._columns):
            return self._columns[col_idx].header
        return None

    def row_at(self, row_idx: int) -> Any | None:
        """Return the underlying domain row object at `row_idx`, or None."""
        if 0 <= row_idx < len(self._rows):
            return self._rows[row_idx]
        return None

    def invalidate_reference_cache(self, *, emit_signal: bool = True) -> None:
        """Clear cached catalog option lists and FK validation sets for this table."""
        self._valid_id_sets.clear()
        self._target_table_lengths.clear()
        self._column_options_cache.clear()
        self._list_options_cache.clear()
        if emit_signal and self._rows and self._columns:
            top_left = self.index(0, 0)
            bottom_right = self.index(len(self._rows) - 1, len(self._columns) - 1)
            self.dataChanged.emit(
                top_left,
                bottom_right,
                [
                    Qt.ItemDataRole.BackgroundRole,
                    Qt.ItemDataRole.ForegroundRole,
                    Qt.ItemDataRole.ToolTipRole,
                    CELL_INVALID_ROLE,
                ],
            )

    def _get_valid_ids(self, target_table: str) -> frozenset[str]:
        assert self._database is not None
        current_len = get_table_row_count(self._database, target_table)
        cached = self._valid_id_sets.get(target_table)
        if cached is not None and self._target_table_lengths.get(target_table) == current_len:
            return cached
        refreshed = frozenset(get_table_ids(self._database, target_table))
        self._valid_id_sets[target_table] = refreshed
        self._target_table_lengths[target_table] = current_len
        return refreshed

    def set_table(self, database: GameDatabase | None, spec: TableSpec | None) -> None:
        """Bind a new GameDatabase and TableSpec to this model."""
        self.beginResetModel()
        self._database = database
        self._spec = spec
        self._valid_id_sets.clear()
        self._target_table_lengths.clear()
        self._column_options_cache.clear()
        self._list_options_cache.clear()
        if database is not None and spec is not None:
            self._columns = spec.columns_factory(database)
            self._rows = get_table_rows(database, spec)
            self._col_rules = [
                get_column_rule(database, spec.key, col.header) for col in self._columns
            ]
        else:
            self._columns = []
            self._rows = []
            self._col_rules = []
        self.endResetModel()

    def refresh(self) -> None:
        """Reload rows and derived columns after an external mutation."""
        self.set_table(self._database, self._spec)

    def rowCount(self, parent: _ModelIndex = _INVALID_INDEX) -> int:
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent: _ModelIndex = _INVALID_INDEX) -> int:
        if parent.isValid():
            return 0
        return len(self._columns)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._columns):
                return self._columns[section].header
            if orientation == Qt.Orientation.Vertical:
                return str(section + 1)
        elif (
            role == Qt.ItemDataRole.ToolTipRole
            and orientation == Qt.Orientation.Horizontal
            and 0 <= section < len(self._columns)
        ):
            return self._columns[section].tooltip or self._columns[section].header
        return None

    def flags(self, index: _ModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        base = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if (
            self._spec is not None
            and self._spec.editable
            and 0 <= index.column() < len(self._columns)
            and self._columns[index.column()].editable
        ):
            return base | Qt.ItemFlag.ItemIsEditable
        return base

    def data(self, index: _ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or self._database is None:
            return None
        row_idx = index.row()
        col_idx = index.column()
        if not (0 <= row_idx < len(self._rows) and 0 <= col_idx < len(self._columns)):
            return None

        col = self._columns[col_idx]
        row = self._rows[row_idx]
        if role == COLUMN_HEADER_ROLE:
            return col.header
        if role == COLUMN_OPTIONS_ROLE:
            if self._spec is None or not (self._spec.editable and col.editable):
                return None
            rule = self._col_rules[col_idx] if col_idx < len(self._col_rules) else None
            if rule is not None and rule.target_table is not None:
                # Revalidate target length so external inserts are reflected immediately
                target_len = get_table_row_count(self._database, rule.target_table)
                if self._target_table_lengths.get(rule.target_table) != target_len:
                    self._column_options_cache.pop(col_idx, None)
                    self._valid_id_sets.pop(rule.target_table, None)
                    self._target_table_lengths[rule.target_table] = target_len
            if col_idx not in self._column_options_cache:
                self._column_options_cache[col_idx] = get_column_options(
                    self._database, self._spec.key, col.header
                )
            cached_opts = self._column_options_cache[col_idx]
            return list(cached_opts) if cached_opts is not None else None
        if role == COLUMN_SEARCHABLE_ROLE:
            if self._spec is None:
                return False
            return is_column_searchable(self._database, self._spec.key, col.header)
        if role == COLUMN_LIST_OPTIONS_ROLE:
            if self._spec is None or not (self._spec.editable and col.editable):
                return None
            rule = self._col_rules[col_idx] if col_idx < len(self._col_rules) else None
            if rule is not None and rule.target_table is not None:
                lookup_table = "EVENT_COMBIS" if rule.is_event_ref else rule.target_table
                target_len = get_table_row_count(self._database, lookup_table)
                if self._target_table_lengths.get(lookup_table) != target_len:
                    self._list_options_cache.pop(col_idx, None)
                    self._target_table_lengths[lookup_table] = target_len
            if col_idx not in self._list_options_cache:
                self._list_options_cache[col_idx] = get_list_column_options(
                    self._database, self._spec.key, col.header
                )
            cached_list = self._list_options_cache[col_idx]
            return list(cached_list) if cached_list is not None else None
        if role == COLUMN_LIST_TARGET_ROLE:
            if self._spec is None or not (self._spec.editable and col.editable):
                return None
            return get_list_column_target_table(self._database, self._spec.key, col.header)

        if role not in (
            SORT_ROLE,
            CELL_INVALID_ROLE,
            Qt.ItemDataRole.DisplayRole,
            Qt.ItemDataRole.EditRole,
            Qt.ItemDataRole.ToolTipRole,
            Qt.ItemDataRole.ForegroundRole,
            Qt.ItemDataRole.BackgroundRole,
        ):
            return None

        raw_value = col.getter(self._database, row)
        if role == SORT_ROLE:
            if col.is_numeric:
                try:
                    return int(raw_value.strip())
                except ValueError:
                    return raw_value.casefold()
            return raw_value.casefold()

        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return raw_value

        rule = self._col_rules[col_idx] if col_idx < len(self._col_rules) else None
        valid_ids = (
            self._get_valid_ids(rule.target_table)
            if (rule is not None and rule.target_table is not None)
            else None
        )
        is_invalid = not is_value_valid_for_rule(rule, valid_ids, raw_value)

        if role == CELL_INVALID_ROLE:
            return is_invalid
        if role == Qt.ItemDataRole.ToolTipRole:
            base_tip = col.tooltip or raw_value
            if is_invalid:
                return f"Valor fuera de catálogo: '{raw_value}' (no válido)\n{base_tip}"
            return base_tip
        if role == Qt.ItemDataRole.ForegroundRole:
            if is_invalid:
                return self._invalid_fg_brush
            if not col.editable:
                return self._readonly_fg_brush
        if role == Qt.ItemDataRole.BackgroundRole:
            if is_invalid:
                return self._invalid_bg_brush
            if not col.editable:
                return self._readonly_bg_brush
        return None

    def setData(
        self,
        index: _ModelIndex,
        value: Any,
        role: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        if (
            role != Qt.ItemDataRole.EditRole
            or not index.isValid()
            or self._database is None
            or self._spec is None
            or not self._spec.editable
        ):
            return False

        row_idx = index.row()
        col_idx = index.column()
        if not (0 <= row_idx < len(self._rows) and 0 <= col_idx < len(self._columns)):
            return False

        col = self._columns[col_idx]
        if col.setter is None:
            return False

        str_value = str(value)
        allowed_options = get_column_options(self._database, self._spec.key, col.header)
        if allowed_options is not None and str_value.strip() not in allowed_options:
            self.edit_error.emit(
                f"Valor no permitido en {self._spec.key}.{col.header}: {str_value!r} "
                "(selecciona una opción válida del catálogo)."
            )
            return False

        row = self._rows[row_idx]
        old_value = col.getter(self._database, row)
        try:
            col.setter(row, str_value)
        except ValueError as exc:
            self.edit_error.emit(f"Error editando {self._spec.key}.{col.header}: {exc}")
            return False

        new_value = col.getter(self._database, row)
        if new_value == old_value:
            return True

        def _notify() -> None:
            if self._spec is not None and 0 <= row_idx < len(self._rows):
                changed_idx = self.index(row_idx, col_idx)
                self.dataChanged.emit(
                    changed_idx,
                    changed_idx,
                    [
                        Qt.ItemDataRole.DisplayRole,
                        Qt.ItemDataRole.EditRole,
                        Qt.ItemDataRole.BackgroundRole,
                        Qt.ItemDataRole.ForegroundRole,
                        Qt.ItemDataRole.ToolTipRole,
                        CELL_INVALID_ROLE,
                    ],
                )
            self.database_mutated.emit()

        if self._undo_stack is not None:
            # Revert temporarily so EditCellCommand.redo() performs the canonical transition
            col.setter(row, old_value)
            cmd = EditCellCommand(
                db=self._database,
                table_key=self._spec.key,
                column_header=col.header,
                row_obj=row,
                setter=col.setter,
                old_value=old_value,
                new_value=new_value,
                on_after_change=_notify,
            )
            self._undo_stack.push(cmd)
        else:
            self._database.recalculate_derived_values()
            _notify()
        return True


class ValidationIssuesModel(QAbstractTableModel):
    """Read-only Qt table model listing ValidationIssue entries."""

    _HEADERS: tuple[str, ...] = (
        "Severidad",
        "Código",
        "Hoja",
        "Tabla",
        "Fila",
        "Columna",
        "Mensaje",
    )

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        theme_tokens: ThemeTokens = DARK_THEME,
    ) -> None:
        super().__init__(parent)
        self._issues: list[ValidationIssue] = []
        self._theme_tokens: ThemeTokens = theme_tokens

    def set_theme_tokens(self, tokens: ThemeTokens) -> None:
        """Update severity colors when switching visual themes."""
        self._theme_tokens = tokens
        if self._issues:
            top_left = self.index(0, 0)
            bottom_right = self.index(len(self._issues) - 1, len(self._HEADERS) - 1)
            self.dataChanged.emit(
                top_left,
                bottom_right,
                [Qt.ItemDataRole.BackgroundRole, Qt.ItemDataRole.ForegroundRole],
            )

    def set_issues(self, issues: list[ValidationIssue]) -> None:
        """Replace the displayed list of validation issues."""
        self.beginResetModel()
        self._issues = list(issues)
        self.endResetModel()

    def issue_at(self, row: int) -> ValidationIssue | None:
        """Return the ValidationIssue at the given row index, or None."""
        if 0 <= row < len(self._issues):
            return self._issues[row]
        return None

    def rowCount(self, parent: _ModelIndex = _INVALID_INDEX) -> int:
        if parent.isValid():
            return 0
        return len(self._issues)

    def columnCount(self, parent: _ModelIndex = _INVALID_INDEX) -> int:
        if parent.isValid():
            return 0
        return len(self._HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._HEADERS):
                return self._HEADERS[section]
            if orientation == Qt.Orientation.Vertical:
                return str(section + 1)
        return None

    def data(self, index: _ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row_idx = index.row()
        col_idx = index.column()
        if not (0 <= row_idx < len(self._issues) and 0 <= col_idx < len(self._HEADERS)):
            return None

        issue = self._issues[row_idx]
        if role == Qt.ItemDataRole.DisplayRole:
            values = (
                issue.severity.value,
                issue.code,
                issue.sheet,
                issue.table,
                "" if issue.row_index is None else str(issue.row_index),
                issue.column or "",
                issue.message,
            )
            return values[col_idx]
        if role == Qt.ItemDataRole.ForegroundRole:
            if issue.severity is ValidationSeverity.ERROR:
                return QBrush(QColor(self._theme_tokens.error_fg))
            return QBrush(QColor(self._theme_tokens.warning_fg))
        if role == Qt.ItemDataRole.BackgroundRole:
            if issue.severity is ValidationSeverity.ERROR:
                return QBrush(QColor(self._theme_tokens.error_bg))
            return QBrush(QColor(self._theme_tokens.warning_bg))
        return None


class ReferenceUsagesModel(QAbstractTableModel):
    """Read-only Qt table model listing ReferenceUsage results ('Find All References')."""

    _HEADERS: tuple[str, ...] = (
        "Tabla",
        "ID origen",
        "Columna",
        "Valor",
        "Fila",
    )

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._usages: list[ReferenceUsage] = []

    def set_usages(self, usages: list[ReferenceUsage]) -> None:
        """Replace the displayed list of reference usages."""
        self.beginResetModel()
        self._usages = list(usages)
        self.endResetModel()

    def usage_at(self, row: int) -> ReferenceUsage | None:
        """Return the ReferenceUsage at `row`, or None if out of bounds."""
        if 0 <= row < len(self._usages):
            return self._usages[row]
        return None

    def rowCount(self, parent: _ModelIndex = _INVALID_INDEX) -> int:
        if parent.isValid():
            return 0
        return len(self._usages)

    def columnCount(self, parent: _ModelIndex = _INVALID_INDEX) -> int:
        if parent.isValid():
            return 0
        return len(self._HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._HEADERS):
                return self._HEADERS[section]
            if orientation == Qt.Orientation.Vertical:
                return str(section + 1)
        return None

    def data(self, index: _ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row_idx = index.row()
        col_idx = index.column()
        if not (0 <= row_idx < len(self._usages) and 0 <= col_idx < len(self._HEADERS)):
            return None

        usage = self._usages[row_idx]
        if role == SORT_ROLE:
            if col_idx == 4:
                return usage.source_row_index + 1
            values_sort = (
                usage.source_table.casefold(),
                usage.source_id.casefold(),
                usage.column_header.casefold(),
                usage.raw_token.casefold(),
            )
            return values_sort[col_idx]

        if role == Qt.ItemDataRole.DisplayRole:
            values = (
                usage.source_table,
                usage.source_id,
                usage.column_header,
                usage.raw_token,
                str(usage.source_row_index + 1),
            )
            return values[col_idx]

        if role == Qt.ItemDataRole.ToolTipRole:
            return (
                f"{usage.source_table}.{usage.source_id} ({usage.column_header}) "
                f"→ {usage.target_table}: {usage.raw_token}\n"
                "Doble clic para ir al elemento origen."
            )
        return None
