"""Searchable, reorderable two-pane dialog for editing multi-reference lists (actions, etc.)."""

from collections.abc import Sequence

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fifth_room_tooling.services.reference_service import filter_catalog_options


class ReferenceListEditorDialog(QDialog):
    """Interactive dialog to search, add, remove, and reorder catalog references."""

    def __init__(
        self,
        *,
        title: str,
        target_table: str,
        available_options: Sequence[str],
        selected_values: Sequence[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._target_table = target_table
        self._available_options: list[str] = list(available_options)
        self._available_set: set[str] = set(self._available_options)

        self.setWindowTitle(title)
        self.resize(780, 500)
        self.setModal(True)

        self._build_ui()
        self.filter_catalog("")
        for val in selected_values:
            cleaned = val.strip()
            if cleaned:
                self._append_selected_item(cleaned)
        self._update_counters_and_buttons()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        panes = QHBoxLayout()
        panes.setSpacing(10)

        # Left pane: searchable available catalog
        left_panel = QWidget(self)
        left_panel.setObjectName("tableCard")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(8)

        left_header = QHBoxLayout()
        left_title = QLabel(f"Catálogo disponible ({self._target_table})", self)
        left_title.setObjectName("sectionTitleLabel")
        self._catalog_count_label = QLabel("", self)
        self._catalog_count_label.setObjectName("tableInfoLabel")
        left_header.addWidget(left_title)
        left_header.addStretch()
        left_header.addWidget(self._catalog_count_label)
        left_layout.addLayout(left_header)

        self._search_input = QLineEdit(self)
        self._search_input.setObjectName("searchInput")
        self._search_input.setPlaceholderText(
            f"Buscar parcialmente en {self._target_table} (p. ej. open box)..."
        )
        self._search_input.setClearButtonEnabled(True)
        self._search_input.textChanged.connect(self.filter_catalog)
        left_layout.addWidget(self._search_input)

        self._catalog_list = QListWidget(self)
        self._catalog_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._catalog_list.itemDoubleClicked.connect(self._on_catalog_item_double_clicked)
        self._catalog_list.itemSelectionChanged.connect(self._update_counters_and_buttons)
        left_layout.addWidget(self._catalog_list)
        panes.addWidget(left_panel, stretch=1)

        # Center transfer column
        mid_layout = QVBoxLayout()
        mid_layout.addStretch()
        self._btn_add = QPushButton("Añadir →", self)
        self._btn_add.setToolTip("Añadir los elementos seleccionados al final de la lista")
        self._btn_add.clicked.connect(self.add_selected_catalog_items)
        mid_layout.addWidget(self._btn_add)

        self._btn_remove = QPushButton("← Quitar", self)
        self._btn_remove.setToolTip("Quitar los elementos seleccionados de la lista")
        self._btn_remove.clicked.connect(self.remove_selected_items)
        mid_layout.addWidget(self._btn_remove)
        mid_layout.addStretch()
        panes.addLayout(mid_layout)

        # Right pane: ordered selected items
        right_panel = QWidget(self)
        right_panel.setObjectName("tableCard")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(8)

        right_header = QHBoxLayout()
        right_title = QLabel("Orden seleccionado (arrastra o usa botones)", self)
        right_title.setObjectName("sectionTitleLabel")
        self._selected_count_label = QLabel("", self)
        self._selected_count_label.setObjectName("tableInfoLabel")
        right_header.addWidget(right_title)
        right_header.addStretch()
        right_header.addWidget(self._selected_count_label)
        right_layout.addLayout(right_header)

        self._selected_list = QListWidget(self)
        self._selected_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._selected_list.setDragEnabled(True)
        self._selected_list.setAcceptDrops(True)
        self._selected_list.setDropIndicatorShown(True)
        self._selected_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self._selected_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._selected_list.itemSelectionChanged.connect(self._update_counters_and_buttons)
        right_layout.addWidget(self._selected_list)

        reorder_row = QHBoxLayout()
        reorder_row.setSpacing(6)
        self._btn_move_up = QPushButton("▲ Subir", self)
        self._btn_move_up.setToolTip("Mover selección hacia arriba")
        self._btn_move_up.clicked.connect(self.move_selected_up)

        self._btn_move_down = QPushButton("▼ Bajar", self)
        self._btn_move_down.setToolTip("Mover selección hacia abajo")
        self._btn_move_down.clicked.connect(self.move_selected_down)

        self._btn_swap = QPushButton("⇅ Intercambiar", self)
        self._btn_swap.setToolTip("Intercambiar la posición de 2 elementos seleccionados")
        self._btn_swap.clicked.connect(self.swap_selected_items)

        self._btn_clear = QPushButton("Vaciar", self)
        self._btn_clear.setToolTip("Eliminar todos los elementos de la lista")
        self._btn_clear.clicked.connect(self.clear_selected_items)

        reorder_row.addWidget(self._btn_move_up)
        reorder_row.addWidget(self._btn_move_down)
        reorder_row.addWidget(self._btn_swap)
        reorder_row.addStretch()
        reorder_row.addWidget(self._btn_clear)
        right_layout.addLayout(reorder_row)

        panes.addWidget(right_panel, stretch=1)
        root.addLayout(panes, stretch=1)

        # Delete shortcut on selected list
        del_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self._selected_list)
        del_shortcut.activated.connect(self.remove_selected_items)

        # Dialog confirmation buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        ok_btn = button_box.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText("Aplicar")
        cancel_btn = button_box.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText("Cancelar")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        root.addWidget(button_box)

    def _append_selected_item(self, value: str) -> None:
        is_valid = value in self._available_set
        label = value if is_valid else f"{value} [Inválido]"
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, value)
        if not is_valid:
            item.setForeground(QBrush(QColor("#F87171")))
            item.setToolTip(f"Valor heredado fuera de catálogo: '{value}'")
        self._selected_list.addItem(item)

    def filter_catalog(self, query: str) -> None:
        """Filter the available catalog list by case-insensitive partial substring."""
        matches = filter_catalog_options(self._available_options, query)
        self._catalog_list.clear()
        for opt in matches:
            item = QListWidgetItem(opt)
            item.setData(Qt.ItemDataRole.UserRole, opt)
            self._catalog_list.addItem(item)
        self._catalog_count_label.setText(f"{len(matches)} / {len(self._available_options)}")
        self._update_counters_and_buttons()

    def visible_catalog_items(self) -> list[str]:
        """Return the currently visible catalog IDs after filtering."""
        return [
            str(self._catalog_list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self._catalog_list.count())
        ]

    def selected_values(self) -> list[str]:
        """Return the ordered list of selected raw reference IDs."""
        values: list[str] = []
        for i in range(self._selected_list.count()):
            item = self._selected_list.item(i)
            if item is not None:
                raw = item.data(Qt.ItemDataRole.UserRole)
                values.append(str(raw) if raw is not None else item.text())
        return values

    def add_value(self, value: str) -> None:
        """Append a single value to the ordered selected list."""
        cleaned = value.strip()
        if not cleaned:
            return
        self._append_selected_item(cleaned)
        self._selected_list.setCurrentRow(self._selected_list.count() - 1)
        self._update_counters_and_buttons()

    def _on_catalog_item_double_clicked(self, item: QListWidgetItem) -> None:
        raw = item.data(Qt.ItemDataRole.UserRole)
        self.add_value(str(raw) if raw is not None else item.text())

    def add_selected_catalog_items(self) -> None:
        """Append all selected catalog items to the right-hand ordered list."""
        selected_items = self._catalog_list.selectedItems()
        if not selected_items:
            return
        for item in selected_items:
            raw = item.data(Qt.ItemDataRole.UserRole)
            self._append_selected_item(str(raw) if raw is not None else item.text())
        self._selected_list.setCurrentRow(self._selected_list.count() - 1)
        self._update_counters_and_buttons()

    def remove_selected_items(self) -> None:
        """Remove all currently selected items from the right-hand ordered list."""
        rows = sorted(
            {self._selected_list.row(item) for item in self._selected_list.selectedItems()},
            reverse=True,
        )
        for row in rows:
            self._selected_list.takeItem(row)
        self._update_counters_and_buttons()

    def move_selected_up(self) -> None:
        """Move selected items one slot upward while preserving their relative order."""
        rows = sorted(
            {self._selected_list.row(item) for item in self._selected_list.selectedItems()}
        )
        if not rows or rows[0] <= 0:
            return
        new_rows: list[int] = []
        for row in rows:
            taken = self._selected_list.takeItem(row)
            if taken is not None:
                self._selected_list.insertItem(row - 1, taken)
                new_rows.append(row - 1)
        self._select_right_rows(new_rows)
        self._update_counters_and_buttons()

    def move_selected_down(self) -> None:
        """Move selected items one slot downward while preserving their relative order."""
        rows = sorted(
            {self._selected_list.row(item) for item in self._selected_list.selectedItems()},
            reverse=True,
        )
        count = self._selected_list.count()
        if not rows or rows[0] >= count - 1:
            return
        new_rows: list[int] = []
        for row in rows:
            taken = self._selected_list.takeItem(row)
            if taken is not None:
                self._selected_list.insertItem(row + 1, taken)
                new_rows.append(row + 1)
        self._select_right_rows(sorted(new_rows))
        self._update_counters_and_buttons()

    def swap_items(self, idx_a: int, idx_b: int) -> bool:
        """Swap two items at positions `idx_a` and `idx_b` in the ordered list."""
        count = self._selected_list.count()
        if idx_a == idx_b or not (0 <= idx_a < count and 0 <= idx_b < count):
            return False
        low, high = (idx_a, idx_b) if idx_a < idx_b else (idx_b, idx_a)
        high_item = self._selected_list.takeItem(high)
        low_item = self._selected_list.takeItem(low)
        if high_item is None or low_item is None:
            return False
        self._selected_list.insertItem(low, high_item)
        self._selected_list.insertItem(high, low_item)
        self._select_right_rows([low, high])
        self._update_counters_and_buttons()
        return True

    def swap_selected_items(self) -> bool:
        """Swap the positions of the two currently selected items."""
        rows = sorted(
            {self._selected_list.row(item) for item in self._selected_list.selectedItems()}
        )
        if len(rows) != 2:
            return False
        return self.swap_items(rows[0], rows[1])

    def clear_selected_items(self) -> None:
        """Clear all items from the ordered selected list."""
        self._selected_list.clear()
        self._update_counters_and_buttons()

    def _select_right_rows(self, rows: Sequence[int]) -> None:
        self._selected_list.clearSelection()
        for row in rows:
            item = self._selected_list.item(row)
            if item is not None:
                item.setSelected(True)
        if rows:
            self._selected_list.setCurrentRow(
                rows[0],
                QItemSelectionModel.SelectionFlag.NoUpdate,
            )

    def _update_counters_and_buttons(self) -> None:
        total_selected = self._selected_list.count()
        self._selected_count_label.setText(f"{total_selected} elemento(s)")

        has_catalog_sel = bool(self._catalog_list.selectedItems())
        selected_rows = sorted(
            {self._selected_list.row(item) for item in self._selected_list.selectedItems()}
        )
        self._btn_add.setEnabled(has_catalog_sel)
        self._btn_remove.setEnabled(bool(selected_rows))
        self._btn_move_up.setEnabled(bool(selected_rows) and selected_rows[0] > 0)
        self._btn_move_down.setEnabled(
            bool(selected_rows) and selected_rows[-1] < total_selected - 1
        )
        self._btn_swap.setEnabled(len(selected_rows) == 2)
        self._btn_clear.setEnabled(total_selected > 0)
