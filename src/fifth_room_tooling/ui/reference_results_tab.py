"""Visual Studio-style 'Find All References' tab widget for the MainWindow bottom panel."""

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from fifth_room_tooling.services.reference_graph_service import EntityKey, ReferenceUsage
from fifth_room_tooling.ui.models import SORT_ROLE, ReferenceUsagesModel


class ReferenceResultsTab(QWidget):
    """Closable tool tab listing every table/row referencing a target EntityKey."""

    usage_activated = Signal(object)  # ReferenceUsage
    open_map_requested = Signal(object)  # EntityKey
    refresh_requested = Signal(object)  # EntityKey

    def __init__(
        self,
        target: EntityKey,
        usages: list[ReferenceUsage],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._target: EntityKey = target

        self._model = ReferenceUsagesModel(self)
        self._proxy = QSortFilterProxyModel(self)
        self._proxy.setSourceModel(self._model)
        self._proxy.setSortRole(SORT_ROLE)
        self._proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._proxy.setFilterKeyColumn(-1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(8)
        self._summary_label = QLabel("", self)
        self._summary_label.setObjectName("sectionTitleLabel")
        header.addWidget(self._summary_label)
        header.addStretch()

        self._filter_input = QLineEdit(self)
        self._filter_input.setObjectName("searchInput")
        self._filter_input.setPlaceholderText("Filtrar referencias...")
        self._filter_input.setClearButtonEnabled(True)
        self._filter_input.setMaximumWidth(240)
        self._filter_input.textChanged.connect(self._proxy.setFilterFixedString)
        header.addWidget(self._filter_input)

        self._btn_open_map = QPushButton("Mapa de referencias", self)
        self._btn_open_map.setToolTip(
            f"Abrir el mapa interactivo 2D centrado en {target.format_label()}"
        )
        self._btn_open_map.clicked.connect(lambda: self.open_map_requested.emit(self._target))
        header.addWidget(self._btn_open_map)

        self._btn_refresh = QPushButton("Actualizar", self)
        self._btn_refresh.setToolTip("Volver a buscar referencias con los datos actuales")
        self._btn_refresh.clicked.connect(lambda: self.refresh_requested.emit(self._target))
        header.addWidget(self._btn_refresh)
        layout.addLayout(header)

        self._view = QTableView(self)
        self._view.setObjectName("referencesTableView")
        self._view.setModel(self._proxy)
        self._view.setAlternatingRowColors(True)
        self._view.setSortingEnabled(True)
        self._view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._view.horizontalHeader().setStretchLastSection(True)
        self._view.verticalHeader().setDefaultSectionSize(26)
        self._view.doubleClicked.connect(self._on_row_double_clicked)
        layout.addWidget(self._view)

        self.set_usages(usages)

    @property
    def target(self) -> EntityKey:
        """Return the EntityKey whose incoming references are displayed."""
        return self._target

    @property
    def usages_model(self) -> ReferenceUsagesModel:
        """Return the underlying ReferenceUsagesModel."""
        return self._model

    @property
    def proxy_model(self) -> QSortFilterProxyModel:
        """Return the filter/sort proxy model backing the table view."""
        return self._proxy

    @property
    def table_view(self) -> QTableView:
        """Return the QTableView displaying reference usages."""
        return self._view

    def set_usages(self, usages: list[ReferenceUsage]) -> None:
        """Replace displayed reference usages and update summary text."""
        self._model.set_usages(usages)
        self._view.resizeColumnsToContents()
        count = len(usages)
        self._summary_label.setText(
            f"Referencias a {self._target.table_key}: {self._target.entity_id} "
            f"— {count} coincidencia(s) (doble clic para navegar)"
        )

    def _on_row_double_clicked(self, proxy_idx: QModelIndex) -> None:
        if not proxy_idx.isValid():
            return
        src_idx = self._proxy.mapToSource(proxy_idx)
        usage = self._model.usage_at(src_idx.row())
        if usage is not None:
            self.usage_activated.emit(usage)

