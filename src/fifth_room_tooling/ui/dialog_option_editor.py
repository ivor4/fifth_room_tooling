"""Interactive dialog to create, duplicate, color-code, and organize Phrases of a DialogOption."""

from copy import deepcopy
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fifth_room_tooling.domain.models import GameDatabase, Phrase, Sound
from fifth_room_tooling.services.dialog_option_service import (
    DialogOptionEditPayload,
    build_associated_sound,
    build_default_phrase,
    clone_phrase_with_next_index,
    derive_associated_sound_id,
    find_parent_dialog_talkers,
    sound_exists,
    suggest_initial_phrase_id,
    suggest_next_phrase_id,
)
from fifth_room_tooling.services.reference_graph_service import is_sentinel_id
from fifth_room_tooling.services.reference_service import (
    filter_catalog_options,
    get_table_ids,
)
from fifth_room_tooling.ui.delegates import SearchableComboBox
from fifth_room_tooling.ui.theme import DARK_THEME, ThemeName, ThemeTokens

# Distinct alternating color bands by TalkerIndex: (row_bg, badge_bg, badge_fg)
_TALKER_PALETTE_DARK: tuple[tuple[str, str, str], ...] = (
    ("#17283D", "#0284C7", "#F0F9FF"),  # Talker 0 - Sky Blue
    ("#152E28", "#059669", "#ECFDF5"),  # Talker 1 - Emerald
    ("#332714", "#D97706", "#FFFBEB"),  # Talker 2 - Amber
    ("#281D3B", "#7C3AED", "#F5F3FF"),  # Talker 3 - Violet
    ("#381B29", "#DB2777", "#FDF2F8"),  # Talker 4 - Rose
    ("#142D35", "#0891B2", "#ECFEFF"),  # Talker 5 - Cyan
)

_TALKER_PALETTE_LIGHT: tuple[tuple[str, str, str], ...] = (
    ("#E0F2FE", "#0284C7", "#FFFFFF"),  # Talker 0 - Sky Blue
    ("#DCFCE7", "#059669", "#FFFFFF"),  # Talker 1 - Emerald
    ("#FEF3C7", "#D97706", "#FFFFFF"),  # Talker 2 - Amber
    ("#EDE9FE", "#7C3AED", "#FFFFFF"),  # Talker 3 - Violet
    ("#FCE7F3", "#DB2777", "#FFFFFF"),  # Talker 4 - Rose
    ("#CFFAFE", "#0891B2", "#FFFFFF"),  # Talker 5 - Cyan
)


def get_talker_colors(talker_index: int, *, is_dark: bool = True) -> tuple[QColor, QColor, QColor]:
    """Return `(row_bg, badge_bg, badge_fg)` QColors for a given `talker_index`."""
    palette = _TALKER_PALETTE_DARK if is_dark else _TALKER_PALETTE_LIGHT
    idx = max(0, talker_index) % len(palette)
    row_bg, badge_bg, badge_fg = palette[idx]
    return QColor(row_bg), QColor(badge_bg), QColor(badge_fg)


@dataclass
class _WorkingPhraseEntry:
    """Mutable working copy of one phrase shown inside DialogOptionEditorDialog."""

    phrase: Phrase
    is_new: bool
    original_id: str | None = None
    is_missing_ref: bool = False


class DialogOptionEditorDialog(QDialog):
    """Interactive editor for organizing, creating, and duplicating Phrases of a DialogOption."""

    def __init__(
        self,
        db: GameDatabase,
        option_row_index: int,
        *,
        theme_tokens: ThemeTokens = DARK_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not (0 <= option_row_index < len(db.dialog_options)):
            raise IndexError(f"DialogOption row index out of range: {option_row_index}")

        self._db = db
        self._option_row_index = option_row_index
        self._option = db.dialog_options[option_row_index]
        self._theme_tokens = theme_tokens
        self._is_dark = theme_tokens.name is ThemeName.DARK

        self._parent_dialog_id, self._parent_talkers = find_parent_dialog_talkers(
            db, self._option.option_id
        )

        # Working state (never mutates `db` until accepted & committed via QUndoStack)
        self._db_phrases_by_id: dict[str, Phrase] = {
            p.phrase_id.strip(): p for p in db.phrases if p.phrase_id.strip()
        }
        self._working_entries: list[_WorkingPhraseEntry] = []
        self._shared_existing_copies: dict[str, Phrase] = {}
        self._new_sounds: list[Sound] = []
        self._sound_options: list[str] = get_table_ids(db, "SOUNDS")
        self._anim_trigger_options: list[str] = get_table_ids(db, "ANIMATION_TRIGGERS")
        self._syncing_inspector: bool = False

        for pid in self._option.phrase_ids:
            cleaned = pid.strip()
            if not cleaned:
                continue
            self._working_entries.append(self._make_entry_for_existing_id(cleaned))

        self.setWindowTitle(f"Editor de Dialog Option — {self._option.option_id}")
        self.resize(1120, 680)
        self.setModal(True)

        self._build_ui()
        self._refresh_phrase_table(select_row=0 if self._working_entries else -1)
        self._refresh_existing_catalog("")
        self._update_summary_and_buttons()

    def _make_entry_for_existing_id(self, phrase_id: str) -> _WorkingPhraseEntry:
        cleaned = phrase_id.strip()
        existing = self._shared_existing_copies.get(cleaned)
        if existing is None:
            db_phrase = self._db_phrases_by_id.get(cleaned)
            if db_phrase is not None:
                existing = deepcopy(db_phrase)
                self._shared_existing_copies[cleaned] = existing
        if existing is not None:
            return _WorkingPhraseEntry(
                phrase=existing,
                is_new=False,
                original_id=cleaned,
                is_missing_ref=False,
            )
        return _WorkingPhraseEntry(
            phrase=build_default_phrase(cleaned),
            is_new=False,
            original_id=cleaned,
            is_missing_ref=True,
        )

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Header banner
        header_card = QWidget(self)
        header_card.setObjectName("tableCard")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(12, 8, 12, 8)
        header_layout.setSpacing(12)

        title_lbl = QLabel(f"DIALOG_OPTION: {self._option.option_id}", self)
        title_lbl.setObjectName("tableTitleLabel")
        header_layout.addWidget(title_lbl)

        if self._parent_dialog_id is not None:
            dialog_info = QLabel(f"Diálogo padre: {self._parent_dialog_id}", self)
            dialog_info.setObjectName("tableInfoLabel")
            header_layout.addWidget(dialog_info)

        header_layout.addStretch()

        # Talker color legend badges
        talker_legend_count = max(len(self._parent_talkers), 3)
        for idx in range(talker_legend_count):
            _row_bg, badge_bg, badge_fg = get_talker_colors(idx, is_dark=self._is_dark)
            if idx < len(self._parent_talkers):
                talker_name = self._parent_talkers[idx]
                label_txt = f"T{idx}: {talker_name}"
            else:
                label_txt = f"Talker {idx}"
            pill = QLabel(label_txt, self)
            pill.setStyleSheet(
                f"background-color: {badge_bg.name()}; color: {badge_fg.name()}; "
                "border-radius: 9px; padding: 2px 8px; font-weight: 600; font-size: 8.5pt;"
            )
            header_layout.addWidget(pill)

        root.addWidget(header_card)

        # Main splitter: Left (ordered phrases + existing picker) | Right (phrase detail editor)
        splitter = QSplitter(Qt.Orientation.Horizontal, self)

        # --- LEFT PANE ---
        left_panel = QWidget(self)
        left_panel.setObjectName("tableCard")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(8)

        # Action toolbar for ordered phrases
        actions_bar = QHBoxLayout()
        actions_bar.setSpacing(6)

        self._btn_new_phrase = QPushButton("+ Nueva frase", self)
        self._btn_new_phrase.setObjectName("primaryButton")
        self._btn_new_phrase.setToolTip(
            "Crea una nueva PHRASE numerada, la añade a PHRASES y a esta Dialog Option"
        )
        self._btn_new_phrase.clicked.connect(self.add_new_phrase)

        self._btn_duplicate = QPushButton("Duplicar (+1 índice)", self)
        self._btn_duplicate.setToolTip(
            "Copia la frase seleccionada avanzando su índice numérico (ej. PHRASE_X_1 → PHRASE_X_2)"
        )
        self._btn_duplicate.clicked.connect(self.duplicate_selected_phrase)

        self._btn_move_up = QPushButton("▲ Subir", self)
        self._btn_move_up.clicked.connect(self.move_selected_up)

        self._btn_move_down = QPushButton("▼ Bajar", self)
        self._btn_move_down.clicked.connect(self.move_selected_down)

        self._btn_remove = QPushButton("Quitar", self)
        self._btn_remove.setObjectName("dangerButton")
        self._btn_remove.setToolTip("Quita la frase de esta Dialog Option")
        self._btn_remove.clicked.connect(self.remove_selected_phrase)

        actions_bar.addWidget(self._btn_new_phrase)
        actions_bar.addWidget(self._btn_duplicate)
        actions_bar.addSpacing(8)
        actions_bar.addWidget(self._btn_move_up)
        actions_bar.addWidget(self._btn_move_down)
        actions_bar.addStretch()
        actions_bar.addWidget(self._btn_remove)
        left_layout.addLayout(actions_bar)

        # Ordered phrases table
        self._phrase_table = QTableWidget(0, 5, self)
        self._phrase_table.setHorizontalHeaderLabels(
            ["#", "PHRASE_ID", "Talker", "Sound", "Texto (ES / EN)"]
        )
        self._phrase_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._phrase_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._phrase_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._phrase_table.verticalHeader().setVisible(False)
        self._phrase_table.setAlternatingRowColors(False)
        header = self._phrase_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self._phrase_table.setColumnWidth(1, 200)
        self._phrase_table.setColumnWidth(3, 150)
        self._phrase_table.currentCellChanged.connect(self._on_selected_phrase_changed)
        left_layout.addWidget(self._phrase_table, stretch=3)

        # Existing phrases quick-adder section
        existing_lbl = QLabel("Añadir frase existente desde tabla PHRASES:", self)
        existing_lbl.setObjectName("sectionTitleLabel")
        left_layout.addWidget(existing_lbl)

        picker_row = QHBoxLayout()
        picker_row.setSpacing(6)
        self._existing_search = QLineEdit(self)
        self._existing_search.setObjectName("searchInput")
        self._existing_search.setPlaceholderText("Buscar PHRASE_ID existente...")
        self._existing_search.setClearButtonEnabled(True)
        self._existing_search.textChanged.connect(self._refresh_existing_catalog)

        self._btn_add_existing = QPushButton("Añadir existente", self)
        self._btn_add_existing.clicked.connect(self._on_add_existing_clicked)

        picker_row.addWidget(self._existing_search, stretch=1)
        picker_row.addWidget(self._btn_add_existing)
        left_layout.addLayout(picker_row)

        self._existing_list = QListWidget(self)
        self._existing_list.setMaximumHeight(125)
        self._existing_list.itemDoubleClicked.connect(self._on_existing_double_clicked)
        self._existing_list.itemSelectionChanged.connect(self._update_summary_and_buttons)
        left_layout.addWidget(self._existing_list, stretch=1)

        splitter.addWidget(left_panel)

        # --- RIGHT PANE: Phrase Inspector ---
        right_panel = QWidget(self)
        right_panel.setObjectName("tableCard")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(10)

        inspector_header = QHBoxLayout()
        self._inspector_title = QLabel("Detalle de frase", self)
        self._inspector_title.setObjectName("sectionTitleLabel")
        self._talker_badge = QLabel("", self)
        inspector_header.addWidget(self._inspector_title)
        inspector_header.addStretch()
        inspector_header.addWidget(self._talker_badge)
        right_layout.addLayout(inspector_header)

        self._inspector_form_widget = QWidget(self)
        form = QFormLayout(self._inspector_form_widget)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)

        self._edit_phrase_id = QLineEdit(self)
        self._edit_phrase_id.textEdited.connect(self._on_phrase_id_edited)
        form.addRow("PHRASE_ID:", self._edit_phrase_id)

        self._spin_talker = QSpinBox(self)
        self._spin_talker.setRange(0, 99)
        self._spin_talker.valueChanged.connect(self._on_talker_changed)
        form.addRow("TalkerIndex:", self._spin_talker)

        # Sound selector + "Crear sonido asociado" button
        sound_container = QWidget(self)
        sound_layout = QVBoxLayout(sound_container)
        sound_layout.setContentsMargins(0, 0, 0, 0)
        sound_layout.setSpacing(5)

        self._combo_sound = SearchableComboBox(self._sound_options, parent=self)
        self._combo_sound.currentTextChanged.connect(self._on_sound_changed)
        sound_layout.addWidget(self._combo_sound)

        self._btn_create_sound = QPushButton("Crear sonido asociado", self)
        self._btn_create_sound.setToolTip(
            "Crea un sonido en SOUNDS siguiendo el patrón PHRASE_X_1 → SOUND_X_1 "
            "con Effect=EFFECT_NONE y PATH=SOUND_ID, y lo vincula a esta frase"
        )
        self._btn_create_sound.clicked.connect(self.create_associated_sound_for_selected)
        sound_layout.addWidget(self._btn_create_sound)
        form.addRow("Sound:", sound_container)

        self._combo_anim1 = SearchableComboBox(self._anim_trigger_options, parent=self)
        self._combo_anim1.currentTextChanged.connect(lambda txt: self._on_anim_changed(1, txt))
        form.addRow("Anim Talker 1:", self._combo_anim1)

        self._combo_anim2 = SearchableComboBox(self._anim_trigger_options, parent=self)
        self._combo_anim2.currentTextChanged.connect(lambda txt: self._on_anim_changed(2, txt))
        form.addRow("Anim Talker 2:", self._combo_anim2)

        self._combo_anim3 = SearchableComboBox(self._anim_trigger_options, parent=self)
        self._combo_anim3.currentTextChanged.connect(lambda txt: self._on_anim_changed(3, txt))
        form.addRow("Anim Talker 3:", self._combo_anim3)

        self._edit_text_es = QPlainTextEdit(self)
        self._edit_text_es.setFixedHeight(74)
        self._edit_text_es.setPlaceholderText("Texto en español (usa '%' en lugar de comas ',')...")
        self._edit_text_es.textChanged.connect(self._on_text_es_changed)
        form.addRow("Text_Spanish:", self._edit_text_es)

        self._edit_text_en = QPlainTextEdit(self)
        self._edit_text_en.setFixedHeight(74)
        self._edit_text_en.setPlaceholderText("English text (use '%' instead of commas ',')...")
        self._edit_text_en.textChanged.connect(self._on_text_en_changed)
        form.addRow("Text_English:", self._edit_text_en)

        right_layout.addWidget(self._inspector_form_widget)

        self._id_hint_label = QLabel("", self)
        self._id_hint_label.setObjectName("tableInfoLabel")
        self._id_hint_label.setWordWrap(True)
        right_layout.addWidget(self._id_hint_label)
        right_layout.addStretch()

        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([660, 420])
        root.addWidget(splitter, stretch=1)

        # Shortcuts
        del_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self._phrase_table)
        del_shortcut.activated.connect(self.remove_selected_phrase)

        # Footer summary + Apply / Cancel
        footer = QHBoxLayout()
        self._summary_label = QLabel("", self)
        self._summary_label.setObjectName("tableInfoLabel")
        footer.addWidget(self._summary_label)
        footer.addStretch()

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        ok_btn = button_box.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText("Aplicar cambios")
        cancel_btn = button_box.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText("Cancelar")
        button_box.accepted.connect(self._on_accept_clicked)
        button_box.rejected.connect(self.reject)
        footer.addWidget(button_box)
        root.addLayout(footer)

    # --- Helpers & Queries ---

    def _all_known_phrase_ids(self) -> set[str]:
        ids = {p.phrase_id.strip() for p in self._db.phrases if p.phrase_id.strip()}
        for entry in self._working_entries:
            pid = entry.phrase.phrase_id.strip()
            if pid:
                ids.add(pid)
        return ids

    def _pending_sound_ids(self) -> list[str]:
        return [s.sound_id for s in self._new_sounds]

    def _drop_lone_phrase_none_placeholder(self) -> None:
        if (
            len(self._working_entries) == 1
            and self._working_entries[0].phrase.phrase_id.strip() == "PHRASE_NONE"
        ):
            self._working_entries.clear()

    def current_row_index(self) -> int:
        """Return the currently selected row index in the ordered phrases table, or -1."""
        return self._phrase_table.currentRow()

    def row_background_color(self, row: int) -> QColor | None:
        """Return the applied background QColor of row `row` (useful for verification)."""
        item = self._phrase_table.item(row, 0)
        if item is None:
            return None
        return item.background().color()

    def phrase_ids_in_order(self) -> list[str]:
        """Return the ordered list of PHRASE_IDs currently in the editor."""
        return [e.phrase.phrase_id.strip() for e in self._working_entries if e.phrase.phrase_id]

    def associated_sound_button_enabled(self) -> bool:
        """Return True if the 'Crear sonido asociado' button is currently enabled."""
        return self._btn_create_sound.isEnabled()

    # --- Table & Inspector Synchronization ---

    def _format_talker_cell(self, talker_index: int) -> str:
        if 0 <= talker_index < len(self._parent_talkers):
            return f"{talker_index} ({self._parent_talkers[talker_index]})"
        return str(talker_index)

    def _format_text_preview(self, phrase: Phrase) -> str:
        es = phrase.text_spanish.strip()
        en = phrase.text_english.strip()
        if es and en:
            return f"{es}  |  {en}"
        return es or en or "(sin texto)"

    def _populate_table_row(self, row: int, entry: _WorkingPhraseEntry) -> None:
        phrase = entry.phrase
        row_bg, badge_bg, badge_fg = get_talker_colors(phrase.talker_index, is_dark=self._is_dark)

        id_label = phrase.phrase_id
        if entry.is_new:
            id_label = f"{phrase.phrase_id} [Nueva]"
        elif entry.is_missing_ref:
            id_label = f"{phrase.phrase_id} [No encontrada]"

        values = (
            str(row + 1),
            id_label,
            self._format_talker_cell(phrase.talker_index),
            phrase.sound_id,
            self._format_text_preview(phrase),
        )
        for col, text in enumerate(values):
            item = QTableWidgetItem(text)
            item.setBackground(QBrush(row_bg))
            if col == 0:
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            elif col == 2:
                item.setBackground(QBrush(badge_bg))
                item.setForeground(QBrush(badge_fg))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            elif col == 1 and entry.is_missing_ref:
                item.setForeground(QBrush(QColor("#F87171")))
            self._phrase_table.setItem(row, col, item)

    def _refresh_phrase_table(self, *, select_row: int = -1) -> None:
        self._phrase_table.blockSignals(True)
        try:
            self._phrase_table.setRowCount(len(self._working_entries))
            for row, entry in enumerate(self._working_entries):
                self._populate_table_row(row, entry)
            if 0 <= select_row < len(self._working_entries):
                self._phrase_table.selectRow(select_row)
                self._phrase_table.setCurrentCell(select_row, 1)
            else:
                self._phrase_table.clearSelection()
                self._phrase_table.setCurrentCell(-1, -1)
        finally:
            self._phrase_table.blockSignals(False)

        self._load_inspector_for_row(self._phrase_table.currentRow())
        self._update_summary_and_buttons()

    def _load_inspector_for_row(self, row: int) -> None:
        self._syncing_inspector = True
        try:
            if not (0 <= row < len(self._working_entries)):
                self._inspector_form_widget.setEnabled(False)
                self._inspector_title.setText("Detalle de frase (ninguna seleccionada)")
                self._talker_badge.setText("")
                self._talker_badge.setStyleSheet("")
                self._edit_phrase_id.setText("")
                self._spin_talker.setValue(0)
                self._combo_sound.set_current_value("SOUND_NONE")
                self._combo_anim1.set_current_value("ANIMATION_TRIGGER_ZERO")
                self._combo_anim2.set_current_value("ANIMATION_TRIGGER_ZERO")
                self._combo_anim3.set_current_value("ANIMATION_TRIGGER_ZERO")
                self._edit_text_es.setPlainText("")
                self._edit_text_en.setPlainText("")
                self._id_hint_label.setText("")
                self._btn_create_sound.setText("Crear sonido asociado")
                self._btn_create_sound.setEnabled(False)
                return

            entry = self._working_entries[row]
            phrase = entry.phrase
            self._inspector_form_widget.setEnabled(not entry.is_missing_ref)
            kind = "Nueva frase" if entry.is_new else "Frase existente"
            self._inspector_title.setText(f"{kind} (#{row + 1})")

            self._edit_phrase_id.setText(phrase.phrase_id)
            self._edit_phrase_id.setReadOnly(not entry.is_new)
            if entry.is_new:
                self._id_hint_label.setText(
                    "Frase nueva: se insertará en la tabla PHRASES al pulsar 'Aplicar cambios'."
                )
            elif entry.is_missing_ref:
                self._id_hint_label.setText(f"'{phrase.phrase_id}' no existe en la tabla PHRASES.")
            else:
                self._id_hint_label.setText(
                    "PHRASE_ID de solo lectura para frases ya guardadas (evita romper referencias)."
                )

            self._spin_talker.setValue(max(0, phrase.talker_index))
            self._update_talker_badge(phrase.talker_index)

            self._combo_sound.set_current_value(phrase.sound_id)
            self._combo_anim1.set_current_value(phrase.animation_trigger_talker_1)
            self._combo_anim2.set_current_value(phrase.animation_trigger_talker_2)
            self._combo_anim3.set_current_value(phrase.animation_trigger_talker_3)
            self._edit_text_es.setPlainText(phrase.text_spanish)
            self._edit_text_en.setPlainText(phrase.text_english)
            self._update_create_sound_button(entry)
        finally:
            self._syncing_inspector = False

    def _update_talker_badge(self, talker_index: int) -> None:
        _row_bg, badge_bg, badge_fg = get_talker_colors(talker_index, is_dark=self._is_dark)
        self._talker_badge.setText(f"Talker {self._format_talker_cell(talker_index)}")
        self._talker_badge.setStyleSheet(
            f"background-color: {badge_bg.name()}; color: {badge_fg.name()}; "
            "border-radius: 9px; padding: 2px 9px; font-weight: 600; font-size: 8.5pt;"
        )

    def _update_create_sound_button(self, entry: _WorkingPhraseEntry | None) -> None:
        if entry is None or entry.is_missing_ref:
            self._btn_create_sound.setText("Crear sonido asociado")
            self._btn_create_sound.setEnabled(False)
            return

        pid = entry.phrase.phrase_id.strip()
        if not pid or is_sentinel_id(pid):
            self._btn_create_sound.setText("Crear sonido asociado (no disponible)")
            self._btn_create_sound.setEnabled(False)
            return

        derived_sound = derive_associated_sound_id(pid)
        exists = sound_exists(
            self._db,
            derived_sound,
            extra_sound_ids=self._pending_sound_ids(),
        )
        if exists:
            self._btn_create_sound.setText(f"Crear sonido asociado ({derived_sound}) (ya existe)")
            self._btn_create_sound.setEnabled(False)
        else:
            self._btn_create_sound.setText(f"Crear sonido asociado ({derived_sound})")
            self._btn_create_sound.setEnabled(True)

    def _refresh_existing_catalog(self, query: str) -> None:
        all_ids = get_table_ids(self._db, "PHRASES")
        matches = filter_catalog_options(all_ids, query)
        self._existing_list.clear()
        for pid in matches:
            item = QListWidgetItem(pid)
            item.setData(Qt.ItemDataRole.UserRole, pid)
            self._existing_list.addItem(item)
        self._update_summary_and_buttons()

    def _update_summary_and_buttons(self) -> None:
        row = self._phrase_table.currentRow()
        count = len(self._working_entries)
        has_sel = 0 <= row < count
        selected_entry = self._working_entries[row] if has_sel else None

        self._btn_duplicate.setEnabled(has_sel and selected_entry is not None)
        self._btn_move_up.setEnabled(has_sel and row > 0)
        self._btn_move_down.setEnabled(has_sel and row < count - 1)
        self._btn_remove.setEnabled(has_sel)
        self._btn_add_existing.setEnabled(bool(self._existing_list.selectedItems()))

        new_phrases_count = sum(1 for e in self._working_entries if e.is_new)
        new_sounds_count = len(self._new_sounds)
        self._summary_label.setText(
            f"{count} frase(s) en opción  |  +{new_phrases_count} frase(s) nueva(s)  |  "
            f"+{new_sounds_count} sonido(s) nuevo(s)"
        )

    # --- Phrase List Operations ---

    def _on_selected_phrase_changed(
        self,
        current_row: int,
        _current_col: int,
        _prev_row: int,
        _prev_col: int,
    ) -> None:
        self._load_inspector_for_row(current_row)
        self._update_summary_and_buttons()

    def add_new_phrase(self) -> Phrase:
        """Create a new numbered Phrase, append it to this DialogOption, and select it."""
        self._drop_lone_phrase_none_placeholder()
        known_ids = self._all_known_phrase_ids()

        # Continue numbering from the last non-sentinel phrase if any, else from DIALOG_OPTION_ID
        anchor_phrase: Phrase | None = None
        for entry in reversed(self._working_entries):
            pid = entry.phrase.phrase_id.strip()
            if pid and not is_sentinel_id(pid):
                anchor_phrase = entry.phrase
                break

        if anchor_phrase is not None:
            new_id = suggest_next_phrase_id(anchor_phrase.phrase_id, known_ids)
            default_talker = anchor_phrase.talker_index
        else:
            new_id = suggest_initial_phrase_id(self._option.option_id, known_ids)
            default_talker = 0

        new_phrase = build_default_phrase(new_id, talker_index=default_talker)
        self._working_entries.append(_WorkingPhraseEntry(phrase=new_phrase, is_new=True))
        new_row = len(self._working_entries) - 1
        self._refresh_phrase_table(select_row=new_row)
        return new_phrase

    def duplicate_selected_phrase(self) -> Phrase | None:
        """Clone the currently selected phrase with its numeric index incremented by +1."""
        row = self._phrase_table.currentRow()
        if not (0 <= row < len(self._working_entries)):
            return None
        source = self._working_entries[row].phrase
        known_ids = self._all_known_phrase_ids()
        cloned = clone_phrase_with_next_index(
            source,
            known_ids,
            reset_sound_to_none=True,
        )
        insert_pos = row + 1
        self._working_entries.insert(insert_pos, _WorkingPhraseEntry(phrase=cloned, is_new=True))
        self._refresh_phrase_table(select_row=insert_pos)
        return cloned

    def add_existing_phrase(self, phrase_id: str) -> bool:
        """Append an existing PHRASE_ID from `db.phrases` to this DialogOption."""
        cleaned = phrase_id.strip()
        if not cleaned:
            return False
        if cleaned != "PHRASE_NONE":
            self._drop_lone_phrase_none_placeholder()
        self._working_entries.append(self._make_entry_for_existing_id(cleaned))
        self._refresh_phrase_table(select_row=len(self._working_entries) - 1)
        return True

    def _on_add_existing_clicked(self) -> None:
        selected = self._existing_list.selectedItems()
        if not selected:
            return
        for item in selected:
            raw = item.data(Qt.ItemDataRole.UserRole)
            self.add_existing_phrase(str(raw) if raw is not None else item.text())

    def _on_existing_double_clicked(self, item: QListWidgetItem) -> None:
        raw = item.data(Qt.ItemDataRole.UserRole)
        self.add_existing_phrase(str(raw) if raw is not None else item.text())

    def move_selected_up(self) -> bool:
        """Move the currently selected phrase one slot up."""
        row = self._phrase_table.currentRow()
        if row <= 0 or row >= len(self._working_entries):
            return False
        self._working_entries[row - 1], self._working_entries[row] = (
            self._working_entries[row],
            self._working_entries[row - 1],
        )
        self._refresh_phrase_table(select_row=row - 1)
        return True

    def move_selected_down(self) -> bool:
        """Move the currently selected phrase one slot down."""
        row = self._phrase_table.currentRow()
        if not (0 <= row < len(self._working_entries) - 1):
            return False
        self._working_entries[row + 1], self._working_entries[row] = (
            self._working_entries[row],
            self._working_entries[row + 1],
        )
        self._refresh_phrase_table(select_row=row + 1)
        return True

    def remove_selected_phrase(self) -> bool:
        """Remove the currently selected phrase from this DialogOption."""
        row = self._phrase_table.currentRow()
        if not (0 <= row < len(self._working_entries)):
            return False
        del self._working_entries[row]
        next_row = min(row, len(self._working_entries) - 1)
        self._refresh_phrase_table(select_row=next_row)
        return True

    def create_associated_sound_for_selected(self) -> Sound | None:
        """Create a default Sound (`PHRASE_X_1` -> `SOUND_X_1`) and assign it to selected phrase."""
        row = self._phrase_table.currentRow()
        if not (0 <= row < len(self._working_entries)):
            return None
        entry = self._working_entries[row]
        pid = entry.phrase.phrase_id.strip()
        if not pid or is_sentinel_id(pid):
            return None

        derived_sound_id = derive_associated_sound_id(pid)
        if sound_exists(self._db, derived_sound_id, extra_sound_ids=self._pending_sound_ids()):
            self._update_create_sound_button(entry)
            return None

        new_sound = build_associated_sound(pid)
        self._new_sounds.append(new_sound)
        self._sound_options.append(new_sound.sound_id)
        self._combo_sound.add_catalog_option(new_sound.sound_id)

        entry.phrase.sound_id = new_sound.sound_id
        self._syncing_inspector = True
        try:
            self._combo_sound.set_current_value(new_sound.sound_id)
        finally:
            self._syncing_inspector = False

        self._populate_table_row(row, entry)
        self._update_create_sound_button(entry)
        self._update_summary_and_buttons()
        return new_sound

    # --- Inspector Live Edits ---

    def _current_entry(self) -> tuple[int, _WorkingPhraseEntry] | None:
        row = self._phrase_table.currentRow()
        if not (0 <= row < len(self._working_entries)):
            return None
        return row, self._working_entries[row]

    def _on_phrase_id_edited(self, text: str) -> None:
        if self._syncing_inspector:
            return
        current = self._current_entry()
        if current is None:
            return
        row, entry = current
        if not entry.is_new:
            return
        entry.phrase.phrase_id = text.strip()
        self._populate_table_row(row, entry)
        self._update_create_sound_button(entry)

    def _on_talker_changed(self, value: int) -> None:
        if self._syncing_inspector:
            return
        current = self._current_entry()
        if current is None:
            return
        row, entry = current
        entry.phrase.talker_index = value
        self._update_talker_badge(value)
        self._refresh_rows_for_phrase(entry.phrase, fallback_row=row)

    def _on_sound_changed(self, text: str) -> None:
        if self._syncing_inspector:
            return
        current = self._current_entry()
        if current is None:
            return
        row, entry = current
        cleaned = text.strip()
        if cleaned.endswith(" [Inválido]"):
            cleaned = cleaned[: -len(" [Inválido]")]
        entry.phrase.sound_id = cleaned
        self._refresh_rows_for_phrase(entry.phrase, fallback_row=row)

    def _on_anim_changed(self, slot: int, text: str) -> None:
        if self._syncing_inspector:
            return
        current = self._current_entry()
        if current is None:
            return
        _row, entry = current
        cleaned = text.strip()
        if cleaned.endswith(" [Inválido]"):
            cleaned = cleaned[: -len(" [Inválido]")]
        if slot == 1:
            entry.phrase.animation_trigger_talker_1 = cleaned
        elif slot == 2:
            entry.phrase.animation_trigger_talker_2 = cleaned
        elif slot == 3:
            entry.phrase.animation_trigger_talker_3 = cleaned

    def _on_text_es_changed(self) -> None:
        if self._syncing_inspector:
            return
        current = self._current_entry()
        if current is None:
            return
        row, entry = current
        entry.phrase.text_spanish = self._edit_text_es.toPlainText().replace("\n", " ")
        self._refresh_rows_for_phrase(entry.phrase, fallback_row=row)

    def _on_text_en_changed(self) -> None:
        if self._syncing_inspector:
            return
        current = self._current_entry()
        if current is None:
            return
        row, entry = current
        entry.phrase.text_english = self._edit_text_en.toPlainText().replace("\n", " ")
        self._refresh_rows_for_phrase(entry.phrase, fallback_row=row)

    def _refresh_rows_for_phrase(self, target_phrase: Phrase, *, fallback_row: int) -> None:
        updated_any = False
        for idx, entry in enumerate(self._working_entries):
            if entry.phrase is target_phrase:
                self._populate_table_row(idx, entry)
                updated_any = True
        if not updated_any and 0 <= fallback_row < len(self._working_entries):
            self._populate_table_row(fallback_row, self._working_entries[fallback_row])

    # --- Validation & Payload Export ---

    def _validate_before_accept(self) -> str | None:
        db_ids = set(self._db_phrases_by_id.keys())
        seen_new_ids: set[str] = set()
        for idx, entry in enumerate(self._working_entries, start=1):
            pid = entry.phrase.phrase_id.strip()
            if not pid:
                return f"La frase #{idx} tiene un PHRASE_ID vacío."
            if entry.is_new:
                if pid in db_ids:
                    return (
                        f"La frase nueva '{pid}' (#{idx}) ya existe en la tabla PHRASES. "
                        "Elige un PHRASE_ID único."
                    )
                if pid in seen_new_ids:
                    return f"PHRASE_ID duplicado entre las frases nuevas: '{pid}'."
                seen_new_ids.add(pid)
        return None

    def _on_accept_clicked(self) -> None:
        error = self._validate_before_accept()
        if error is not None:
            QMessageBox.warning(self, "Validación de Dialog Option", error)
            return
        self.accept()

    def build_payload(self) -> DialogOptionEditPayload:
        """Build the immutable DialogOptionEditPayload ready to commit onto `GameDatabase`."""
        new_phrases: list[Phrase] = []
        updated_phrases: dict[str, Phrase] = {}

        for entry in self._working_entries:
            if entry.is_new:
                new_phrases.append(deepcopy(entry.phrase))
            elif not entry.is_missing_ref and entry.original_id is not None:
                orig = self._db_phrases_by_id.get(entry.original_id)
                if orig is not None and entry.phrase != orig:
                    updated_phrases[entry.original_id] = deepcopy(entry.phrase)

        return DialogOptionEditPayload(
            option_row_index=self._option_row_index,
            new_phrase_ids=self.phrase_ids_in_order(),
            new_phrases=new_phrases,
            updated_phrases=updated_phrases,
            new_sounds=[deepcopy(s) for s in self._new_sounds],
        )
