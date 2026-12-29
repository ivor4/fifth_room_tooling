"""Offscreen Qt tests for per-table Qt view caching, targeted invalidation, and 1-click combo."""

import os
import time
from collections.abc import Callable

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.domain.models import Action
from fifth_room_tooling.domain.types import EventRef, NullableBool
from fifth_room_tooling.services.reference_service import get_affected_table_keys
from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.delegates import SearchableComboBox
from fifth_room_tooling.ui.main_window import MainWindow
from fifth_room_tooling.ui.models import COLUMN_OPTIONS_ROLE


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


def test_qt_table_elements_are_cached_across_navigations(qt_app: QApplication) -> None:
    window = MainWindow()
    try:
        window.open_csv_directory(DEFAULT_SAMPLES_DIR / "minimal_valid_csv")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        # Populate ACTIONS with 300 rows to mimic a large table navigation
        base_action = window.database.actions[1]
        for idx in range(300):
            window.database.actions.insert(
                len(window.database.actions) - 1,
                Action(
                    index=0,
                    action_id=f"ACTION_BULK_{idx:03d}",
                    wait_for_end=base_action.wait_for_end,
                    action_type=base_action.action_type,
                    target_item=base_action.target_item,
                    target_sprite=base_action.target_sprite,
                    target_character=base_action.target_character,
                    target_memento=base_action.target_memento,
                    target_events=[EventRef("EVENT_NONE")],
                    target_decision=base_action.target_decision,
                    target_moment_of_day=base_action.target_moment_of_day,
                    target_dialogue=base_action.target_dialogue,
                    target_dialogue_option=base_action.target_dialogue_option,
                    target_phrase=base_action.target_phrase,
                    trigger_animation=base_action.trigger_animation,
                    target_animation=base_action.target_animation,
                    target_sound=base_action.target_sound,
                    target_scene=base_action.target_scene,
                    target_waypoint_tag="",
                    option_bool_nullable_1=NullableBool.NONE,
                    option_bool_nullable_2=NullableBool.NONE,
                    option_int=0,
                    delay_ms=0,
                    custom_function=base_action.custom_function,
                    target_card_game=base_action.target_card_game,
                ),
            )
        window.database.reindex_all()

        # First visit to ACTIONS creates and caches its Qt view/model/proxy/delegate
        window.select_table("ACTIONS")
        actions_view = window._table_view
        actions_model = window.table_model
        actions_proxy = window._proxy_model
        actions_delegate = window._table_delegate
        actions_version_v1 = window.table_cache_version("ACTIONS")
        assert actions_model.rowCount() >= 305

        # Visit ITEMS and SPRITES
        window.select_table("ITEMS")
        items_view = window._table_view
        items_model = window.table_model
        assert items_view is not actions_view
        assert items_model is not actions_model

        window.select_table("SPRITES")
        assert {"ITEMS", "ACTIONS", "SPRITES"}.issubset(window.cached_table_keys())

        # Navigating back to ACTIONS reuses the exact cached Qt instances without renewing
        window.select_table("ACTIONS")
        assert window._table_view is actions_view
        assert window.table_model is actions_model
        assert window._proxy_model is actions_proxy
        assert window._table_delegate is actions_delegate
        assert window.table_cache_version("ACTIONS") == actions_version_v1

        # Navigating back to ITEMS reuses its cached instances too
        window.select_table("ITEMS")
        assert window._table_view is items_view
        assert window.table_model is items_model
    finally:
        window.close()


def test_mutations_renew_only_affected_table_caches(qt_app: QApplication) -> None:
    # Pure dependency check
    sprite_affected = get_affected_table_keys("SPRITES")
    assert {"SPRITES", "ITEMS", "ACTIONS", "ROOMS", "MEMENTO_PARENTS"}.issubset(sprite_affected)
    assert "SOUNDS" not in sprite_affected
    assert "PHRASES" not in sprite_affected

    window = MainWindow()
    try:
        window.open_csv_directory(DEFAULT_SAMPLES_DIR / "minimal_valid_csv")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        # Warm caches for affected (ITEMS, ACTIONS) and unaffected (SOUNDS, PHRASES) tables
        for key in ("ITEMS", "ACTIONS", "SOUNDS", "PHRASES", "EVENT_COMBIS", "SPRITES"):
            window.select_table(key)

        items_v1 = window.table_cache_version("ITEMS")
        actions_v1 = window.table_cache_version("ACTIONS")
        sounds_v1 = window.table_cache_version("SOUNDS")
        phrases_v1 = window.table_cache_version("PHRASES")
        events_combi_v1 = window.table_cache_version("EVENT_COMBIS")

        # Mutate SPRITES: add a new row and rename it to SPRITE_CACHED_TEST
        window.add_row_to_current_table()
        new_sprite_row = window.table_model.rowCount() - 2
        assert window.table_model.setData(
            window.table_model.index(new_sprite_row, 1),
            "SPRITE_CACHED_TEST",
        )

        # Affected tables (ITEMS, ACTIONS) are dirty; unaffected (SOUNDS, PHRASES) stay clean
        assert window.is_table_cache_dirty("ITEMS")
        assert window.is_table_cache_dirty("ACTIONS")
        assert not window.is_table_cache_dirty("SOUNDS")
        assert not window.is_table_cache_dirty("PHRASES")
        assert not window.is_table_cache_dirty("EVENT_COMBIS")

        # Visiting unaffected tables does NOT renew their cache
        window.select_table("SOUNDS")
        assert window.table_cache_version("SOUNDS") == sounds_v1
        window.select_table("PHRASES")
        assert window.table_cache_version("PHRASES") == phrases_v1

        # Visiting affected ITEMS renews its cache and exposes SPRITE_CACHED_TEST in dropdown
        window.select_table("ITEMS")
        assert not window.is_table_cache_dirty("ITEMS")
        assert window.table_cache_version("ITEMS") > items_v1
        item_sprite_opts = window.table_model.data(
            window.table_model.index(2, 5),
            COLUMN_OPTIONS_ROLE,
        )
        assert isinstance(item_sprite_opts, list)
        assert "SPRITE_CACHED_TEST" in item_sprite_opts

        # Visiting affected ACTIONS renews its cache and exposes SPRITE_CACHED_TEST
        window.select_table("ACTIONS")
        assert not window.is_table_cache_dirty("ACTIONS")
        assert window.table_cache_version("ACTIONS") > actions_v1
        action_sprite_opts = window.table_model.data(
            window.table_model.index(1, 5),
            COLUMN_OPTIONS_ROLE,
        )
        assert isinstance(action_sprite_opts, list)
        assert "SPRITE_CACHED_TEST" in action_sprite_opts

        # Derived table invalidation: adding an EVENT renews EVENT_COMBIS cache
        window.select_table("EVENTS")
        window.add_row_to_current_table()
        assert window.is_table_cache_dirty("EVENT_COMBIS")
        window.select_table("EVENT_COMBIS")
        assert window.table_cache_version("EVENT_COMBIS") > events_combi_v1
        combi_ids = [
            window.table_model.data(window.table_model.index(r, 1))
            for r in range(window.table_model.rowCount())
        ]
        assert "EVENT_NEW" in combi_ids
        assert "(NOT)EVENT_NEW" in combi_ids
    finally:
        window.close()


def test_single_click_opens_searchable_combobox_popup_for_sprite_sound_item(
    qt_app: QApplication,
) -> None:
    window = MainWindow()
    window.show()
    try:
        window.open_csv_directory(DEFAULT_SAMPLES_DIR / "minimal_valid_csv")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None
        qt_app.processEvents()

        # Verify single-click opens SearchableComboBox + visible searchable popup without typing
        # for SPRITE_, SOUND_, and ITEM_ typed reference columns
        test_cases = [
            ("ITEMS", 2, 5, "SPRITE_BOX_OPEN", "open"),  # DefaultSprite -> SPRITES
            ("ACTIONS", 1, 4, "ITEM_NPC_GUIDE", "guide"),  # TargetItem -> ITEMS
            ("ACTIONS", 1, 5, "SPRITE_GUIDE", "guide"),  # TargetSprite -> SPRITES
            ("ACTIONS", 1, 16, "SOUND_HELLO", "hello"),  # TargetSound -> SOUNDS
            ("PHRASES", 1, 3, "SOUND_HELLO", "hello"),  # Sound -> SOUNDS
        ]

        for table_key, row_idx, col_idx, expected_opt, partial_query in test_cases:
            window.select_table(table_key)
            qt_app.processEvents()

            src_idx = window.table_model.index(row_idx, col_idx)
            proxy_idx = window._proxy_model.mapFromSource(src_idx)
            assert proxy_idx.isValid()

            window._table_view.scrollTo(proxy_idx)
            qt_app.processEvents()
            cell_rect = window._table_view.visualRect(proxy_idx)
            assert cell_rect.isValid()

            viewport = window._table_view.viewport()
            assert viewport is not None

            # One single left-click on the cell
            QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=cell_rect.center())
            qt_app.processEvents()

            editors = viewport.findChildren(SearchableComboBox)
            assert editors, f"Expected SearchableComboBox on 1-click for {table_key} col {col_idx}"
            editor = editors[-1]

            # Wait for scheduled searchable popup to open without typing anything
            _wait_until(
                qt_app,
                lambda ed=editor: (
                    ed.completer() is not None
                    and ed.completer().popup() is not None
                    and ed.completer().popup().isVisible()
                ),
            )

            # All catalog entries are already visible before typing
            initial_suggestions = editor.filtered_suggestions()
            assert len(initial_suggestions) >= 3
            assert expected_opt in initial_suggestions

            # Existing partial search filters the already-open dropdown live
            editor.apply_search_query(partial_query)
            filtered = editor.filtered_suggestions()
            assert expected_opt in filtered
            assert all(partial_query in item.lower() for item in filtered)

            # Selecting an item commits immediately into the model
            editor._on_completion_activated(expected_opt)
            qt_app.processEvents()
            assert window.table_model.data(src_idx, Qt.ItemDataRole.DisplayRole) == expected_opt
    finally:
        window.close()
