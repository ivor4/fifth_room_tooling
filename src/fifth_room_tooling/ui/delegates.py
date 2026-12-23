"""Custom Qt item delegates for typed foreign-key and enum QComboBox editing."""

from typing import Any

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from fifth_room_tooling.ui.models import (
    COLUMN_OPTIONS_ROLE,
    COLUMN_SEARCHABLE_ROLE,
)

_ModelIndex = QModelIndex | QPersistentModelIndex


class TypedComboBoxDelegate(QStyledItemDelegate):
    """Render searchable or strict QComboBox editors for typed FK and enum cells."""

    def createEditor(
        self,
        parent: QWidget,
        option: QStyleOptionViewItem,
        index: _ModelIndex,
    ) -> QWidget:
        options = index.data(COLUMN_OPTIONS_ROLE)
        if not isinstance(options, list):
            return super().createEditor(parent, option, index)

        combo = QComboBox(parent)
        combo.setMaxVisibleItems(20)

        current_val = str(index.data(Qt.ItemDataRole.EditRole) or "").strip()
        searchable = bool(index.data(COLUMN_SEARCHABLE_ROLE))

        # Preserve any pre-existing legacy/invalid value at the top with a visual marker
        if current_val and current_val not in options:
            combo.addItem(f"{current_val} [Inválido]", current_val)
            combo.setItemData(0, QBrush(QColor(195, 45, 45)), Qt.ItemDataRole.ForegroundRole)

        for opt in options:
            combo.addItem(opt, opt)

        if searchable:
            combo.setEditable(True)
            combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            completer = QCompleter(options, combo)
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            completer.setFilterMode(Qt.MatchFlag.MatchContains)
            completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
            combo.setCompleter(completer)
        else:
            combo.setEditable(False)

        return combo

    def setEditorData(self, editor: QWidget, index: _ModelIndex) -> None:
        if not isinstance(editor, QComboBox):
            super().setEditorData(editor, index)
            return

        current_val = str(index.data(Qt.ItemDataRole.EditRole) or "").strip()
        matched_idx = editor.findData(current_val, Qt.ItemDataRole.UserRole)
        if matched_idx >= 0:
            editor.setCurrentIndex(matched_idx)
        elif editor.isEditable():
            editor.setEditText(current_val)

    def setModelData(
        self,
        editor: QWidget,
        model: QAbstractItemModel,
        index: _ModelIndex,
    ) -> None:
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

        # Match case-insensitively against valid catalog entries for fast keyboard input
        ci_idx = combo.findData(typed, Qt.ItemDataRole.UserRole)
        if ci_idx >= 0:
            return str(combo.itemData(ci_idx, Qt.ItemDataRole.UserRole))

        for i in range(combo.count()):
            item_val = str(combo.itemData(i, Qt.ItemDataRole.UserRole) or "")
            if item_val.lower() == typed.lower():
                return item_val

        return typed
