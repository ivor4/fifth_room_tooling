"""Custom Qt item delegates for partial-search comboboxes and multi-reference list editors."""

from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import (
    QAbstractItemModel,
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    QStringListModel,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QBrush, QColor, QMouseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from fifth_room_tooling.ui.list_editor_dialog import ReferenceListEditorDialog
from fifth_room_tooling.ui.models import (
    COLUMN_HEADER_ROLE,
    COLUMN_LIST_OPTIONS_ROLE,
    COLUMN_LIST_TARGET_ROLE,
    COLUMN_OPTIONS_ROLE,
    COLUMN_SEARCHABLE_ROLE,
)

_ModelIndex = QModelIndex | QPersistentModelIndex


class PartialSearchProxyModel(QSortFilterProxyModel):
    """Case-insensitive multi-token substring filter for searchable combobox popups."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tokens: list[str] = []

    def set_search_query(self, query: str) -> None:
        """Update active substring tokens and refresh filtered rows."""
        tokens = [tok for tok in query.strip().casefold().split() if tok]
        if hasattr(self, "beginFilterChange") and hasattr(self, "endFilterChange"):
            self.beginFilterChange()
            self._tokens = tokens
            self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        else:
            self._tokens = tokens
            self.invalidateFilter()

    def filterAcceptsRow(
        self,
        source_row: int,
        source_parent: _ModelIndex,
    ) -> bool:
        if not self._tokens:
            return True
        source = self.sourceModel()
        if source is None:
            return True
        idx = source.index(source_row, 0, source_parent)
        text = str(source.data(idx, Qt.ItemDataRole.DisplayRole) or "").casefold()
        return all(tok in text for tok in self._tokens)


class SearchableComboBox(QComboBox):
    """Editable QComboBox with live partial-substring autocomplete (not prefix-only)."""

    option_committed = Signal(QWidget)

    def __init__(
        self,
        options: Sequence[str],
        *,
        current_value: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._options: list[str] = list(options)
        self.setMaxVisibleItems(20)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)

        if current_value and current_value not in self._options:
            self.addItem(f"{current_value} [Inválido]", current_value)
            self.setItemData(0, QBrush(QColor("#F87171")), Qt.ItemDataRole.ForegroundRole)

        for opt in self._options:
            self.addItem(opt, opt)

        self._source_model = QStringListModel(self._options, self)
        self._filter_proxy = PartialSearchProxyModel(self)
        self._filter_proxy.setSourceModel(self._source_model)

        self._completer = QCompleter(self._filter_proxy, self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self._completer.setMaxVisibleItems(16)
        self._completer.activated.connect(self._on_completion_activated)
        self.setCompleter(self._completer)

        self._popup_timer = QTimer(self)
        self._popup_timer.setSingleShot(True)
        self._popup_timer.timeout.connect(self._on_popup_timer_timeout)

        line_edit = self.lineEdit()
        if line_edit is not None:
            line_edit.setPlaceholderText("Buscar parcialmente...")
            line_edit.textEdited.connect(self._on_text_edited)
            line_edit.installEventFilter(self)

    def apply_search_query(self, query: str) -> None:
        """Filter the suggestion popup using partial substring matching."""
        self._filter_proxy.set_search_query(query)

    def filtered_suggestions(self) -> list[str]:
        """Return all currently matching catalog suggestions in the popup proxy."""
        return [
            str(
                self._filter_proxy.data(
                    self._filter_proxy.index(row, 0),
                    Qt.ItemDataRole.DisplayRole,
                )
            )
            for row in range(self._filter_proxy.rowCount())
        ]

    def show_searchable_popup(self, *, reset_filter: bool = False) -> None:
        """Open the searchable completer popup immediately without requiring typing."""
        if reset_filter:
            self.apply_search_query("")
        popup = self._completer.popup()
        if popup is not None:
            popup.setMinimumWidth(max(self.width(), 340))
        if self._filter_proxy.rowCount() > 0:
            self._completer.complete()
        elif popup is not None:
            popup.hide()

    def schedule_searchable_popup(self) -> None:
        """Schedule opening the searchable dropdown on the next event-loop tick."""
        self._popup_timer.start(0)

    def showPopup(self) -> None:
        """Open the unified searchable popup instead of an unsearchable native list."""
        self.show_searchable_popup(reset_filter=True)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        line_edit = self.lineEdit()
        if (
            watched is line_edit
            and event.type() == QEvent.Type.MouseButtonPress
            and isinstance(event, QMouseEvent)
            and event.button() == Qt.MouseButton.LeftButton
        ):
            popup = self._completer.popup()
            if popup is None or not popup.isVisible():
                self.schedule_searchable_popup()
        return super().eventFilter(watched, event)

    def _on_popup_timer_timeout(self) -> None:
        if self.isVisible():
            self.show_searchable_popup(reset_filter=False)

    def _on_text_edited(self, text: str) -> None:
        self.apply_search_query(text)
        self.show_searchable_popup(reset_filter=False)

    def add_catalog_option(self, option: str) -> None:
        """Append a newly created catalog ID to this combobox and its search completer."""
        cleaned = option.strip()
        if not cleaned or cleaned in self._options:
            return
        self._options.append(cleaned)
        self.addItem(cleaned, cleaned)
        self._source_model.setStringList(self._options)

    def set_current_value(self, value: str) -> None:
        """Select `value` if present in items, otherwise display it in the line edit."""
        cleaned = value.strip()
        idx = self.findData(cleaned, Qt.ItemDataRole.UserRole)
        if idx >= 0:
            self.setCurrentIndex(idx)
        else:
            self.setEditText(cleaned)

    def _on_completion_activated(self, value: str) -> None:
        matched = self.findData(value, Qt.ItemDataRole.UserRole)
        if matched >= 0:
            self.setCurrentIndex(matched)
        else:
            self.setEditText(value)
        self.option_committed.emit(self)


class _StrictEnumComboBox(QComboBox):
    """Non-editable QComboBox that can open its dropdown automatically on single click."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._popup_timer = QTimer(self)
        self._popup_timer.setSingleShot(True)
        self._popup_timer.timeout.connect(self._on_popup_timer_timeout)

    def schedule_popup(self) -> None:
        """Schedule opening the dropdown popup on the next event-loop tick."""
        self._popup_timer.start(0)

    def _on_popup_timer_timeout(self) -> None:
        if self.isVisible():
            self.showPopup()


class ReferenceListCellEditor(QWidget):
    """Inline editor for multi-reference list cells with a quick button to open the dialog."""

    dialog_committed = Signal(QWidget)

    def __init__(
        self,
        *,
        title: str,
        target_table: str,
        available_options: Sequence[str],
        initial_text: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._target_table = target_table
        self._available_options = list(available_options)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._line_edit = QLineEdit(initial_text, self)
        self._btn_open = QPushButton("Lista...", self)
        self._btn_open.setFixedWidth(68)
        self._btn_open.setToolTip(f"Abrir selector buscable y ordenable de {target_table}")
        self._btn_open.clicked.connect(self.open_dialog)

        layout.addWidget(self._line_edit, stretch=1)
        layout.addWidget(self._btn_open)
        self.setFocusProxy(self._line_edit)

    def text(self) -> str:
        """Return the current comma-separated list text."""
        return self._line_edit.text()

    def set_text(self, value: str) -> None:
        """Update the inline comma-separated list text."""
        self._line_edit.setText(value)

    def open_dialog(self) -> bool:
        """Open ReferenceListEditorDialog and apply the resulting ordered values."""
        current_tokens = [tok.strip() for tok in self._line_edit.text().split(",") if tok.strip()]
        dialog = ReferenceListEditorDialog(
            title=self._title,
            target_table=self._target_table,
            available_options=self._available_options,
            selected_values=current_tokens,
            parent=self.window(),
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._line_edit.setText(", ".join(dialog.selected_values()))
            self.dialog_committed.emit(self)
            return True
        return False


class TypedComboBoxDelegate(QStyledItemDelegate):
    """Render partial-search QComboBoxes, strict enum pickers, and reorderable list dialogs."""

    def editorEvent(
        self,
        event: QEvent,
        model: QAbstractItemModel,
        option: QStyleOptionViewItem,
        index: _ModelIndex,
    ) -> bool:
        if (
            event.type() == QEvent.Type.MouseButtonDblClick
            and isinstance(event, QMouseEvent)
            and event.button() == Qt.MouseButton.LeftButton
            and (model.flags(index) & Qt.ItemFlag.ItemIsEditable)
        ):
            list_options = index.data(COLUMN_LIST_OPTIONS_ROLE)
            if isinstance(list_options, list):
                target_table = str(index.data(COLUMN_LIST_TARGET_ROLE) or "REFERENCIAS")
                col_header = str(index.data(COLUMN_HEADER_ROLE) or "Lista")
                raw_text = str(index.data(Qt.ItemDataRole.EditRole) or "")
                current_tokens = [tok.strip() for tok in raw_text.split(",") if tok.strip()]
                dialog = ReferenceListEditorDialog(
                    title=f"Editar {col_header} ({target_table})",
                    target_table=target_table,
                    available_options=list_options,
                    selected_values=current_tokens,
                    parent=option.widget,
                )
                if dialog.exec() == QDialog.DialogCode.Accepted:
                    joined = ", ".join(dialog.selected_values())
                    model.setData(index, joined, Qt.ItemDataRole.EditRole)
                return True

        return super().editorEvent(event, model, option, index)

    def createEditor(
        self,
        parent: QWidget,
        option: QStyleOptionViewItem,
        index: _ModelIndex,
    ) -> QWidget:
        list_options = index.data(COLUMN_LIST_OPTIONS_ROLE)
        if isinstance(list_options, list):
            target_table = str(index.data(COLUMN_LIST_TARGET_ROLE) or "REFERENCIAS")
            col_header = str(index.data(COLUMN_HEADER_ROLE) or "Lista")
            raw_text = str(index.data(Qt.ItemDataRole.EditRole) or "")
            list_editor = ReferenceListCellEditor(
                title=f"Editar {col_header} ({target_table})",
                target_table=target_table,
                available_options=list_options,
                initial_text=raw_text,
                parent=parent,
            )
            list_editor.dialog_committed.connect(self._on_list_editor_committed)
            return list_editor

        options = index.data(COLUMN_OPTIONS_ROLE)
        if not isinstance(options, list):
            return super().createEditor(parent, option, index)

        current_val = str(index.data(Qt.ItemDataRole.EditRole) or "").strip()
        searchable = bool(index.data(COLUMN_SEARCHABLE_ROLE))

        if searchable:
            searchable_combo = SearchableComboBox(
                options,
                current_value=current_val,
                parent=parent,
            )
            searchable_combo.option_committed.connect(self._on_editor_committed)
            return searchable_combo

        combo = _StrictEnumComboBox(parent)
        combo.setMaxVisibleItems(20)
        if current_val and current_val not in options:
            combo.addItem(f"{current_val} [Inválido]", current_val)
            combo.setItemData(0, QBrush(QColor("#F87171")), Qt.ItemDataRole.ForegroundRole)
        for opt in options:
            combo.addItem(opt, opt)
        combo.setEditable(False)
        combo.activated.connect(lambda _idx, ed=combo: self._on_editor_committed(ed))
        return combo

    def _on_list_editor_committed(self, editor: QWidget) -> None:
        self._on_editor_committed(editor)

    def _on_editor_committed(self, editor: QWidget) -> None:
        self.commitData.emit(editor)
        self.closeEditor.emit(editor, QStyledItemDelegate.EndEditHint.NoHint)

    def setEditorData(self, editor: QWidget, index: _ModelIndex) -> None:
        if isinstance(editor, ReferenceListCellEditor):
            editor.set_text(str(index.data(Qt.ItemDataRole.EditRole) or ""))
            return

        if not isinstance(editor, QComboBox):
            super().setEditorData(editor, index)
            return

        current_val = str(index.data(Qt.ItemDataRole.EditRole) or "").strip()
        matched_idx = editor.findData(current_val, Qt.ItemDataRole.UserRole)
        if matched_idx >= 0:
            editor.setCurrentIndex(matched_idx)
        elif editor.isEditable():
            editor.setEditText(current_val)

        if isinstance(editor, SearchableComboBox):
            editor.apply_search_query("")
            line_edit = editor.lineEdit()
            if line_edit is not None:
                line_edit.selectAll()
            editor.schedule_searchable_popup()
        elif isinstance(editor, _StrictEnumComboBox):
            editor.schedule_popup()

    def setModelData(
        self,
        editor: QWidget,
        model: QAbstractItemModel,
        index: _ModelIndex,
    ) -> None:
        if isinstance(editor, ReferenceListCellEditor):
            previous_val = str(index.data(Qt.ItemDataRole.EditRole) or "")
            new_val = editor.text()
            if new_val != previous_val:
                model.setData(index, new_val, Qt.ItemDataRole.EditRole)
            return

        if not isinstance(editor, QComboBox):
            super().setModelData(editor, model, index)
            return

        previous_val = str(index.data(Qt.ItemDataRole.EditRole) or "").strip()
        selected_val = self._extract_selected_value(editor)

        # If the user left an unchanged legacy/invalid value untouched, don't trigger an error
        if selected_val == previous_val:
            return

        model.setData(index, selected_val, Qt.ItemDataRole.EditRole)

    def updateEditorGeometry(
        self,
        editor: QWidget,
        option: QStyleOptionViewItem,
        index: _ModelIndex,
    ) -> None:
        editor.setGeometry(option.rect)

    @staticmethod
    def _extract_selected_value(combo: QComboBox) -> str:
        if not combo.isEditable():
            raw: Any = combo.currentData(Qt.ItemDataRole.UserRole)
            return str(raw) if raw is not None else combo.currentText().strip()

        typed = combo.currentText().strip()
        exact_text_idx = combo.findText(typed, Qt.MatchFlag.MatchExactly)
        if exact_text_idx >= 0:
            raw = combo.itemData(exact_text_idx, Qt.ItemDataRole.UserRole)
            return str(raw) if raw is not None else typed

        ci_idx = combo.findData(typed, Qt.ItemDataRole.UserRole)
        if ci_idx >= 0:
            return str(combo.itemData(ci_idx, Qt.ItemDataRole.UserRole))

        for i in range(combo.count()):
            item_val = str(combo.itemData(i, Qt.ItemDataRole.UserRole) or "")
            if item_val.lower() == typed.lower():
                return item_val

        return typed
