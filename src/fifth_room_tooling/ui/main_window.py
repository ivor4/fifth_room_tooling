"""Main PySide6 desktop window for Fifth Room Tooling."""

from pathlib import Path

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, QThreadPool
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QSplitter,
    QStatusBar,
    QTableView,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fifth_room_tooling.config import AppConfig, get_default_config
from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import ValidationIssue, ValidationSeverity
from fifth_room_tooling.services.database_service import (
    LoadResult,
    delete_row,
    insert_row,
    validate_database,
)
from fifth_room_tooling.ui.models import DatabaseTableModel, ValidationIssuesModel
from fifth_room_tooling.ui.table_specs import (
    TABLE_SPECS,
    TABLE_SPECS_BY_KEY,
    TableSpec,
    get_table_rows,
)
from fifth_room_tooling.ui.workers import ExportCsvWorker, LoadWorkbookWorker


class MainWindow(QMainWindow):
    """Desktop workspace to load, validate, edit, and export Fifth Room game tables."""

    def __init__(
        self,
        config: AppConfig | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config: AppConfig = config or get_default_config()
        self._database: GameDatabase | None = None
        self._current_file: Path | None = None
        self._parse_issues: list[ValidationIssue] = []
        self._current_spec: TableSpec | None = None
        self._thread_pool: QThreadPool = QThreadPool.globalInstance()
        self._active_workers: set[object] = set()
        self._tree_items_by_key: dict[str, QTreeWidgetItem] = {}

        self.setWindowTitle(self._config.app_name)
        self.resize(1360, 820)

        self._table_model = DatabaseTableModel(self)
        self._table_model.database_mutated.connect(self._on_database_mutated)
        self._table_model.edit_error.connect(self._on_edit_error)

        self._proxy_model = QSortFilterProxyModel(self)
        self._proxy_model.setSourceModel(self._table_model)
        self._proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._proxy_model.setFilterKeyColumn(-1)

        self._issues_model = ValidationIssuesModel(self)

        self._build_actions()
        self._build_menus_and_toolbar()
        self._build_central_ui()
        self._build_status_bar()
        self._populate_sidebar()
        self._update_controls_enabled()

    @property
    def database(self) -> GameDatabase | None:
        """Return the currently loaded GameDatabase, if any."""
        return self._database

    @property
    def table_model(self) -> DatabaseTableModel:
        """Expose the active table model (useful for tests and inspection)."""
        return self._table_model

    @property
    def issues_model(self) -> ValidationIssuesModel:
        """Expose the validation issues model."""
        return self._issues_model

    def _build_actions(self) -> None:
        self._act_open = QAction("Abrir .xlsx...", self)
        self._act_open.setShortcut("Ctrl+O")
        self._act_open.triggered.connect(self._prompt_open_excel)

        self._act_export = QAction("Exportar .csv...", self)
        self._act_export.setShortcut("Ctrl+E")
        self._act_export.triggered.connect(self._prompt_export_csv)

        self._act_validate = QAction("Validar", self)
        self._act_validate.setShortcut("F5")
        self._act_validate.triggered.connect(self.revalidate)

        self._act_add_row = QAction("+ Añadir fila", self)
        self._act_add_row.triggered.connect(self.add_row_to_current_table)

        self._act_del_row = QAction("- Eliminar fila", self)
        self._act_del_row.triggered.connect(self.delete_selected_row)

        self._act_exit = QAction("Salir", self)
        self._act_exit.setShortcut("Ctrl+Q")
        self._act_exit.triggered.connect(self.close)

    def _build_menus_and_toolbar(self) -> None:
        menu_bar = self.menuBar()
        file_menu = menu_bar.addMenu("Archivo")
        file_menu.addAction(self._act_open)
        file_menu.addAction(self._act_export)
        file_menu.addSeparator()
        file_menu.addAction(self._act_exit)

        edit_menu = menu_bar.addMenu("Edición")
        edit_menu.addAction(self._act_add_row)
        edit_menu.addAction(self._act_del_row)
        edit_menu.addSeparator()
        edit_menu.addAction(self._act_validate)

        toolbar = QToolBar("Principal", self)
        toolbar.setMovable(False)
        toolbar.addAction(self._act_open)
        toolbar.addAction(self._act_export)
        toolbar.addSeparator()
        toolbar.addAction(self._act_validate)
        toolbar.addSeparator()
        toolbar.addAction(self._act_add_row)
        toolbar.addAction(self._act_del_row)
        toolbar.addSeparator()

        self._search_input = QLineEdit(self)
        self._search_input.setPlaceholderText("Filtrar filas en la tabla actual...")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.setMaximumWidth(320)
        self._search_input.textChanged.connect(self._on_filter_text_changed)
        toolbar.addWidget(self._search_input)
        self.addToolBar(toolbar)

    def _build_central_ui(self) -> None:
        main_splitter = QSplitter(Qt.Orientation.Horizontal, self)

        # Left sidebar: table groups
        self._sidebar = QTreeWidget(self)
        self._sidebar.setHeaderLabel("Tablas (30)")
        self._sidebar.setMinimumWidth(240)
        self._sidebar.setMaximumWidth(340)
        self._sidebar.currentItemChanged.connect(self._on_sidebar_selection_changed)
        main_splitter.addWidget(self._sidebar)

        # Right side: vertical splitter (top = table view, bottom = validation panel)
        right_splitter = QSplitter(Qt.Orientation.Vertical, self)

        table_container = QWidget(self)
        table_layout = QVBoxLayout(table_container)
        table_layout.setContentsMargins(6, 6, 6, 6)

        header_row = QHBoxLayout()
        self._table_title_label = QLabel("Abre un archivo .xlsx para comenzar.", self)
        self._table_title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        self._table_info_label = QLabel("", self)
        self._table_info_label.setStyleSheet("color: #555;")
        header_row.addWidget(self._table_title_label)
        header_row.addStretch()
        header_row.addWidget(self._table_info_label)
        table_layout.addLayout(header_row)

        self._table_view = QTableView(self)
        self._table_view.setModel(self._proxy_model)
        self._table_view.setAlternatingRowColors(True)
        self._table_view.setSortingEnabled(True)
        self._table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table_view.horizontalHeader().setStretchLastSection(True)
        self._table_view.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        table_layout.addWidget(self._table_view)
        right_splitter.addWidget(table_container)

        # Bottom validation panel
        val_container = QWidget(self)
        val_layout = QVBoxLayout(val_container)
        val_layout.setContentsMargins(6, 4, 6, 6)

        val_header = QHBoxLayout()
        val_title = QLabel("Validación e integridad referencial", self)
        val_title.setStyleSheet("font-weight: bold;")
        self._validation_summary_label = QLabel("Sin datos cargados", self)
        val_header.addWidget(val_title)
        val_header.addStretch()
        val_header.addWidget(self._validation_summary_label)
        val_layout.addLayout(val_header)

        self._issues_view = QTableView(self)
        self._issues_view.setModel(self._issues_model)
        self._issues_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._issues_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._issues_view.horizontalHeader().setStretchLastSection(True)
        self._issues_view.clicked.connect(self._on_issue_clicked)
        val_layout.addWidget(self._issues_view)
        right_splitter.addWidget(val_container)

        right_splitter.setStretchFactor(0, 3)
        right_splitter.setStretchFactor(1, 1)

        main_splitter.addWidget(right_splitter)
        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 4)

        self.setCentralWidget(main_splitter)

    def _build_status_bar(self) -> None:
        status_bar = QStatusBar(self)
        self._progress_bar = QProgressBar(self)
        self._progress_bar.setMaximumWidth(180)
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setVisible(False)
        status_bar.addPermanentWidget(self._progress_bar)
        status_bar.showMessage("Listo.")
        self.setStatusBar(status_bar)

    def _populate_sidebar(self) -> None:
        self._sidebar.clear()
        self._tree_items_by_key.clear()
        group_nodes: dict[str, QTreeWidgetItem] = {}

        for spec in TABLE_SPECS:
            parent_item = group_nodes.get(spec.group)
            if parent_item is None:
                parent_item = QTreeWidgetItem([spec.group])
                parent_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self._sidebar.addTopLevelItem(parent_item)
                group_nodes[spec.group] = parent_item

            child = QTreeWidgetItem([spec.key])
            child.setData(0, Qt.ItemDataRole.UserRole, spec.key)
            parent_item.addChild(child)
            self._tree_items_by_key[spec.key] = child

        self._sidebar.expandAll()

    def _refresh_sidebar_counts(self) -> None:
        for key, item in self._tree_items_by_key.items():
            if self._database is None:
                item.setText(0, key)
            else:
                spec = TABLE_SPECS_BY_KEY[key]
                count = len(get_table_rows(self._database, spec))
                item.setText(0, f"{key} ({count})")

    def _set_busy(self, busy: bool, message: str) -> None:
        self._progress_bar.setVisible(busy)
        self.statusBar().showMessage(message)
        self._act_open.setEnabled(not busy)
        self._act_export.setEnabled((not busy) and self._database is not None)
        self._act_validate.setEnabled((not busy) and self._database is not None)
        editable_now = (
            (not busy)
            and self._database is not None
            and self._current_spec is not None
            and self._current_spec.editable
        )
        self._act_add_row.setEnabled(editable_now)
        self._act_del_row.setEnabled(editable_now)

    def _update_controls_enabled(self) -> None:
        busy = bool(self._active_workers)
        has_db = self._database is not None
        editable = has_db and self._current_spec is not None and self._current_spec.editable
        self._act_open.setEnabled(not busy)
        self._act_export.setEnabled((not busy) and has_db)
        self._act_validate.setEnabled((not busy) and has_db)
        self._act_add_row.setEnabled((not busy) and editable)
        self._act_del_row.setEnabled((not busy) and editable)

    def _prompt_open_excel(self) -> None:
        start_dir = (
            str(self._current_file.parent)
            if self._current_file is not None
            else str(self._config.samples_dir)
        )
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir libro Excel de Fifth Room",
            start_dir,
            "Excel Workbooks (*.xlsx);;Todos los archivos (*)",
        )
        if selected:
            self.open_excel_file(Path(selected))

    def open_excel_file(self, path: Path) -> None:
        """Start loading an .xlsx file asynchronously in QThreadPool."""
        worker = LoadWorkbookWorker(path)
        self._active_workers.add(worker)
        worker.signals.finished.connect(lambda result: self._on_load_finished(worker, path, result))
        worker.signals.failed.connect(lambda err: self._on_load_failed(worker, path, err))
        self._set_busy(True, f"Cargando '{path.name}' en segundo plano...")
        self._thread_pool.start(worker)

    def _on_load_finished(self, worker: object, path: Path, result: object) -> None:
        self._active_workers.discard(worker)
        if not isinstance(result, LoadResult):
            self._set_busy(False, "Error interno al recibir resultado de carga.")
            return

        self._database = result.database
        self._current_file = path
        self._parse_issues = list(result.parse_issues)
        self.setWindowTitle(f"{self._config.app_name} — {path.name}")

        self._refresh_sidebar_counts()
        self._apply_issues(result.all_issues)

        target_key = self._current_spec.key if self._current_spec is not None else "ITEMS"
        self.select_table(target_key)

        err_count = len(result.errors)
        warn_count = len(result.warnings)
        self._set_busy(
            False,
            f"Cargado '{path.name}': {err_count} error(es), {warn_count} advertencia(s).",
        )

    def _on_load_failed(self, worker: object, path: Path, error_message: str) -> None:
        self._active_workers.discard(worker)
        self._set_busy(False, f"Error al cargar '{path.name}': {error_message}")
        QMessageBox.critical(self, "Error al importar Excel", error_message)

    def _prompt_export_csv(self) -> None:
        if self._database is None:
            return
        start_dir = str(self._current_file.parent) if self._current_file is not None else ""
        selected = QFileDialog.getExistingDirectory(
            self,
            "Seleccionar carpeta destino para los .csv",
            start_dir,
        )
        if selected:
            self.export_csv_directory(Path(selected))

    def export_csv_directory(self, output_dir: Path) -> None:
        """Start exporting all 30 tables to UPPERCASE .csv files in QThreadPool."""
        if self._database is None:
            return
        worker = ExportCsvWorker(self._database, output_dir)
        self._active_workers.add(worker)
        worker.signals.finished.connect(
            lambda written: self._on_export_finished(worker, output_dir, written)
        )
        worker.signals.failed.connect(lambda err: self._on_export_failed(worker, err))
        self._set_busy(True, f"Exportando archivos .csv en '{output_dir}'...")
        self._thread_pool.start(worker)

    def _on_export_finished(self, worker: object, output_dir: Path, written: object) -> None:
        self._active_workers.discard(worker)
        count = len(written) if isinstance(written, dict) else 0
        self._table_model.refresh()
        self._refresh_sidebar_counts()
        self._set_busy(False, f"Exportados {count} archivos .csv en '{output_dir}'.")

    def _on_export_failed(self, worker: object, error_message: str) -> None:
        self._active_workers.discard(worker)
        self._set_busy(False, f"Error al exportar CSV: {error_message}")
        QMessageBox.critical(self, "Error al exportar CSV", error_message)

    def select_table(self, table_key: str) -> None:
        """Select a table by its uppercase key (e.g. 'ITEMS', 'PHRASES')."""
        spec = TABLE_SPECS_BY_KEY.get(table_key)
        if spec is None:
            return
        self._current_spec = spec
        tree_item = self._tree_items_by_key.get(table_key)
        if tree_item is not None and self._sidebar.currentItem() is not tree_item:
            self._sidebar.setCurrentItem(tree_item)

        self._table_model.set_table(self._database, spec)
        self._proxy_model.setFilterFixedString(self._search_input.text())
        self._table_view.resizeColumnsToContents()
        self._update_table_header()
        self._update_controls_enabled()

    def _on_sidebar_selection_changed(
        self,
        current: QTreeWidgetItem | None,
        _previous: QTreeWidgetItem | None,
    ) -> None:
        if current is None:
            return
        key = current.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(key, str) and key in TABLE_SPECS_BY_KEY:
            self.select_table(key)

    def _on_filter_text_changed(self, text: str) -> None:
        self._proxy_model.setFilterFixedString(text)
        self._update_table_header()

    def _update_table_header(self) -> None:
        if self._database is None or self._current_spec is None:
            self._table_title_label.setText("Abre un archivo .xlsx para comenzar.")
            self._table_info_label.setText("")
            return

        total = self._table_model.rowCount()
        visible = self._proxy_model.rowCount()
        mode = "Editable" if self._current_spec.editable else "Solo lectura (derivada)"
        self._table_title_label.setText(f"{self._current_spec.key} — {mode}")
        desc = f" | {self._current_spec.description}" if self._current_spec.description else ""
        self._table_info_label.setText(f"Mostrando {visible} de {total} filas{desc}")

    def revalidate(self) -> None:
        """Re-run domain validation on the loaded GameDatabase and refresh the panel."""
        if self._database is None:
            return
        report = validate_database(self._database)
        all_issues = [*self._parse_issues, *report.issues]
        self._apply_issues(all_issues)
        self.statusBar().showMessage(
            f"Validación completada: {len(report.errors)} error(es) de dominio, "
            f"{len(report.warnings)} advertencia(s)."
        )

    def _apply_issues(self, issues: list[ValidationIssue]) -> None:
        self._issues_model.set_issues(issues)
        self._issues_view.resizeColumnsToContents()
        err_count = sum(1 for i in issues if i.severity is ValidationSeverity.ERROR)
        warn_count = sum(1 for i in issues if i.severity is ValidationSeverity.WARNING)
        if err_count == 0 and warn_count == 0:
            self._validation_summary_label.setText("OK — 0 errores, 0 advertencias")
            self._validation_summary_label.setStyleSheet("color: #1b6e2d; font-weight: bold;")
        elif err_count > 0:
            self._validation_summary_label.setText(
                f"{err_count} error(es), {warn_count} advertencia(s)"
            )
            self._validation_summary_label.setStyleSheet("color: #af1919; font-weight: bold;")
        else:
            self._validation_summary_label.setText(f"0 errores, {warn_count} advertencia(s)")
            self._validation_summary_label.setStyleSheet("color: #965f00; font-weight: bold;")

    def _on_database_mutated(self) -> None:
        self._refresh_sidebar_counts()
        self._update_table_header()
        self.revalidate()

    def _on_edit_error(self, message: str) -> None:
        self.statusBar().showMessage(message)

    def add_row_to_current_table(self) -> None:
        """Insert a new default row into the active editable table (before *_LAST sentinel)."""
        if (
            self._database is None
            or self._current_spec is None
            or self._current_spec.table_attr is None
            or self._current_spec.default_row_factory is None
        ):
            return
        new_row = self._current_spec.default_row_factory(self._database)
        report = insert_row(self._database, self._current_spec.table_attr, new_row)
        self._table_model.refresh()
        self._refresh_sidebar_counts()
        self._update_table_header()
        self._apply_issues([*self._parse_issues, *report.issues])
        self.statusBar().showMessage(f"Fila añadida en {self._current_spec.key}.")

    def delete_selected_row(self) -> None:
        """Delete the currently selected row from the active editable table."""
        if (
            self._database is None
            or self._current_spec is None
            or self._current_spec.table_attr is None
        ):
            return
        proxy_idx = self._table_view.currentIndex()
        if not proxy_idx.isValid():
            self.statusBar().showMessage("Selecciona una fila para eliminar.")
            return
        source_idx = self._proxy_model.mapToSource(proxy_idx)
        report = delete_row(self._database, self._current_spec.table_attr, source_idx.row())
        self._table_model.refresh()
        self._refresh_sidebar_counts()
        self._update_table_header()
        self._apply_issues([*self._parse_issues, *report.issues])
        self.statusBar().showMessage(f"Fila eliminada en {self._current_spec.key}.")

    def _on_issue_clicked(self, index: QModelIndex) -> None:
        issue = self._issues_model.issue_at(index.row())
        if issue is None or issue.table not in TABLE_SPECS_BY_KEY:
            return
        self.select_table(issue.table)
        if issue.row_index is not None and 0 <= issue.row_index < self._table_model.rowCount():
            source_idx = self._table_model.index(issue.row_index, 0)
            proxy_idx = self._proxy_model.mapFromSource(source_idx)
            if proxy_idx.isValid():
                self._table_view.selectRow(proxy_idx.row())
                self._table_view.scrollTo(proxy_idx)

