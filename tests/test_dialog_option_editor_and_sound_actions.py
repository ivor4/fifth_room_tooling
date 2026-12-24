"""Unit and offscreen Qt tests for DialogOptionEditorDialog and Phrase/Sound quick actions."""

import os
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.domain.models import Action
from fifth_room_tooling.domain.types import EventRef, NullableBool
from fifth_room_tooling.services.action_quick_create_service import (
    ACTION_TYPE_SOUND,
    build_sound_action,
)
from fifth_room_tooling.services.database_service import insert_row, load_from_excel
from fifth_room_tooling.services.dialog_option_service import (
    DialogOptionEditPayload,
    apply_dialog_option_edit,
    build_associated_sound,
    build_default_phrase,
    clone_phrase_with_next_index,
    derive_associated_sound_id,
    revert_dialog_option_edit,
    sound_exists,
    suggest_initial_phrase_id,
    suggest_next_phrase_id,
)
from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.dialog_option_editor import (
    DialogOptionEditorDialog,
    get_talker_colors,
)
from fifth_room_tooling.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    return create_application(["pytest"])


def _wait_until(app: QApplication, predicate: Callable[[], bool], timeout_s: float = 5.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.01)
    app.processEvents()
    assert predicate(), "Timed out waiting for Qt condition."


def test_dialog_option_and_sound_service_helpers(sample_workbook_path: Path) -> None:
    db = load_from_excel(sample_workbook_path).database

    # 1. Derive associated sound IDs (PHRASE_X_1 -> SOUND_X_1)
    assert derive_associated_sound_id("PHRASE_X_1") == "SOUND_X_1"
    assert derive_associated_sound_id("PHRASE_HELLO_2") == "SOUND_HELLO_2"
    assert derive_associated_sound_id("CUSTOM_LINE") == "SOUND_CUSTOM_LINE"
    assert derive_associated_sound_id("") == ""

    # Associated sound defaults: Effect=EFFECT_NONE, PATH=SOUND_ID
    snd = build_associated_sound("PHRASE_HELLO_2")
    assert snd.sound_id == "SOUND_HELLO_2"
    assert snd.effect == "EFFECT_NONE"
    assert snd.path == "SOUND_HELLO_2"

    assert sound_exists(db, "SOUND_HELLO")
    assert not sound_exists(db, "SOUND_HELLO_2")
    assert sound_exists(db, "SOUND_HELLO_2", extra_sound_ids=["SOUND_HELLO_2"])

    # 2. Next numbered PHRASE_ID suggestions
    existing_ids = [p.phrase_id for p in db.phrases]
    # PHRASE_HELLO_1 and PHRASE_HELLO_2 exist -> next after _1 must skip _2 and return _3
    assert suggest_next_phrase_id("PHRASE_HELLO_1", existing_ids) == "PHRASE_HELLO_3"
    # Zero-padded numbering preserved
    assert suggest_next_phrase_id("PHRASE_INTRO_01", {"PHRASE_INTRO_01"}) == "PHRASE_INTRO_02"
    # Unnumbered phrase gets _2
    assert suggest_next_phrase_id("PHRASE_STAY", existing_ids) == "PHRASE_STAY_2"
    # Initial phrase from DIALOG_OPTION_ID
    assert suggest_initial_phrase_id("DIALOG_OPTION_SIMPLE", existing_ids) == "PHRASE_SIMPLE_1"

    # 3. Clone phrase with incremented index resets sound to SOUND_NONE
    hello_1 = next(p for p in db.phrases if p.phrase_id == "PHRASE_HELLO_1")
    cloned = clone_phrase_with_next_index(hello_1, existing_ids)
    assert cloned.phrase_id == "PHRASE_HELLO_3"
    assert cloned.talker_index == hello_1.talker_index
    assert cloned.text_spanish == hello_1.text_spanish
    assert cloned.sound_id == "SOUND_NONE"

    # 4. Sound Action builder (always unique via suffix _2, _3, ...)
    act1 = build_sound_action(db, "SOUND_HELLO")
    assert act1.action_id == "ACTION_HELLO_SOUND"
    assert act1.action_type == ACTION_TYPE_SOUND
    assert act1.target_sound == "SOUND_HELLO"
    assert act1.target_item == "ITEM_NONE"
    assert act1.option_bool_nullable_1 is NullableBool.NONE
    assert act1.target_events == [EventRef("EVENT_NONE")]

    insert_row(db, "actions", act1)
    act2 = build_sound_action(db, "SOUND_HELLO")
    assert act2.action_id == "ACTION_HELLO_SOUND_2"
    assert act2.action_type == ACTION_TYPE_SOUND
    assert act2.target_sound == "SOUND_HELLO"


def test_apply_and_revert_dialog_option_edit_roundtrip(sample_workbook_path: Path) -> None:
    db = load_from_excel(sample_workbook_path).database
    opt_idx = next(
        i for i, o in enumerate(db.dialog_options) if o.option_id == "DIALOG_OPTION_GUIDE_HELLO"
    )
    orig_phrase_ids = list(db.dialog_options[opt_idx].phrase_ids)
    orig_phrases_count = len(db.phrases)
    orig_sounds_count = len(db.sounds)

    new_phrase = build_default_phrase("PHRASE_HELLO_3", talker_index=0)
    new_phrase.sound_id = "SOUND_HELLO_3"
    new_phrase.text_spanish = "Tercera línea"
    new_sound = build_associated_sound("PHRASE_HELLO_3")

    payload = DialogOptionEditPayload(
        option_row_index=opt_idx,
        new_phrase_ids=[*orig_phrase_ids, "PHRASE_HELLO_3"],
        new_phrases=[new_phrase],
        new_sounds=[new_sound],
    )
    snap = apply_dialog_option_edit(db, payload)
    assert db.dialog_options[opt_idx].phrase_ids == [
        "PHRASE_HELLO_1",
        "PHRASE_HELLO_2",
        "PHRASE_HELLO_3",
    ]
    assert len(db.phrases) == orig_phrases_count + 1
    assert db.phrases[-1].phrase_id == "PHRASE_DIALOG_LAST"
    assert any(p.phrase_id == "PHRASE_HELLO_3" for p in db.phrases)
    assert len(db.sounds) == orig_sounds_count + 1
    assert db.sounds[-1].sound_id == "SOUND_LAST"
    assert any(s.sound_id == "SOUND_HELLO_3" and s.path == "SOUND_HELLO_3" for s in db.sounds)

    revert_dialog_option_edit(db, snap)
    assert db.dialog_options[opt_idx].phrase_ids == orig_phrase_ids
    assert len(db.phrases) == orig_phrases_count
    assert len(db.sounds) == orig_sounds_count


def test_phrases_context_menu_sound_action_and_associated_sound(qt_app: QApplication) -> None:
    window = MainWindow()
    try:
        window.open_excel_file(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        window.select_table("PHRASES")
        # Row 1 is PHRASE_HELLO_1 with Sound = SOUND_HELLO (col 3)
        phrase_row = next(
            i for i, p in enumerate(window.database.phrases) if p.phrase_id == "PHRASE_HELLO_1"
        )
        sound_col = 3
        proxy_idx = window._proxy_model.mapFromSource(
            window.table_model.index(phrase_row, sound_col)
        )
        menu = window.build_context_menu_for_index(proxy_idx)

        # 1. Create sound Action for SOUND_HELLO is enabled and creates ACTION_TYPE_SOUND
        sound_actions = [
            a for a in menu.actions() if a.text().startswith("Create sound Action (SOUND_HELLO)")
        ]
        assert len(sound_actions) == 1
        assert sound_actions[0].isEnabled()

        initial_actions = len(window.database.actions)
        sound_actions[0].trigger()
        assert len(window.database.actions) == initial_actions + 1
        created_1: Action = next(
            a for a in window.database.actions if a.action_id == "ACTION_HELLO_SOUND"
        )
        assert created_1.action_type == ACTION_TYPE_SOUND
        assert created_1.target_sound == "SOUND_HELLO"
        assert window.database.actions[-1].action_id == "ACTION_LAST"

        # Calling again stays enabled and creates suffixed _2 action
        window.select_table("PHRASES")
        proxy_idx_2 = window._proxy_model.mapFromSource(
            window.table_model.index(phrase_row, sound_col)
        )
        menu2 = window.build_context_menu_for_index(proxy_idx_2)
        sound_actions_2 = [
            a for a in menu2.actions() if a.text().startswith("Create sound Action (SOUND_HELLO)")
        ]
        assert len(sound_actions_2) == 1
        assert sound_actions_2[0].isEnabled()
        sound_actions_2[0].trigger()
        assert any(
            a.action_id == "ACTION_HELLO_SOUND_2"
            and a.action_type == ACTION_TYPE_SOUND
            and a.target_sound == "SOUND_HELLO"
            for a in window.database.actions
        )

        # 2. Create associated sound for PHRASE_HELLO_1 -> SOUND_HELLO_1
        window.select_table("PHRASES")
        proxy_p1 = window._proxy_model.mapFromSource(
            window.table_model.index(phrase_row, sound_col)
        )
        menu_p1 = window.build_context_menu_for_index(proxy_p1)
        assoc_acts = [
            a
            for a in menu_p1.actions()
            if a.text().startswith("Create associated sound (SOUND_HELLO_1)")
        ]
        assert len(assoc_acts) == 1
        assert assoc_acts[0].isEnabled()

        sounds_before = len(window.database.sounds)
        assoc_acts[0].trigger()
        assert len(window.database.sounds) == sounds_before + 1
        created_snd = next(s for s in window.database.sounds if s.sound_id == "SOUND_HELLO_1")
        assert created_snd.effect == "EFFECT_NONE"
        assert created_snd.path == "SOUND_HELLO_1"
        assert window.database.sounds[-1].sound_id == "SOUND_LAST"
        assert window.database.phrases[phrase_row].sound_id == "SOUND_HELLO_1"

        # Now SOUND_HELLO_1 exists -> menu option must be disabled (greyed out)
        menu_after = window.build_context_menu_for_index(
            window._proxy_model.mapFromSource(window.table_model.index(phrase_row, sound_col))
        )
        assoc_after = [
            a
            for a in menu_after.actions()
            if a.text().startswith("Create associated sound (SOUND_HELLO_1)")
        ]
        assert len(assoc_after) == 1
        assert not assoc_after[0].isEnabled()
        assert "ya existe" in assoc_after[0].text()

        # Undo reverts both the Sound creation and Phrase.sound_id link
        window.undo_stack.undo()
        assert len(window.database.sounds) == sounds_before
        assert window.database.phrases[phrase_row].sound_id == "SOUND_HELLO"
    finally:
        window.close()


def test_dialog_option_editor_dialog_colors_duplicate_sound_and_undo(
    qt_app: QApplication,
) -> None:
    window = MainWindow()
    try:
        window.open_excel_file(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        window.select_table("DIALOG_OPTIONS")
        opt_row = next(
            i
            for i, o in enumerate(window.database.dialog_options)
            if o.option_id == "DIALOG_OPTION_GUIDE_HELLO"
        )

        # Verify context menu exposes the DialogOption editor action
        proxy_opt = window._proxy_model.mapFromSource(window.table_model.index(opt_row, 1))
        ctx_menu = window.build_context_menu_for_index(proxy_opt)
        editor_acts = [
            a
            for a in ctx_menu.actions()
            if "DIALOG_OPTION_GUIDE_HELLO" in a.text() and "Editar" in a.text()
        ]
        assert len(editor_acts) == 1
        assert editor_acts[0].isEnabled()

        # Open dialog directly for deterministic interaction without blocking exec()
        dialog = DialogOptionEditorDialog(
            window.database,
            opt_row,
            theme_tokens=window._theme_tokens,
            parent=window,
        )
        try:
            assert dialog.phrase_ids_in_order() == ["PHRASE_HELLO_1", "PHRASE_HELLO_2"]

            # TalkerIndex alternating colors (row 0 = talker 0, row 1 = talker 1)
            bg_row_0 = dialog.row_background_color(0)
            bg_row_1 = dialog.row_background_color(1)
            assert bg_row_0 is not None and bg_row_1 is not None
            assert bg_row_0 != bg_row_1
            assert bg_row_0 == get_talker_colors(0, is_dark=True)[0]
            assert bg_row_1 == get_talker_colors(1, is_dark=True)[0]

            # Duplicate row 0 (PHRASE_HELLO_1) -> PHRASE_HELLO_3 inserted at index 1
            dialog._phrase_table.selectRow(0)
            dialog._phrase_table.setCurrentCell(0, 1)
            duplicated = dialog.duplicate_selected_phrase()
            assert duplicated is not None
            assert duplicated.phrase_id == "PHRASE_HELLO_3"
            assert duplicated.sound_id == "SOUND_NONE"
            assert dialog.phrase_ids_in_order() == [
                "PHRASE_HELLO_1",
                "PHRASE_HELLO_3",
                "PHRASE_HELLO_2",
            ]

            # Create associated sound for PHRASE_HELLO_3 -> SOUND_HELLO_3
            assert dialog.associated_sound_button_enabled()
            created_snd = dialog.create_associated_sound_for_selected()
            assert created_snd is not None
            assert created_snd.sound_id == "SOUND_HELLO_3"
            assert created_snd.path == "SOUND_HELLO_3"
            assert created_snd.effect == "EFFECT_NONE"
            assert not dialog.associated_sound_button_enabled()

            # Add brand new phrase -> PHRASE_HELLO_4
            added = dialog.add_new_phrase()
            assert added.phrase_id == "PHRASE_HELLO_4"
            assert dialog.phrase_ids_in_order() == [
                "PHRASE_HELLO_1",
                "PHRASE_HELLO_3",
                "PHRASE_HELLO_2",
                "PHRASE_HELLO_4",
            ]

            # Move PHRASE_HELLO_4 up one slot
            assert dialog.move_selected_up()
            assert dialog.phrase_ids_in_order() == [
                "PHRASE_HELLO_1",
                "PHRASE_HELLO_3",
                "PHRASE_HELLO_4",
                "PHRASE_HELLO_2",
            ]

            # Add existing phrase PHRASE_STAY
            assert dialog.add_existing_phrase("PHRASE_STAY")
            assert dialog.phrase_ids_in_order()[-1] == "PHRASE_STAY"

            payload = dialog.build_payload()
        finally:
            dialog.close()

        # Commit atomically via MainWindow undo stack
        phrases_before = len(window.database.phrases)
        sounds_before = len(window.database.sounds)
        assert window.apply_dialog_option_edit_payload("DIALOG_OPTION_GUIDE_HELLO", payload)

        assert window.database.dialog_options[opt_row].phrase_ids == [
            "PHRASE_HELLO_1",
            "PHRASE_HELLO_3",
            "PHRASE_HELLO_4",
            "PHRASE_HELLO_2",
            "PHRASE_STAY",
        ]
        assert len(window.database.phrases) == phrases_before + 2
        assert any(
            p.phrase_id == "PHRASE_HELLO_3" and p.sound_id == "SOUND_HELLO_3"
            for p in window.database.phrases
        )
        assert any(p.phrase_id == "PHRASE_HELLO_4" for p in window.database.phrases)
        assert len(window.database.sounds) == sounds_before + 1
        assert any(
            s.sound_id == "SOUND_HELLO_3" and s.path == "SOUND_HELLO_3"
            for s in window.database.sounds
        )

        # Single Undo reverts option, newly added phrases, and newly added sound
        window.undo_stack.undo()
        assert window.database.dialog_options[opt_row].phrase_ids == [
            "PHRASE_HELLO_1",
            "PHRASE_HELLO_2",
        ]
        assert len(window.database.phrases) == phrases_before
        assert len(window.database.sounds) == sounds_before

        # Redo reapplies everything cleanly
        window.undo_stack.redo()
        assert len(window.database.phrases) == phrases_before + 2
        assert len(window.database.sounds) == sounds_before + 1
        assert window.database.dialog_options[opt_row].phrase_ids == [
            "PHRASE_HELLO_1",
            "PHRASE_HELLO_3",
            "PHRASE_HELLO_4",
            "PHRASE_HELLO_2",
            "PHRASE_STAY",
        ]
    finally:
        window.close()
