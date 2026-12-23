"""Main PySide6 desktop window for Fifth Room Tooling."""

from pathlib import Path

from PySide6.QtCore import (
    QByteArray,
    QItemSelectionModel,
    QMimeData,
    QModelIndex,
    QPoint,
    QSortFilterProxyModel,
    Qt,
    QThreadPool,
)
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QUndoStack
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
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
from fifth_room_tooling.io.csv_exporter import CsvExportSummary
from fifth_room_tooling.services.database_service import (
    LoadResult,
    compute_insert_position,
    validate_database,
)
from fifth_room_tooling.services.navigation_service import (
    NavigationHistory,
    NavigationLocation,
    resolve_location_row,
)
from fifth_room_tooling.services.reference_service import (
    ReferenceTarget,
    get_row_id,
    resolve_cell_references,
)
from fifth_room_tooling.services.row_clipboard_service import (
    CLIPBOARD_MIME_TYPE,
    ColumnBinding,
    RowClipboardError,
    build_rows_from_clipboard,
    serialize_rows,
)
from fifth_room_tooling.ui.commands import DeleteRowsCommand, InsertRowsCommand
from fifth_room_tooling.ui.delegates import TypedComboBoxDelegate
from fifth_room_tooling.ui.list_editor_dialog import ReferenceListEditorDialog
from fifth_room_tooling.ui.models import (
    COLUMN_LIST_OPTIONS_ROLE,
    COLUMN_LIST_TARGET_ROLE,
    SORT_ROLE,
    DatabaseTableModel,
    ValidationIssuesModel,
)
from fifth_room_tooling.ui.table_specs import (
    TABLE_SPECS,
    TABLE_SPECS_BY_KEY,
    TableSpec,
    get_table_rows,
)
from fifth_room_tooling.ui.theme import ThemeName, ThemeTokens, apply_theme, get_theme_tokens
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
        self.resize(1380, 840)

        self._undo_stack = QUndoStack(self)
        self._nav_history = NavigationHistory()
        self._replaying_history: bool = False
        self._last_export_summary: CsvExportSummary | None = None
        self._theme_name: ThemeName = ThemeName.DARK
        self._theme_tokens: ThemeTokens = get_theme_tokens(self._theme_name)

        self._table_model = DatabaseTableModel(self, theme_tokens=self._theme_tokens)
        self._table_model.set_undo_stack(self._undo_stack)
        self._table_model.database_mutated.connect(self._on_database_mutated)
        self._table_model.edit_error.connect(self._on_edit_error)

        self._proxy_model = QSortFilterProxyModel(self)
        self._proxy_model.setSourceModel(self._table_model)
        self._proxy_model.setSortRole(SORT_ROLE)
        self._proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._proxy_model.setFilterKeyColumn(-1)

        self._issues_model = ValidationIssuesModel(self, theme_tokens=self._theme_tokens)

        self._build_actions()
        self._build_menus_and_toolbar()
        self._build_central_ui()
        self._build_status_bar()
        self._populate_sidebar()
        self._update_controls_enabled()
        self.set_theme(self._theme_name)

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

    @property
    def undo_stack(self) -> QUndoStack:
        """Expose the window's QUndoStack for atomic edits and tests."""
        return self._undo_stack

    @property
    def navigation_history(self) -> NavigationHistory:
        """Expose the Back/Forward navigation history controller."""
        return self._nav_history

    @property
    def last_export_summary(self) -> CsvExportSummary | None:
        """Expose the most recent batch CSV export summary."""
        return self._last_export_summary

    @property
    def active_theme(self) -> ThemeName:
        """Return the currently active UI visual theme."""
        return self._theme_name

    def set_theme(self, theme: ThemeName) -> None:
        """Apply a Fifth Room Studio visual theme to the app and update model colors."""
        self._theme_name = theme
        app = QApplication.instance()
        if isinstance(app, QApplication):
            self._theme_tokens = apply_theme(app, theme)
        else:
            self._theme_tokens = get_theme_tokens(theme)

        self._table_model.set_theme_tokens(self._theme_tokens)
        self._issues_model.set_theme_tokens(self._theme_tokens)
        self._act_theme_dark.setChecked(theme is ThemeName.DARK)
        self._act_theme_light.setChecked(theme is ThemeName.LIGHT)
        self._refresh_widget_style(self._validation_summary_label)

    @staticmethod
    def _refresh_widget_style(widget: QWidget) -> None:
        style = widget.style()
        if style is not None:
            style.unpolish(widget)
            style.polish(widget)
        widget.update()

    def _build_actions(self) -> None:
        self._act_open = QAction("Abrir .xlsx...", self)
        self._act_open.setShortcut("Ctrl+O")
        self._act_open.triggered.connect(self._prompt_open_excel)

        self._act_export = QAction("Exportar todos los CSV...", self)
        self._act_export.setShortcut("Ctrl+E")
        self._act_export.setToolTip(
            "Exportar todas las tablas a archivos .csv en la carpeta elegida (Ctrl+E)"
        )
        self._act_export.triggered.connect(self._prompt_export_csv)

        self._act_validate = QAction("Validar", self)
        self._act_validate.setShortcut("F5")
        self._act_validate.triggered.connect(self.revalidate)

        self._act_add_row = QAction("+ Añadir fila", self)
        self._act_add_row.triggered.connect(self.add_row_to_current_table)

        self._act_del_row = QAction("- Eliminar fila(s)", self)
        self._act_del_row.triggered.connect(self.delete_selected_row)

        self._act_copy_rows = QAction("Copiar fila(s)", self)
        self._act_copy_rows.setShortcut(QKeySequence.StandardKey.Copy)
        self._act_copy_rows.triggered.connect(self.copy_selected_rows)

        self._act_paste_rows = QAction("Pegar fila(s)", self)
        self._act_paste_rows.setShortcut(QKeySequence.StandardKey.Paste)
        self._act_paste_rows.triggered.connect(self.paste_rows)

        self._act_undo = self._undo_stack.createUndoAction(self, "Deshacer")
        self._act_undo.setShortcut(QKeySequence.StandardKey.Undo)

        self._act_redo = self._undo_stack.createRedoAction(self, "Rehacer")
        self._act_redo.setShortcut(QKeySequence.StandardKey.Redo)

        self._act_nav_back = QAction("← Atrás", self)
        self._act_nav_back.setShortcut(QKeySequence("Alt+Left"))
        self._act_nav_back.triggered.connect(self.navigate_back)

        self._act_nav_forward = QAction("Adelante →", self)
        self._act_nav_forward.setShortcut(QKeySequence("Alt+Right"))
        self._act_nav_forward.triggered.connect(self.navigate_forward)

        self._theme_group = QActionGroup(self)
        self._theme_group.setExclusive(True)
        self._act_theme_dark = QAction("Tema oscuro (Studio Dark)", self)
        self._act_theme_dark.setCheckable(True)
        self._act_theme_dark.setChecked(True)
        self._act_theme_dark.triggered.connect(lambda: self.set_theme(ThemeName.DARK))
        self._theme_group.addAction(self._act_theme_dark)

        self._act_theme_light = QAction("Tema claro (Studio Light)", self)
        self._act_theme_light.setCheckable(True)
        self._act_theme_light.triggered.connect(lambda: self.set_theme(ThemeName.LIGHT))
        self._theme_group.addAction(self._act_theme_light)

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
        edit_menu.addAction(self._act_undo)
        edit_menu.addAction(self._act_redo)
        edit_menu.addSeparator()
        edit_menu.addAction(self._act_copy_rows)
        edit_menu.addAction(self._act_paste_rows)
        edit_menu.addSeparator()
        edit_menu.addAction(self._act_add_row)
        edit_menu.addAction(self._act_del_row)
        edit_menu.addSeparator()
        edit_menu.addAction(self._act_validate)

        nav_menu = menu_bar.addMenu("Navegación")
        nav_menu.addAction(self._act_nav_back)
        nav_menu.addAction(self._act_nav_forward)

        view_menu = menu_bar.addMenu("Ver")
        view_menu.addAction(self._act_theme_dark)
        view_menu.addAction(self._act_theme_light)

        toolbar = QToolBar("Principal", self)
        toolbar.setMovable(False)
        toolbar.addAction(self._act_nav_back)
        toolbar.addAction(self._act_nav_forward)
        toolbar.addSeparator()
        toolbar.addAction(self._act_open)
        toolbar.addAction(self._act_export)
        toolbar.addSeparator()
        toolbar.addAction(self._act_undo)
        toolbar.addAction(self._act_redo)
        toolbar.addSeparator()
        toolbar.addAction(self._act_validate)
        toolbar.addSeparator()
        toolbar.addAction(self._act_add_row)
        toolbar.addAction(self._act_del_row)
        toolbar.addAction(self._act_copy_rows)
        toolbar.addAction(self._act_paste_rows)
        toolbar.addSeparator()

        self._search_input = QLineEdit(self)
        self._search_input.setObjectName("searchInput")
        self._search_input.setPlaceholderText("Filtrar filas en la tabla actual...")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.setMaximumWidth(320)
        self._search_input.textChanged.connect(self._on_filter_text_changed)
        toolbar.addWidget(self._search_input)
        self.addToolBar(toolbar)

    def _build_central_ui(self) -> None:
        central_wrapper = QWidget(self)
        outer_layout = QVBoxLayout(central_wrapper)
        outer_layout.setContentsMargins(8, 8, 8, 6)
        outer_layout.setSpacing(6)

        main_splitter = QSplitter(Qt.Orientation.Horizontal, central_wrapper)

        # Left sidebar: table groups
        self._sidebar = QTreeWidget(self)
        self._sidebar.setObjectName("sidebarTree")
        self._sidebar.setHeaderLabel("Tablas (30)")
        self._sidebar.setMinimumWidth(240)
        self._sidebar.setMaximumWidth(340)
        self._sidebar.currentItemChanged.connect(self._on_sidebar_selection_changed)
        main_splitter.addWidget(self._sidebar)

        # Right side: vertical splitter (top = table view, bottom = validation panel)
        right_splitter = QSplitter(Qt.Orientation.Vertical, self)

        table_container = QWidget(self)
        table_container.setObjectName("tableCard")
        table_layout = QVBoxLayout(table_container)
        table_layout.setContentsMargins(10, 10, 10, 10)
        table_layout.setSpacing(8)

        header_row = QHBoxLayout()
        self._table_title_label = QLabel("Abre un archivo .xlsx para comenzar.", self)
        self._table_title_label.setObjectName("tableTitleLabel")
        self._table_info_label = QLabel("", self)
        self._table_info_label.setObjectName("tableInfoLabel")
        header_row.addWidget(self._table_title_label)
        header_row.addStretch()
        header_row.addWidget(self._table_info_label)
        table_layout.addLayout(header_row)

        self._table_view = QTableView(self)
        self._table_view.setObjectName("mainTableView")
        self._table_view.setModel(self._proxy_model)
        self._table_delegate = TypedComboBoxDelegate(self._table_view)
        self._table_view.setItemDelegate(self._table_delegate)
        self._table_view.setAlternatingRowColors(True)
        self._table_view.setSortingEnabled(True)
        self._table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._table_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table_view.customContextMenuRequested.connect(self._on_table_context_menu)
        sel_model = self._table_view.selectionModel()
        if sel_model is not None:
            sel_model.currentRowChanged.connect(self._on_table_current_row_changed)
        self._table_view.horizontalHeader().setStretchLastSection(True)
        self._table_view.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        self._table_view.verticalHeader().setDefaultSectionSize(28)
        table_layout.addWidget(self._table_view)
        right_splitter.addWidget(table_container)

        # Bottom validation panel
        val_container = QWidget(self)
        val_container.setObjectName("validationCard")
        val_layout = QVBoxLayout(val_container)
        val_layout.setContentsMargins(10, 8, 10, 10)
        val_layout.setSpacing(6)

        val_header = QHBoxLayout()
        val_title = QLabel("Validación e integridad referencial", self)
        val_title.setObjectName("sectionTitleLabel")
        self._validation_summary_label = QLabel("Sin datos cargados", self)
        self._validation_summary_label.setObjectName("validationBadge")
        self._validation_summary_label.setProperty("state", "empty")
        val_header.addWidget(val_title)
        val_header.addStretch()
        val_header.addWidget(self._validation_summary_label)
        val_layout.addLayout(val_header)

        self._issues_view = QTableView(self)
        self._issues_view.setObjectName("issuesTableView")
        self._issues_view.setModel(self._issues_model)
        self._issues_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._issues_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._issues_view.horizontalHeader().setStretchLastSection(True)
        self._issues_view.verticalHeader().setDefaultSectionSize(26)
        self._issues_view.clicked.connect(self._on_issue_clicked)
        val_layout.addWidget(self._issues_view)
        right_splitter.addWidget(val_container)

        right_splitter.setStretchFactor(0, 3)
        right_splitter.setStretchFactor(1, 1)

        main_splitter.addWidget(right_splitter)
        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 4)

        outer_layout.addWidget(main_splitter)
        self.setCentralWidget(central_wrapper)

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
        self._act_copy_rows.setEnabled((not busy) and self._database is not None)
        self._act_paste_rows.setEnabled(editable_now)
        self._update_navigation_actions()

    def _update_controls_enabled(self) -> None:
        busy = bool(self._active_workers)
        has_db = self._database is not None
        editable = has_db and self._current_spec is not None and self._current_spec.editable
        self._act_open.setEnabled(not busy)
        self._act_export.setEnabled((not busy) and has_db)
        self._act_validate.setEnabled((not busy) and has_db)
        self._act_add_row.setEnabled((not busy) and editable)
        self._act_del_row.setEnabled((not busy) and editable)
        self._act_copy_rows.setEnabled((not busy) and has_db)
        self._act_paste_rows.setEnabled((not busy) and editable)
        self._update_navigation_actions()

    def _update_navigation_actions(self) -> None:
        busy = bool(self._active_workers)
        has_db = self._database is not None
        can_back = (not busy) and has_db and self._nav_history.can_go_back
        can_forward = (not busy) and has_db and self._nav_history.can_go_forward
        self._act_nav_back.setEnabled(can_back)
        self._act_nav_forward.setEnabled(can_forward)

        back_target = self._nav_history.peek_back()
        if back_target is not None:
            self._act_nav_back.setToolTip(f"Atrás a {back_target.format_label()} (Alt+Left)")
        else:
            self._act_nav_back.setToolTip("Atrás (Alt+Left)")

        fwd_target = self._nav_history.peek_forward()
        if fwd_target is not None:
            self._act_nav_forward.setToolTip(
                f"Adelante a {fwd_target.format_label()} (Alt+Right)"
            )
        else:
            self._act_nav_forward.setToolTip("Adelante (Alt+Right)")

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

        previous_file = self._current_file
        self._database = result.database
        self._current_file = path
        self._parse_issues = list(result.parse_issues)
        self._undo_stack.clear()
        reloading_same_file = (
            previous_file is not None and previous_file.resolve() == path.resolve()
        )
        if not reloading_same_file:
            self._nav_history.clear()
        self.setWindowTitle(f"{self._config.app_name} — {path.name}")

        self._refresh_sidebar_counts()
        self._apply_issues(result.all_issues)

        target_key = self._current_spec.key if self._current_spec is not None else "ITEMS"
        self.select_table(target_key, record_history=not reloading_same_file)
        if reloading_same_file and self._nav_history.current is not None:
            self._apply_navigation_location(self._nav_history.current)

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
            "Seleccionar carpeta destino para exportar todos los CSV",
            start_dir,
        )
        if selected:
            self.export_csv_directory(Path(selected), show_summary_dialog=True)

    def export_csv_directory(
        self,
        output_dir: Path,
        *,
        show_summary_dialog: bool = False,
    ) -> None:
        """Start exporting all 30 tables to UPPERCASE .csv files in QThreadPool."""
        if self._database is None:
            return
        worker = ExportCsvWorker(self._database, output_dir)
        self._active_workers.add(worker)
        worker.signals.progress.connect(self._on_export_progress)
        worker.signals.finished.connect(
            lambda summary: self._on_export_finished(
                worker, output_dir, summary, show_summary_dialog=show_summary_dialog
            )
        )
        worker.signals.failed.connect(lambda err: self._on_export_failed(worker, err))
        self._progress_bar.setRange(0, 0)
        self._set_busy(True, f"Exportando todos los CSV en '{output_dir}'...")
        self._thread_pool.start(worker)

    def _on_export_progress(self, current: int, total: int, table_key: str) -> None:
        self._progress_bar.setRange(0, total)
        self._progress_bar.setValue(current)
        self.statusBar().showMessage(f"Exportando CSV ({current}/{total}): {table_key}...")

    def _on_export_finished(
        self,
        worker: object,
        output_dir: Path,
        summary: object,
        *,
        show_summary_dialog: bool = False,
    ) -> None:
        self._active_workers.discard(worker)
        self._progress_bar.setRange(0, 0)
        self._table_model.refresh()
        self._refresh_sidebar_counts()

        if isinstance(summary, CsvExportSummary):
            self._last_export_summary = summary
            base_msg = (
                f"Exportados {summary.files_written_count} archivos CSV "
                f"({summary.total_rows} filas) en '{output_dir}'."
            )
            if summary.has_errors:
                err_lines = "\n".join(
                    f"• {tbl}: {msg}" for tbl, msg in summary.errors.items()
                )
                status_msg = f"{base_msg} Con {len(summary.errors)} error(es)."
                self._set_busy(False, status_msg)
                if show_summary_dialog:
                    QMessageBox.warning(
                        self,
                        "Exportación CSV completada con errores",
                        f"{base_msg}\n\nErrores ({len(summary.errors)}):\n{err_lines}",
                    )
            else:
                self._set_busy(False, base_msg)
                if show_summary_dialog:
                    QMessageBox.information(
                        self,
                        "Exportación CSV completada",
                        base_msg,
                    )
            return

        self._set_busy(False, f"Exportación CSV completada en '{output_dir}'.")

    def _on_export_failed(self, worker: object, error_message: str) -> None:
        self._active_workers.discard(worker)
        self._progress_bar.setRange(0, 0)
        self._set_busy(False, f"Error al exportar CSV: {error_message}")
        QMessageBox.critical(self, "Error al exportar CSV", error_message)

    def select_table(self, table_key: str, *, record_history: bool = True) -> None:
        """Select a table by its uppercase key (e.g. 'ITEMS', 'PHRASES')."""
        spec = TABLE_SPECS_BY_KEY.get(table_key)
        if spec is None:
            return
        self._current_spec = spec
        tree_item = self._tree_items_by_key.get(table_key)
        if tree_item is not None and self._sidebar.currentItem() is not tree_item:
            self._sidebar.setCurrentItem(tree_item)

        was_replaying = self._replaying_history
        self._replaying_history = True
        try:
            self._table_model.set_table(self._database, spec)
            self._proxy_model.setFilterFixedString(self._search_input.text())
            self._table_view.resizeColumnsToContents()
        finally:
            self._replaying_history = was_replaying

        if record_history and not self._replaying_history and self._database is not None:
            self._nav_history.visit(NavigationLocation(table_key=table_key))

        self._update_table_header()
        self._update_controls_enabled()

    def _on_table_current_row_changed(
        self,
        current: QModelIndex,
        _previous: QModelIndex,
    ) -> None:
        if (
            self._replaying_history
            or self._database is None
            or self._current_spec is None
            or not current.isValid()
        ):
            return
        src_idx = self._proxy_model.mapToSource(current)
        if not src_idx.isValid():
            return
        row_idx = src_idx.row()
        row_id = get_row_id(self._database, self._current_spec.key, row_idx)
        self._nav_history.visit(
            NavigationLocation(
                table_key=self._current_spec.key,
                row_id=row_id,
                row_index=row_idx,
            ),
            refine_table_stub=True,
        )
        self._update_navigation_actions()

    def _apply_navigation_location(self, location: NavigationLocation) -> bool:
        if self._database is None or location.table_key not in TABLE_SPECS_BY_KEY:
            return False
        was_replaying = self._replaying_history
        self._replaying_history = True
        try:
            self.select_table(location.table_key, record_history=False)
            resolved_row = resolve_location_row(self._database, location)
            if resolved_row is not None and 0 <= resolved_row < self._table_model.rowCount():
                src_idx = self._table_model.index(resolved_row, 0)
                proxy_idx = self._proxy_model.mapFromSource(src_idx)
                if not proxy_idx.isValid() and self._search_input.text():
                    self._search_input.clear()
                self._select_source_rows([resolved_row])
        finally:
            self._replaying_history = was_replaying
        self._update_navigation_actions()
        return True

    def navigate_back(self) -> bool:
        """Navigate to the previous location in the Back history stack."""
        if self._database is None:
            return False
        target = self._nav_history.go_back()
        if target is None:
            self._update_navigation_actions()
            return False
        applied = self._apply_navigation_location(target)
        if applied:
            self.statusBar().showMessage(f"Atrás → {target.format_label()}.")
        return applied

    def navigate_forward(self) -> bool:
        """Navigate to the next location in the Forward history stack."""
        if self._database is None:
            return False
        target = self._nav_history.go_forward()
        if target is None:
            self._update_navigation_actions()
            return False
        applied = self._apply_navigation_location(target)
        if applied:
            self.statusBar().showMessage(f"Adelante → {target.format_label()}.")
        return applied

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
            self._validation_summary_label.setProperty("state", "ok")
        elif err_count > 0:
            self._validation_summary_label.setText(
                f"{err_count} error(es), {warn_count} advertencia(s)"
            )
            self._validation_summary_label.setProperty("state", "error")
        else:
            self._validation_summary_label.setText(f"0 errores, {warn_count} advertencia(s)")
            self._validation_summary_label.setProperty("state", "warning")
        self._refresh_widget_style(self._validation_summary_label)

    def _on_database_mutated(self) -> None:
        self._refresh_sidebar_counts()
        self._update_table_header()
        self.revalidate()

    def _on_edit_error(self, message: str) -> None:
        self.statusBar().showMessage(message)

    def _selected_source_rows(self) -> list[int]:
        sel_model = self._table_view.selectionModel()
        if sel_model is None:
            return []
        source_rows = sorted(
            {
                self._proxy_model.mapToSource(proxy_idx).row()
                for proxy_idx in sel_model.selectedRows()
                if proxy_idx.isValid()
            }
        )
        if not source_rows:
            current = self._table_view.currentIndex()
            if current.isValid():
                source_rows = [self._proxy_model.mapToSource(current).row()]
        return source_rows

    def _select_source_rows(self, source_rows: list[int]) -> None:
        sel_model = self._table_view.selectionModel()
        if sel_model is None or not source_rows:
            return
        sel_model.clearSelection()
        first_proxy: QModelIndex | None = None
        for row_idx in source_rows:
            if not (0 <= row_idx < self._table_model.rowCount()):
                continue
            src_idx = self._table_model.index(row_idx, 0)
            proxy_idx = self._proxy_model.mapFromSource(src_idx)
            if proxy_idx.isValid():
                if first_proxy is None:
                    first_proxy = proxy_idx
                sel_model.select(
                    proxy_idx,
                    QItemSelectionModel.SelectionFlag.Select
                    | QItemSelectionModel.SelectionFlag.Rows,
                )
        if first_proxy is not None:
            sel_model.setCurrentIndex(first_proxy, QItemSelectionModel.SelectionFlag.NoUpdate)
            self._table_view.scrollTo(first_proxy)

    def _on_rows_command_applied(self, table_key: str, highlight_rows: list[int]) -> None:
        if self._current_spec is None or self._current_spec.key != table_key:
            self.select_table(table_key)
        else:
            self._table_model.refresh()
        self._refresh_sidebar_counts()
        self._update_table_header()
        self.revalidate()
        if highlight_rows:
            self._select_source_rows(highlight_rows)

    def _active_column_bindings(self) -> list[ColumnBinding]:
        return [
            ColumnBinding(header=col.header, getter=col.getter, setter=col.setter)
            for col in self._table_model.columns
        ]

    def copy_selected_rows(self) -> bool:
        """Copy the currently selected row(s) to the system clipboard as TSV + JSON."""
        if self._database is None or self._current_spec is None:
            return False
        source_rows = self._selected_source_rows()
        if not source_rows:
            self.statusBar().showMessage("Selecciona al menos una fila para copiar.")
            return False

        row_objects = [
            row_obj
            for pos in source_rows
            if (row_obj := self._table_model.row_at(pos)) is not None
        ]
        if not row_objects:
            return False

        serialized = serialize_rows(
            self._database,
            self._current_spec.key,
            self._active_column_bindings(),
            row_objects,
        )
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return False
        mime = QMimeData()
        mime.setText(serialized.tsv_text)
        mime.setData(CLIPBOARD_MIME_TYPE, QByteArray(serialized.json_payload.encode("utf-8")))
        clipboard.setMimeData(mime)
        self.statusBar().showMessage(
            f"Copiada(s) {len(row_objects)} fila(s) de {self._current_spec.key}."
        )
        return True

    def paste_rows(self) -> bool:
        """Paste validated row(s) from the clipboard into the active editable table."""
        if (
            self._database is None
            or self._current_spec is None
            or self._current_spec.table_attr is None
            or self._current_spec.default_row_factory is None
        ):
            return False

        clipboard = QApplication.clipboard()
        if clipboard is None:
            return False
        mime = clipboard.mimeData()
        if mime is None:
            self.statusBar().showMessage("El portapapeles está vacío.")
            return False

        json_payload: str | None = None
        if mime.hasFormat(CLIPBOARD_MIME_TYPE):
            raw_bytes = bytes(mime.data(CLIPBOARD_MIME_TYPE).data())
            json_payload = raw_bytes.decode("utf-8", errors="replace")
        tsv_text = mime.text() if mime.hasText() else None

        try:
            new_rows = build_rows_from_clipboard(
                self._database,
                self._current_spec.key,
                self._active_column_bindings(),
                self._current_spec.default_row_factory,
                json_payload=json_payload,
                tsv_text=tsv_text,
            )
        except RowClipboardError as exc:
            self.statusBar().showMessage(f"No se pudo pegar: {exc}")
            return False

        selected_rows = self._selected_source_rows()
        preferred_pos = (selected_rows[-1] + 1) if selected_rows else None
        insert_pos = compute_insert_position(
            self._database,
            self._current_spec.table_attr,
            preferred_pos,
            before_last_sentinel=True,
        )
        cmd = InsertRowsCommand(
            db=self._database,
            table_key=self._current_spec.key,
            table_attr=self._current_spec.table_attr,
            position=insert_pos,
            rows_to_insert=new_rows,
            on_after_change=self._on_rows_command_applied,
            description=f"Pegar {len(new_rows)} fila(s) en {self._current_spec.key}",
        )
        self._undo_stack.push(cmd)
        self.statusBar().showMessage(
            f"Pegada(s) {len(new_rows)} fila(s) en {self._current_spec.key}."
        )
        return True

    def navigate_to_reference(self, target: ReferenceTarget) -> bool:
        """Jump to the target table and select the exact referenced row if it exists."""
        if not target.exists or target.row_index is None:
            self.statusBar().showMessage(
                f"Referencia no encontrada: {target.target_table} → {target.lookup_id}."
            )
            return False

        if target.target_table not in TABLE_SPECS_BY_KEY or self._database is None:
            return False

        dest = NavigationLocation(
            table_key=target.target_table,
            row_id=target.lookup_id,
            row_index=target.row_index,
        )
        self._nav_history.visit(dest)
        if self._apply_navigation_location(dest):
            self.statusBar().showMessage(
                f"Navegado a {target.target_table}: {target.display_value}."
            )
            return True
        return False

    def open_list_editor_for_index(self, proxy_idx: QModelIndex) -> bool:
        """Open the searchable, reorderable list editor dialog for an editable list cell."""
        if not proxy_idx.isValid() or self._database is None or self._current_spec is None:
            return False
        src_idx = self._proxy_model.mapToSource(proxy_idx)
        if not (self._table_model.flags(src_idx) & Qt.ItemFlag.ItemIsEditable):
            return False

        list_options = self._table_model.data(src_idx, COLUMN_LIST_OPTIONS_ROLE)
        if not isinstance(list_options, list):
            return False
        target_table = str(
            self._table_model.data(src_idx, COLUMN_LIST_TARGET_ROLE) or "REFERENCIAS"
        )
        col_header = self._table_model.column_header(src_idx.column()) or "Lista"
        raw_text = str(self._table_model.data(src_idx, Qt.ItemDataRole.EditRole) or "")
        current_tokens = [tok.strip() for tok in raw_text.split(",") if tok.strip()]

        dialog = ReferenceListEditorDialog(
            title=f"Editar {self._current_spec.key}.{col_header} ({target_table})",
            target_table=target_table,
            available_options=list_options,
            selected_values=current_tokens,
            parent=self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            joined = ", ".join(dialog.selected_values())
            return self._table_model.setData(src_idx, joined, Qt.ItemDataRole.EditRole)
        return False

    def build_context_menu_for_index(self, proxy_idx: QModelIndex) -> QMenu:
        """Build the context menu for a table cell, including list editor & 'Ir a...' actions."""
        menu = QMenu(self)

        if (
            self._database is not None
            and self._current_spec is not None
            and proxy_idx.isValid()
        ):
            src_idx = self._proxy_model.mapToSource(proxy_idx)
            col_header = self._table_model.column_header(src_idx.column())
            cell_text = str(self._table_model.data(src_idx, Qt.ItemDataRole.DisplayRole) or "")

            added_top_section = False
            list_options = self._table_model.data(src_idx, COLUMN_LIST_OPTIONS_ROLE)
            if isinstance(list_options, list) and (
                self._table_model.flags(src_idx) & Qt.ItemFlag.ItemIsEditable
            ):
                target_table = str(
                    self._table_model.data(src_idx, COLUMN_LIST_TARGET_ROLE) or "LISTA"
                )
                edit_list_action = menu.addAction(f"Editar lista ({target_table})...")
                edit_list_action.triggered.connect(
                    lambda _checked=False, idx=proxy_idx: self.open_list_editor_for_index(idx)
                )
                added_top_section = True

            if col_header is not None:
                targets = resolve_cell_references(
                    self._database,
                    self._current_spec.key,
                    col_header,
                    cell_text,
                )
                if targets:
                    container: QMenu = menu
                    if len(targets) > 4:
                        container = menu.addMenu("Ir a...")
                    for target in targets:
                        if target.exists:
                            label = f"Ir a {target.target_table}: {target.display_value}"
                            action = container.addAction(label)
                            action.triggered.connect(
                                lambda _checked=False, t=target: self.navigate_to_reference(t)
                            )
                        else:
                            label = (
                                f"Ir a {target.target_table}: {target.display_value} "
                                "(no encontrado)"
                            )
                            action = container.addAction(label)
                            action.setEnabled(False)
                    added_top_section = True

            if added_top_section:
                menu.addSeparator()

        menu.addAction(self._act_copy_rows)
        menu.addAction(self._act_paste_rows)
        menu.addSeparator()
        menu.addAction(self._act_add_row)
        menu.addAction(self._act_del_row)
        return menu

    def _on_table_context_menu(self, pos: QPoint) -> None:
        proxy_idx = self._table_view.indexAt(pos)
        if proxy_idx.isValid():
            sel_model = self._table_view.selectionModel()
            if sel_model is not None and not sel_model.isRowSelected(
                proxy_idx.row(), QModelIndex()
            ):
                self._table_view.selectRow(proxy_idx.row())
                self._table_view.setCurrentIndex(proxy_idx)
        menu = self.build_context_menu_for_index(proxy_idx)
        viewport = self._table_view.viewport()
        if viewport is not None:
            menu.exec(viewport.mapToGlobal(pos))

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
        insert_pos = compute_insert_position(
            self._database,
            self._current_spec.table_attr,
            None,
            before_last_sentinel=True,
        )
        cmd = InsertRowsCommand(
            db=self._database,
            table_key=self._current_spec.key,
            table_attr=self._current_spec.table_attr,
            position=insert_pos,
            rows_to_insert=[new_row],
            on_after_change=self._on_rows_command_applied,
            description=f"Añadir fila en {self._current_spec.key}",
        )
        self._undo_stack.push(cmd)
        self.statusBar().showMessage(f"Fila añadida en {self._current_spec.key}.")

    def delete_selected_row(self) -> None:
        """Delete the currently selected row(s) from the active editable table."""
        if (
            self._database is None
            or self._current_spec is None
            or self._current_spec.table_attr is None
        ):
            return
        source_rows = self._selected_source_rows()
        if not source_rows:
            self.statusBar().showMessage("Selecciona al menos una fila para eliminar.")
            return
        cmd = DeleteRowsCommand(
            db=self._database,
            table_key=self._current_spec.key,
            table_attr=self._current_spec.table_attr,
            positions=source_rows,
            on_after_change=self._on_rows_command_applied,
        )
        self._undo_stack.push(cmd)
        self.statusBar().showMessage(
            f"Eliminada(s) {len(source_rows)} fila(s) en {self._current_spec.key}."
        )

    def _on_issue_clicked(self, index: QModelIndex) -> None:
        issue = self._issues_model.issue_at(index.row())
        if issue is None or issue.table not in TABLE_SPECS_BY_KEY or self._database is None:
            return
        row_id = (
            get_row_id(self._database, issue.table, issue.row_index)
            if issue.row_index is not None
            else None
        )
        dest = NavigationLocation(
            table_key=issue.table,
            row_id=row_id,
            row_index=issue.row_index,
        )
        self._nav_history.visit(dest)
        self._apply_navigation_location(dest)

