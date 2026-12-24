"""Main PySide6 desktop window for Fifth Room Tooling."""

from collections.abc import Sequence
from dataclasses import dataclass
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
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QKeySequence, QUndoStack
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
    QStackedWidget,
    QStatusBar,
    QTabBar,
    QTableView,
    QTabWidget,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fifth_room_tooling.config import AppConfig, get_default_config
from fifth_room_tooling.domain.models import Action, GameDatabase, Sound
from fifth_room_tooling.domain.types import ValidationIssue, ValidationSeverity
from fifth_room_tooling.io.csv_exporter import CsvExportSummary
from fifth_room_tooling.services.action_quick_create_service import (
    ACTION_TYPE_DESPAWN,
    ACTION_TYPE_EARN_ITEM,
    ACTION_TYPE_SPAWN,
    build_event_action,
    build_item_despawn_action,
    build_item_obtain_action,
    build_item_spawn_action,
    build_item_trigger_animation_action,
    build_sound_action,
    get_animation_trigger_ids,
    has_event_action,
    has_item_action,
    is_item_pickable,
)
from fifth_room_tooling.services.database_service import (
    LoadResult,
    compute_insert_position,
    validate_database,
)
from fifth_room_tooling.services.dialog_option_service import (
    DialogOptionEditPayload,
    build_associated_sound,
    derive_associated_sound_id,
    sound_exists,
)
from fifth_room_tooling.services.navigation_service import (
    NavigationHistory,
    NavigationLocation,
    resolve_location_row,
)
from fifth_room_tooling.services.reference_graph_service import (
    EntityKey,
    ReferenceGraphIndex,
    ReferenceUsage,
    find_references_to,
    is_referencable_table,
    is_sentinel_id,
    normalize_entity_key,
)
from fifth_room_tooling.services.reference_service import (
    ReferenceTarget,
    find_row_index_by_id,
    get_affected_table_keys,
    get_derived_dependent_table_keys,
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
from fifth_room_tooling.ui.commands import (
    ApplyDialogOptionEditCommand,
    CreateAssociatedSoundCommand,
    DeleteRowsCommand,
    InsertRowsCommand,
)
from fifth_room_tooling.ui.delegates import TypedComboBoxDelegate
from fifth_room_tooling.ui.dialog_option_editor import DialogOptionEditorDialog
from fifth_room_tooling.ui.list_editor_dialog import ReferenceListEditorDialog
from fifth_room_tooling.ui.models import (
    COLUMN_LIST_OPTIONS_ROLE,
    COLUMN_LIST_TARGET_ROLE,
    COLUMN_OPTIONS_ROLE,
    SORT_ROLE,
    DatabaseTableModel,
    ValidationIssuesModel,
)
from fifth_room_tooling.ui.reference_map_window import ReferenceMapWindow
from fifth_room_tooling.ui.reference_results_tab import ReferenceResultsTab
from fifth_room_tooling.ui.table_specs import (
    TABLE_SPECS,
    TABLE_SPECS_BY_KEY,
    TableSpec,
    get_table_rows,
)
from fifth_room_tooling.ui.theme import ThemeName, ThemeTokens, apply_theme, get_theme_tokens
from fifth_room_tooling.ui.workers import ExportCsvWorker, LoadCsvDirWorker, LoadWorkbookWorker


@dataclass
class _CachedTablePage:
    """Cached Qt MVC bundle for a single table so navigating back avoids recreation."""

    spec: TableSpec
    model: DatabaseTableModel
    proxy: QSortFilterProxyModel
    view: QTableView
    delegate: TypedComboBoxDelegate
    filter_text: str = ""
    dirty_structure: bool = False
    dirty_references: bool = False
    cache_version: int = 1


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
        self._table_pages: dict[str, _CachedTablePage] = {}
        self._reference_tabs: dict[EntityKey, ReferenceResultsTab] = {}
        self._reference_map_windows: list[ReferenceMapWindow] = []
        self._reference_graph_index: ReferenceGraphIndex | None = None

        self._empty_table_model = DatabaseTableModel(self, theme_tokens=self._theme_tokens)
        self._empty_table_model.set_undo_stack(self._undo_stack)
        self._empty_table_model.edit_error.connect(self._on_edit_error)

        self._empty_proxy_model = QSortFilterProxyModel(self)
        self._empty_proxy_model.setSourceModel(self._empty_table_model)
        self._empty_proxy_model.setSortRole(SORT_ROLE)
        self._empty_proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._empty_proxy_model.setFilterKeyColumn(-1)

        self._table_model: DatabaseTableModel = self._empty_table_model
        self._proxy_model: QSortFilterProxyModel = self._empty_proxy_model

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

    @property
    def bottom_tabs(self) -> QTabWidget:
        """Expose the bottom tool tabs (Validation + Find All References)."""
        return self._bottom_tabs

    @property
    def reference_tabs(self) -> dict[EntityKey, ReferenceResultsTab]:
        """Expose currently open Find All References tabs keyed by canonical EntityKey."""
        return dict(self._reference_tabs)

    @property
    def reference_map_windows(self) -> list[ReferenceMapWindow]:
        """Expose currently open 2D Reference Map windows."""
        return list(self._reference_map_windows)

    def cached_table_keys(self) -> set[str]:
        """Return the set of table keys currently cached as reusable Qt pages."""
        return set(self._table_pages.keys())

    def is_table_cache_dirty(self, table_key: str) -> bool:
        """Return True if a cached table page is marked to renew its cache on next access."""
        page = self._table_pages.get(table_key)
        if page is None:
            return False
        return page.dirty_structure or page.dirty_references

    def table_cache_version(self, table_key: str) -> int:
        """Return the monotonic renewal version for a cached table page (0 if uncached)."""
        page = self._table_pages.get(table_key)
        return page.cache_version if page is not None else 0

    def set_theme(self, theme: ThemeName) -> None:
        """Apply a Fifth Room Studio visual theme to the app and update model colors."""
        self._theme_name = theme
        app = QApplication.instance()
        if isinstance(app, QApplication):
            self._theme_tokens = apply_theme(app, theme)
        else:
            self._theme_tokens = get_theme_tokens(theme)

        self._empty_table_model.set_theme_tokens(self._theme_tokens)
        for page in self._table_pages.values():
            page.model.set_theme_tokens(self._theme_tokens)
        self._issues_model.set_theme_tokens(self._theme_tokens)
        for map_win in list(self._reference_map_windows):
            map_win.set_theme_tokens(self._theme_tokens)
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

        self._act_open_csv = QAction("Abrir carpeta CSV...", self)
        self._act_open_csv.setShortcut("Ctrl+Shift+O")
        self._act_open_csv.setToolTip(
            "Importar todas las tablas desde una carpeta de archivos .csv (Ctrl+Shift+O)"
        )
        self._act_open_csv.triggered.connect(self._prompt_open_csv_dir)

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
        file_menu.addAction(self._act_open_csv)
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
        toolbar.addAction(self._act_open_csv)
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
        self._table_title_label = QLabel(
            "Abre un archivo .xlsx o una carpeta CSV para comenzar.", self
        )
        self._table_title_label.setObjectName("tableTitleLabel")
        self._table_info_label = QLabel("", self)
        self._table_info_label.setObjectName("tableInfoLabel")
        header_row.addWidget(self._table_title_label)
        header_row.addStretch()
        header_row.addWidget(self._table_info_label)
        table_layout.addLayout(header_row)

        self._table_stack = QStackedWidget(self)
        self._empty_table_view, self._empty_table_delegate = self._configure_table_view(
            self._empty_proxy_model
        )
        self._table_stack.addWidget(self._empty_table_view)
        self._table_view: QTableView = self._empty_table_view
        self._table_delegate: TypedComboBoxDelegate = self._empty_table_delegate
        table_layout.addWidget(self._table_stack)
        right_splitter.addWidget(table_container)

        # Bottom tool panel: tabbed Validation + Find All References (Visual Studio style)
        self._bottom_tabs = QTabWidget(self)
        self._bottom_tabs.setObjectName("bottomToolTabs")
        self._bottom_tabs.setTabsClosable(True)
        self._bottom_tabs.setDocumentMode(True)
        self._bottom_tabs.tabCloseRequested.connect(self._on_bottom_tab_close_requested)

        val_container = QWidget(self._bottom_tabs)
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

        self._bottom_tabs.addTab(val_container, "Validación")
        tab_bar = self._bottom_tabs.tabBar()
        tab_bar.setTabButton(0, QTabBar.ButtonPosition.RightSide, None)
        tab_bar.setTabButton(0, QTabBar.ButtonPosition.LeftSide, None)
        right_splitter.addWidget(self._bottom_tabs)

        right_splitter.setStretchFactor(0, 3)
        right_splitter.setStretchFactor(1, 1)

        main_splitter.addWidget(right_splitter)
        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 4)

        outer_layout.addWidget(main_splitter)
        self.setCentralWidget(central_wrapper)

    def _configure_table_view(
        self,
        proxy_model: QSortFilterProxyModel,
    ) -> tuple[QTableView, TypedComboBoxDelegate]:
        view = QTableView(self._table_stack)
        view.setObjectName("mainTableView")
        view.setModel(proxy_model)
        delegate = TypedComboBoxDelegate(view)
        view.setItemDelegate(delegate)
        view.setAlternatingRowColors(True)
        view.setSortingEnabled(True)
        view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        view.customContextMenuRequested.connect(self._on_table_context_menu)
        view.clicked.connect(lambda idx, v=view: self._on_table_cell_clicked(v, idx))
        sel_model = view.selectionModel()
        if sel_model is not None:
            sel_model.currentRowChanged.connect(
                lambda cur, prev, v=view: self._on_table_current_row_changed(v, cur, prev)
            )
        header = view.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setResizeContentsPrecision(100)
        view.verticalHeader().setDefaultSectionSize(28)
        return view, delegate

    def _create_table_page(self, spec: TableSpec) -> _CachedTablePage:
        assert self._database is not None
        model = DatabaseTableModel(self, theme_tokens=self._theme_tokens)
        model.set_undo_stack(self._undo_stack)
        model.database_mutated.connect(lambda key=spec.key: self._on_database_mutated(key))
        model.edit_error.connect(self._on_edit_error)
        model.set_table(self._database, spec)

        proxy = QSortFilterProxyModel(self)
        proxy.setSourceModel(model)
        proxy.setSortRole(SORT_ROLE)
        proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        proxy.setFilterKeyColumn(-1)

        view, delegate = self._configure_table_view(proxy)
        self._table_stack.addWidget(view)
        view.resizeColumnsToContents()

        return _CachedTablePage(
            spec=spec,
            model=model,
            proxy=proxy,
            view=view,
            delegate=delegate,
        )

    def _clear_table_cache(self) -> None:
        self._table_stack.setCurrentWidget(self._empty_table_view)
        self._table_model = self._empty_table_model
        self._proxy_model = self._empty_proxy_model
        self._table_view = self._empty_table_view
        self._table_delegate = self._empty_table_delegate

        for page in self._table_pages.values():
            self._table_stack.removeWidget(page.view)
            page.view.deleteLater()
            page.proxy.deleteLater()
            page.model.deleteLater()
        self._table_pages.clear()

    def _on_table_cell_clicked(self, view: QTableView, proxy_idx: QModelIndex) -> None:
        if (
            view is not self._table_view
            or self._database is None
            or not proxy_idx.isValid()
            or QApplication.keyboardModifiers() != Qt.KeyboardModifier.NoModifier
        ):
            return
        if not (proxy_idx.flags() & Qt.ItemFlag.ItemIsEditable):
            return
        options = proxy_idx.data(COLUMN_OPTIONS_ROLE)
        if isinstance(options, list):
            view.edit(proxy_idx)

    def invalidate_affected_table_caches(
        self,
        source_table_key: str,
        *,
        structural: bool = False,
    ) -> set[str]:
        """Renew or mark dirty cached Qt views affected by a mutation in `source_table_key`."""
        affected = get_affected_table_keys(source_table_key)
        derived_struct = get_derived_dependent_table_keys(source_table_key)
        current_key = self._current_spec.key if self._current_spec is not None else None
        renewed_or_marked: set[str] = set()

        for table_key in affected:
            page = self._table_pages.get(table_key)
            if page is None:
                continue
            needs_structural = (
                table_key == source_table_key and structural
            ) or table_key in derived_struct
            if table_key == current_key:
                if needs_structural:
                    page.model.refresh()
                else:
                    page.model.invalidate_reference_cache(emit_signal=True)
                page.dirty_structure = False
                page.dirty_references = False
                page.cache_version += 1
            else:
                page.model.invalidate_reference_cache(emit_signal=False)
                if needs_structural:
                    page.dirty_structure = True
                else:
                    page.dirty_references = True
            renewed_or_marked.add(table_key)

        return renewed_or_marked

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
        self._act_open_csv.setEnabled(not busy)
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
        self._act_open_csv.setEnabled(not busy)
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
            self._act_nav_forward.setToolTip(f"Adelante a {fwd_target.format_label()} (Alt+Right)")
        else:
            self._act_nav_forward.setToolTip("Adelante (Alt+Right)")

    def _dialog_start_dir(self) -> str:
        if self._current_file is None:
            return str(self._config.samples_dir)
        if self._current_file.is_dir():
            return str(self._current_file)
        return str(self._current_file.parent)

    def _prompt_open_excel(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir libro Excel de Fifth Room",
            self._dialog_start_dir(),
            "Excel Workbooks (*.xlsx);;Todos los archivos (*)",
        )
        if selected:
            self.open_excel_file(Path(selected))

    def _prompt_open_csv_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Seleccionar carpeta con archivos CSV de Fifth Room",
            self._dialog_start_dir(),
        )
        if selected:
            self.open_csv_directory(Path(selected))

    def open_excel_file(self, path: Path) -> None:
        """Start loading an .xlsx file asynchronously in QThreadPool."""
        worker = LoadWorkbookWorker(path)
        self._active_workers.add(worker)
        worker.signals.finished.connect(
            lambda result: self._on_load_finished(worker, path, result, source_kind="Excel")
        )
        worker.signals.failed.connect(
            lambda err: self._on_load_failed(worker, path, err, source_kind="Excel")
        )
        self._set_busy(True, f"Cargando '{path.name}' en segundo plano...")
        self._thread_pool.start(worker)

    def open_csv_directory(self, directory: Path) -> None:
        """Start loading a directory of exported UPPERCASE .csv files asynchronously."""
        worker = LoadCsvDirWorker(directory)
        self._active_workers.add(worker)
        worker.signals.finished.connect(
            lambda result: self._on_load_finished(worker, directory, result, source_kind="CSV")
        )
        worker.signals.failed.connect(
            lambda err: self._on_load_failed(worker, directory, err, source_kind="CSV")
        )
        self._set_busy(True, f"Importando CSVs desde '{directory.name}' en segundo plano...")
        self._thread_pool.start(worker)

    def _on_load_finished(
        self,
        worker: object,
        path: Path,
        result: object,
        *,
        source_kind: str = "Excel",
    ) -> None:
        self._active_workers.discard(worker)
        if not isinstance(result, LoadResult):
            self._set_busy(False, "Error interno al recibir resultado de carga.")
            return

        previous_file = self._current_file
        self._clear_table_cache()
        self._close_all_reference_tools()
        self._reference_graph_index = None
        self._database = result.database
        self._current_file = path
        self._parse_issues = list(result.parse_issues)
        self._undo_stack.clear()
        reloading_same_file = (
            previous_file is not None and previous_file.resolve() == path.resolve()
        )
        if not reloading_same_file:
            self._nav_history.clear()
        title_suffix = f"{path.name} (CSV)" if source_kind == "CSV" else path.name
        self.setWindowTitle(f"{self._config.app_name} — {title_suffix}")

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
            f"Cargado '{title_suffix}': {err_count} error(es), {warn_count} advertencia(s).",
        )

    def _on_load_failed(
        self,
        worker: object,
        path: Path,
        error_message: str,
        *,
        source_kind: str = "Excel",
    ) -> None:
        self._active_workers.discard(worker)
        self._set_busy(False, f"Error al cargar '{path.name}': {error_message}")
        QMessageBox.critical(self, f"Error al importar {source_kind}", error_message)

    def _prompt_export_csv(self) -> None:
        if self._database is None:
            return
        start_dir = self._dialog_start_dir() if self._current_file is not None else ""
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
                err_lines = "\n".join(f"• {tbl}: {msg}" for tbl, msg in summary.errors.items())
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
        """Select a table by its uppercase key (e.g. 'ITEMS', 'PHRASES'), using Qt cache."""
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
            if self._database is None:
                self._table_stack.setCurrentWidget(self._empty_table_view)
                self._table_model = self._empty_table_model
                self._proxy_model = self._empty_proxy_model
                self._table_view = self._empty_table_view
                self._table_delegate = self._empty_table_delegate
            else:
                page = self._table_pages.get(table_key)
                if page is None:
                    page = self._create_table_page(spec)
                    self._table_pages[table_key] = page
                else:
                    if len(get_table_rows(self._database, spec)) != page.model.rowCount():
                        page.dirty_structure = True
                    if page.dirty_structure:
                        page.model.refresh()
                        page.dirty_structure = False
                        page.dirty_references = False
                        page.cache_version += 1
                    elif page.dirty_references:
                        page.model.invalidate_reference_cache(emit_signal=True)
                        page.dirty_references = False
                        page.cache_version += 1

                self._table_model = page.model
                self._proxy_model = page.proxy
                self._table_view = page.view
                self._table_delegate = page.delegate
                self._table_stack.setCurrentWidget(page.view)

                current_filter = self._search_input.text()
                if page.filter_text != current_filter:
                    page.proxy.setFilterFixedString(current_filter)
                    page.filter_text = current_filter
        finally:
            self._replaying_history = was_replaying

        if record_history and not self._replaying_history and self._database is not None:
            self._nav_history.visit(NavigationLocation(table_key=table_key))

        self._update_table_header()
        self._update_controls_enabled()

    def _on_table_current_row_changed(
        self,
        view: QTableView,
        current: QModelIndex,
        _previous: QModelIndex,
    ) -> None:
        if (
            view is not self._table_view
            or self._replaying_history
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
        if self._current_spec is not None:
            page = self._table_pages.get(self._current_spec.key)
            if page is not None:
                page.filter_text = text
        self._update_table_header()

    def _update_table_header(self) -> None:
        if self._database is None or self._current_spec is None:
            self._table_title_label.setText(
                "Abre un archivo .xlsx o una carpeta CSV para comenzar."
            )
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

    def _on_database_mutated(self, table_key: str | None = None) -> None:
        self._reference_graph_index = None
        effective_key = (
            table_key
            if table_key is not None
            else (self._current_spec.key if self._current_spec is not None else None)
        )
        if effective_key is not None:
            self.invalidate_affected_table_caches(effective_key, structural=False)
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
        self._reference_graph_index = None
        self.invalidate_affected_table_caches(table_key, structural=True)
        if self._current_spec is None or self._current_spec.key != table_key:
            self.select_table(table_key)
        self._refresh_sidebar_counts()
        self._update_table_header()
        self.revalidate()
        if highlight_rows:
            self._select_source_rows(highlight_rows)

    def _on_multi_table_command_applied(
        self,
        affected_tables: Sequence[str],
        focus_table: str,
        highlight_rows: list[int],
    ) -> None:
        self._reference_graph_index = None
        for table_key in affected_tables:
            self.invalidate_affected_table_caches(table_key, structural=True)
        if self._current_spec is None or self._current_spec.key != focus_table:
            self.select_table(focus_table)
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
            row_obj for pos in source_rows if (row_obj := self._table_model.row_at(pos)) is not None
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

    def _on_bottom_tab_close_requested(self, index: int) -> None:
        if index <= 0:
            return
        widget = self._bottom_tabs.widget(index)
        if isinstance(widget, ReferenceResultsTab):
            self._reference_tabs.pop(widget.target, None)
        self._bottom_tabs.removeTab(index)
        if widget is not None:
            widget.deleteLater()

    def _close_all_reference_tools(self) -> None:
        for idx in range(self._bottom_tabs.count() - 1, 0, -1):
            widget = self._bottom_tabs.widget(idx)
            self._bottom_tabs.removeTab(idx)
            if widget is not None:
                widget.deleteLater()
        self._reference_tabs.clear()

        for map_win in list(self._reference_map_windows):
            map_win.close()
        self._reference_map_windows.clear()

    def _get_or_build_reference_graph_index(self) -> ReferenceGraphIndex | None:
        if self._database is None:
            return None
        if self._reference_graph_index is None:
            self._reference_graph_index = ReferenceGraphIndex(self._database)
        return self._reference_graph_index

    def search_references_for(self, target: EntityKey) -> ReferenceResultsTab | None:
        """Open or refresh a Visual Studio-style tab listing all references to `target`."""
        if self._database is None:
            return None
        canonical = normalize_entity_key(target.table_key, target.entity_id)
        if not canonical.entity_id:
            return None

        usages = find_references_to(self._database, canonical.table_key, canonical.entity_id)
        tab_title = f"Referencias: {canonical.entity_id} ({len(usages)})"
        existing = self._reference_tabs.get(canonical)
        if existing is not None:
            existing.set_usages(usages)
            tab_idx = self._bottom_tabs.indexOf(existing)
            if tab_idx >= 0:
                self._bottom_tabs.setTabText(tab_idx, tab_title)
                self._bottom_tabs.setCurrentIndex(tab_idx)
            self.statusBar().showMessage(
                f"Referencias a {canonical.format_label()}: {len(usages)} coincidencia(s)."
            )
            return existing

        tab = ReferenceResultsTab(canonical, usages, self._bottom_tabs)
        tab.usage_activated.connect(self.navigate_to_reference_usage)
        tab.open_map_requested.connect(self.open_reference_map)
        tab.refresh_requested.connect(self.search_references_for)
        self._reference_tabs[canonical] = tab
        tab_idx = self._bottom_tabs.addTab(tab, tab_title)
        self._bottom_tabs.setCurrentIndex(tab_idx)
        self.statusBar().showMessage(
            f"Referencias a {canonical.format_label()}: {len(usages)} coincidencia(s)."
        )
        return tab

    def navigate_to_reference_usage(self, usage: ReferenceUsage) -> bool:
        """Navigate to the source table and row reported by a ReferenceUsage."""
        if self._database is None or usage.source_table not in TABLE_SPECS_BY_KEY:
            return False
        dest = NavigationLocation(
            table_key=usage.source_table,
            row_id=usage.source_id or None,
            row_index=usage.source_row_index,
        )
        self._nav_history.visit(dest)
        if self._apply_navigation_location(dest):
            self.statusBar().showMessage(
                f"Navegado a {usage.source_table}: {usage.source_id} ({usage.column_header})."
            )
            return True
        return False

    def navigate_to_entity(self, entity: EntityKey) -> bool:
        """Navigate to an EntityKey in its owning table and bring MainWindow forward."""
        if self._database is None:
            return False
        canonical = normalize_entity_key(entity.table_key, entity.entity_id)
        if canonical.table_key not in TABLE_SPECS_BY_KEY:
            return False
        row_idx = find_row_index_by_id(self._database, canonical.table_key, canonical.entity_id)
        if row_idx is None:
            self.statusBar().showMessage(
                f"Elemento no encontrado en BD: {canonical.format_label()}."
            )
            return False
        dest = NavigationLocation(
            table_key=canonical.table_key,
            row_id=canonical.entity_id,
            row_index=row_idx,
        )
        self._nav_history.visit(dest)
        if self._apply_navigation_location(dest):
            self.raise_()
            self.activateWindow()
            self.statusBar().showMessage(f"Navegado a {canonical.format_label()}.")
            return True
        return False

    def open_reference_map(self, root: EntityKey) -> ReferenceMapWindow | None:
        """Open a new 2D interactive Reference Map window rooted at `root`."""
        if self._database is None:
            return None
        canonical = normalize_entity_key(root.table_key, root.entity_id)
        if not canonical.entity_id:
            return None
        graph_index = self._get_or_build_reference_graph_index()
        map_win = ReferenceMapWindow(
            self._database,
            canonical,
            graph_index=graph_index,
            theme_tokens=self._theme_tokens,
            parent=self,
        )
        map_win.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        map_win.navigate_requested.connect(self.navigate_to_entity)
        map_win.find_references_requested.connect(self.search_references_for)
        map_win.destroyed.connect(lambda _obj=None, w=map_win: self._on_reference_map_closed(w))
        self._reference_map_windows.append(map_win)
        map_win.show()
        map_win.raise_()
        map_win.activateWindow()
        self.statusBar().showMessage(
            f"Mapa de referencias abierto para {canonical.format_label()}."
        )
        return map_win

    def _on_reference_map_closed(self, map_win: ReferenceMapWindow) -> None:
        if map_win in self._reference_map_windows:
            self._reference_map_windows.remove(map_win)

    def _resolve_searchable_context_entities(
        self,
        src_idx: QModelIndex,
        targets: list[ReferenceTarget],
    ) -> tuple[list[EntityKey], EntityKey | None]:
        """Return `(valid_cell_entities, current_row_entity)` for contextual reference tools."""
        cell_entities: list[EntityKey] = []
        seen: set[EntityKey] = set()
        for target in targets:
            if not target.exists:
                continue
            key = normalize_entity_key(target.target_table, target.lookup_id)
            if key.entity_id and key not in seen:
                seen.add(key)
                cell_entities.append(key)

        row_entity: EntityKey | None = None
        if (
            self._database is not None
            and self._current_spec is not None
            and is_referencable_table(self._current_spec.key)
        ):
            row_id = get_row_id(self._database, self._current_spec.key, src_idx.row())
            if row_id:
                candidate = normalize_entity_key(self._current_spec.key, row_id)
                if candidate.entity_id and candidate not in seen:
                    row_entity = candidate

        return cell_entities, row_entity

    def build_context_menu_for_index(self, proxy_idx: QModelIndex) -> QMenu:
        """Build the context menu for a table cell, including references and map actions."""
        menu = QMenu(self)

        if self._database is not None and self._current_spec is not None and proxy_idx.isValid():
            src_idx = self._proxy_model.mapToSource(proxy_idx)
            col_header = self._table_model.column_header(src_idx.column())
            cell_text = str(self._table_model.data(src_idx, Qt.ItemDataRole.DisplayRole) or "")

            added_top_section = False
            if self._current_spec.key == "DIALOG_OPTIONS" and 0 <= src_idx.row() < len(
                self._database.dialog_options
            ):
                dialog_opt = self._database.dialog_options[src_idx.row()]
                if dialog_opt.option_id.strip() and not is_sentinel_id(dialog_opt.option_id):
                    option_row_idx = src_idx.row()
                    edit_dialog_action = menu.addAction(
                        f"Editar diálogo / frases ({dialog_opt.option_id})..."
                    )
                    edit_dialog_action.triggered.connect(
                        lambda _checked=False, r=option_row_idx: self.open_dialog_option_editor(r)
                    )
                    added_top_section = True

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

            targets: list[ReferenceTarget] = []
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

            cell_entities, row_entity = self._resolve_searchable_context_entities(src_idx, targets)
            if cell_entities or row_entity is not None:
                if added_top_section:
                    menu.addSeparator()
                if len(cell_entities) <= 1:
                    for entity in cell_entities:
                        act_refs = menu.addAction(f"Buscar referencias de {entity.entity_id}")
                        act_refs.triggered.connect(
                            lambda _checked=False, e=entity: self.search_references_for(e)
                        )
                        act_map = menu.addAction(f"Mapa de referencias de {entity.entity_id}")
                        act_map.triggered.connect(
                            lambda _checked=False, e=entity: self.open_reference_map(e)
                        )
                    if row_entity is not None:
                        suffix = " (fila actual)" if cell_entities else ""
                        act_row_refs = menu.addAction(
                            f"Buscar referencias de {row_entity.entity_id}{suffix}"
                        )
                        act_row_refs.triggered.connect(
                            lambda _checked=False, e=row_entity: self.search_references_for(e)
                        )
                        act_row_map = menu.addAction(
                            f"Mapa de referencias de {row_entity.entity_id}{suffix}"
                        )
                        act_row_map.triggered.connect(
                            lambda _checked=False, e=row_entity: self.open_reference_map(e)
                        )
                else:
                    refs_submenu = menu.addMenu("Buscar referencias de...")
                    map_submenu = menu.addMenu("Mapa de referencias de...")
                    for entity in cell_entities:
                        act_r = refs_submenu.addAction(entity.format_label())
                        act_r.triggered.connect(
                            lambda _checked=False, e=entity: self.search_references_for(e)
                        )
                        act_m = map_submenu.addAction(entity.format_label())
                        act_m.triggered.connect(
                            lambda _checked=False, e=entity: self.open_reference_map(e)
                        )
                    if row_entity is not None:
                        refs_submenu.addSeparator()
                        map_submenu.addSeparator()
                        row_label = f"{row_entity.format_label()} (fila actual)"
                        act_rr = refs_submenu.addAction(row_label)
                        act_rr.triggered.connect(
                            lambda _checked=False, e=row_entity: self.search_references_for(e)
                        )
                        act_rm = map_submenu.addAction(row_label)
                        act_rm.triggered.connect(
                            lambda _checked=False, e=row_entity: self.open_reference_map(e)
                        )
                added_top_section = True

            quick_entities = [
                entity
                for entity in (
                    *cell_entities,
                    *([row_entity] if row_entity is not None else []),
                )
                if entity.table_key in ("EVENTS", "ITEMS", "SOUNDS")
                and not is_sentinel_id(entity.entity_id)
            ]
            has_phrase_sound_option = (
                self._current_spec.key == "PHRASES"
                and 0 <= src_idx.row() < len(self._database.phrases)
                and bool(self._database.phrases[src_idx.row()].phrase_id.strip())
                and not is_sentinel_id(self._database.phrases[src_idx.row()].phrase_id)
            )
            if quick_entities or has_phrase_sound_option:
                if added_top_section:
                    menu.addSeparator()
                if has_phrase_sound_option:
                    phrase_row_idx = src_idx.row()
                    phrase_obj = self._database.phrases[phrase_row_idx]
                    derived_sid = derive_associated_sound_id(phrase_obj.phrase_id)
                    exists = sound_exists(self._database, derived_sid)
                    assoc_label = (
                        f"Create associated sound ({derived_sid}) (ya existe)"
                        if exists
                        else f"Create associated sound ({derived_sid})"
                    )
                    act_assoc = menu.addAction(assoc_label)
                    act_assoc.setEnabled(not exists)
                    if not exists:
                        act_assoc.triggered.connect(
                            lambda _checked=False, r=phrase_row_idx: (
                                self.create_associated_sound_for_phrase(r)
                            )
                        )
                if len(quick_entities) == 1:
                    self._populate_quick_action_menu(menu, quick_entities[0])
                elif len(quick_entities) > 1:
                    for entity in quick_entities:
                        sub = menu.addMenu(f"Crear acción para {entity.entity_id}")
                        self._populate_quick_action_menu(sub, entity)
                added_top_section = True

            if added_top_section:
                menu.addSeparator()

        menu.addAction(self._act_copy_rows)
        menu.addAction(self._act_paste_rows)
        menu.addSeparator()
        menu.addAction(self._act_add_row)
        menu.addAction(self._act_del_row)
        return menu

    def create_quick_action(
        self,
        new_action: Action,
        description: str | None = None,
    ) -> Action | None:
        """Insert a quick-created Action before ACTION_LAST via the undo stack."""
        if self._database is None:
            return None
        insert_pos = compute_insert_position(
            self._database,
            "actions",
            None,
            before_last_sentinel=True,
        )
        cmd = InsertRowsCommand(
            db=self._database,
            table_key="ACTIONS",
            table_attr="actions",
            position=insert_pos,
            rows_to_insert=[new_action],
            on_after_change=self._on_rows_command_applied,
            description=description or f"Crear acción {new_action.action_id}",
        )
        self._undo_stack.push(cmd)
        self.statusBar().showMessage(f"Acción creada en ACTIONS: {new_action.action_id}.")
        return new_action

    def create_associated_sound_for_phrase(self, phrase_row_index: int) -> Sound | None:
        """Create a default Sound (`PHRASE_X_1` -> `SOUND_X_1`) and link it to `phrase`."""
        if self._database is None or not (0 <= phrase_row_index < len(self._database.phrases)):
            return None
        phrase = self._database.phrases[phrase_row_index]
        pid = phrase.phrase_id.strip()
        if not pid or is_sentinel_id(pid):
            return None
        derived_sid = derive_associated_sound_id(pid)
        if sound_exists(self._database, derived_sid):
            self.statusBar().showMessage(f"El sonido '{derived_sid}' ya existe en SOUNDS.")
            return None
        new_sound = build_associated_sound(pid)
        cmd = CreateAssociatedSoundCommand(
            db=self._database,
            phrase_row_index=phrase_row_index,
            new_sound=new_sound,
            on_after_change=self._on_multi_table_command_applied,
        )
        self._undo_stack.push(cmd)
        self.statusBar().showMessage(
            f"Sonido creado en SOUNDS y vinculado a {pid}: {new_sound.sound_id}."
        )
        return new_sound

    def apply_dialog_option_edit_payload(
        self,
        option_id: str,
        payload: DialogOptionEditPayload,
    ) -> bool:
        """Commit a DialogOptionEditPayload onto the database as one atomic undoable command."""
        if self._database is None:
            return False
        cmd = ApplyDialogOptionEditCommand(
            db=self._database,
            option_id=option_id,
            payload=payload,
            on_after_change=self._on_multi_table_command_applied,
        )
        self._undo_stack.push(cmd)
        self.statusBar().showMessage(
            f"Dialog Option '{option_id}' actualizada "
            f"(+{len(payload.new_phrases)} frase(s), +{len(payload.new_sounds)} sonido(s))."
        )
        return True

    def open_dialog_option_editor(self, option_row_index: int) -> bool:
        """Open the interactive DialogOptionEditorDialog for `option_row_index`."""
        if self._database is None or not (
            0 <= option_row_index < len(self._database.dialog_options)
        ):
            return False
        option = self._database.dialog_options[option_row_index]
        dialog = DialogOptionEditorDialog(
            self._database,
            option_row_index,
            theme_tokens=self._theme_tokens,
            parent=self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return self.apply_dialog_option_edit_payload(
                option.option_id,
                dialog.build_payload(),
            )
        return False

    def _populate_quick_action_menu(self, target_menu: QMenu, entity: EntityKey) -> None:
        if self._database is None:
            return
        db = self._database

        if entity.table_key == "EVENTS":
            event_id = entity.entity_id
            set_exists = has_event_action(db, event_id, negated=False)
            set_label = (
                f"Crear acción de set ({event_id}) (ya existe)"
                if set_exists
                else f"Crear acción de set ({event_id})"
            )
            act_set = target_menu.addAction(set_label)
            act_set.setEnabled(not set_exists)
            if not set_exists:
                act_set.triggered.connect(
                    lambda _checked=False, eid=event_id: self.create_quick_action(
                        build_event_action(db, eid, negated=False),
                        f"Crear acción de set para {eid}",
                    )
                )

            reset_exists = has_event_action(db, event_id, negated=True)
            reset_label = (
                f"Crear acción de reset ({event_id}) (ya existe)"
                if reset_exists
                else f"Crear acción de reset ({event_id})"
            )
            act_reset = target_menu.addAction(reset_label)
            act_reset.setEnabled(not reset_exists)
            if not reset_exists:
                act_reset.triggered.connect(
                    lambda _checked=False, eid=event_id: self.create_quick_action(
                        build_event_action(db, eid, negated=True),
                        f"Crear acción de reset para {eid}",
                    )
                )
            return

        if entity.table_key == "ITEMS":
            item_id = entity.entity_id

            spawn_exists = has_item_action(db, item_id, ACTION_TYPE_SPAWN)
            spawn_label = (
                f"Crear acción: Spawn ({item_id}) (ya existe)"
                if spawn_exists
                else f"Crear acción: Spawn ({item_id})"
            )
            act_spawn = target_menu.addAction(spawn_label)
            act_spawn.setEnabled(not spawn_exists)
            if not spawn_exists:
                act_spawn.triggered.connect(
                    lambda _checked=False, iid=item_id: self.create_quick_action(
                        build_item_spawn_action(db, iid),
                        f"Crear acción Spawn para {iid}",
                    )
                )

            despawn_exists = has_item_action(db, item_id, ACTION_TYPE_DESPAWN)
            despawn_label = (
                f"Crear acción: Despawn ({item_id}) (ya existe)"
                if despawn_exists
                else f"Crear acción: Despawn ({item_id})"
            )
            act_despawn = target_menu.addAction(despawn_label)
            act_despawn.setEnabled(not despawn_exists)
            if not despawn_exists:
                act_despawn.triggered.connect(
                    lambda _checked=False, iid=item_id: self.create_quick_action(
                        build_item_despawn_action(db, iid),
                        f"Crear acción Despawn para {iid}",
                    )
                )

            if is_item_pickable(db, item_id):
                obtain_exists = has_item_action(db, item_id, ACTION_TYPE_EARN_ITEM)
                obtain_label = (
                    f"Crear acción: ObtainItem ({item_id}) (ya existe)"
                    if obtain_exists
                    else f"Crear acción: ObtainItem ({item_id})"
                )
                act_obtain = target_menu.addAction(obtain_label)
                act_obtain.setEnabled(not obtain_exists)
                if not obtain_exists:
                    act_obtain.triggered.connect(
                        lambda _checked=False, iid=item_id: self.create_quick_action(
                            build_item_obtain_action(db, iid),
                            f"Crear acción ObtainItem para {iid}",
                        )
                    )

            trig_menu = target_menu.addMenu(f"Crear acción: TriggerAnimation ({item_id})")
            trigger_ids = get_animation_trigger_ids(db)
            if not trigger_ids:
                empty_act = trig_menu.addAction("(Sin ANIMATION_TRIGGER_ID definidos)")
                empty_act.setEnabled(False)
            else:
                for trig_id in trigger_ids:
                    act_trig = trig_menu.addAction(trig_id)
                    act_trig.triggered.connect(
                        lambda _checked=False, iid=item_id, tid=trig_id: self.create_quick_action(
                            build_item_trigger_animation_action(db, iid, tid),
                            f"Crear acción TriggerAnimation ({tid}) para {iid}",
                        )
                    )
            return

        if entity.table_key == "SOUNDS":
            sound_id = entity.entity_id
            act_sound = target_menu.addAction(f"Create sound Action ({sound_id})")
            act_sound.triggered.connect(
                lambda _checked=False, sid=sound_id: self.create_quick_action(
                    build_sound_action(db, sid),
                    f"Crear acción de sonido para {sid}",
                )
            )

    def closeEvent(self, event: QCloseEvent) -> None:
        self._close_all_reference_tools()
        super().closeEvent(event)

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
