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
from PySide6.QtGui import QBrush, QColor

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import ValidationIssue, ValidationSeverity
from fifth_room_tooling.ui.table_specs import ColumnSpec, TableSpec, get_table_rows

_ModelIndex = QModelIndex | QPersistentModelIndex
_INVALID_INDEX = QModelIndex()


class DatabaseTableModel(QAbstractTableModel):
    """Editable Qt table model backed by one TableSpec of a GameDatabase."""

    database_mutated = Signal()
    edit_error = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._database: GameDatabase | None = None
        self._spec: TableSpec | None = None
        self._columns: list[ColumnSpec] = []
        self._rows: list[Any] = []

    @property
    def spec(self) -> TableSpec | None:
        """Return the currently bound TableSpec."""
        return self._spec

    def set_table(self, database: GameDatabase | None, spec: TableSpec | None) -> None:
        """Bind a new GameDatabase and TableSpec to this model."""
        self.beginResetModel()
        self._database = database
        self._spec = spec
        if database is not None and spec is not None:
            self._columns = spec.columns_factory(database)
            self._rows = get_table_rows(database, spec)
        else:
            self._columns = []
            self._rows = []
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
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return col.getter(self._database, row)
        if role == Qt.ItemDataRole.ToolTipRole:
            return col.tooltip or col.getter(self._database, row)
        if role == Qt.ItemDataRole.BackgroundRole and not col.editable:
            return QBrush(QColor(242, 244, 248))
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

        row = self._rows[row_idx]
        try:
            col.setter(row, str(value))
        except ValueError as exc:
            self.edit_error.emit(f"Error editando {self._spec.key}.{col.header}: {exc}")
            return False

        self._database.recalculate_derived_values()
        self.dataChanged.emit(index, index, [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole])
        self.database_mutated.emit()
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

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._issues: list[ValidationIssue] = []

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
                return QBrush(QColor(175, 25, 25))
            return QBrush(QColor(150, 95, 0))
        if role == Qt.ItemDataRole.BackgroundRole:
            if issue.severity is ValidationSeverity.ERROR:
                return QBrush(QColor(255, 238, 238))
            return QBrush(QColor(255, 248, 225))
        return None
