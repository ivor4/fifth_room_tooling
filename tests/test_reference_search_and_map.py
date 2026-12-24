"""Unit and offscreen Qt tests for Find All References and 2D Reference Map."""

import os
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.domain.models import (
    Action,
    ActionCondition,
    Event,
    GameDatabase,
    Item,
    Phrase,
    Room,
    Sound,
    Sprite,
)
from fifth_room_tooling.domain.types import EventRef, NullableBool
from fifth_room_tooling.services.action_quick_create_service import (
    ACTION_TYPE_DESPAWN,
    ACTION_TYPE_EARN_ITEM,
    ACTION_TYPE_EVENT,
    ACTION_TYPE_SPAWN,
    ACTION_TYPE_TRIGGER_ANIMATION,
    build_event_action,
    build_item_despawn_action,
    build_item_obtain_action,
    build_item_spawn_action,
    build_item_trigger_animation_action,
    has_event_action,
    has_item_action,
    make_unique_action_id,
)
from fifth_room_tooling.services.database_service import insert_row, load_from_excel
from fifth_room_tooling.services.reference_graph_service import (
    _REFERENCE_FIELD_SPECS,
    DEFAULT_DISABLED_GRAPH_TABLES,
    GRAPH_EXCLUDED_TABLES,
    EntityKey,
    ReferenceGraphIndex,
    ReferenceGraphSession,
    find_references_to,
)
from fifth_room_tooling.services.reference_service import COLUMN_REFERENCE_RULES
from fifth_room_tooling.ui.app import create_application
from fifth_room_tooling.ui.main_window import MainWindow
from fifth_room_tooling.ui.reference_map_window import ReferenceMapWindow, get_table_node_color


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


def _build_chain_database() -> GameDatabase:
    """Build a 5-degree chain with a diamond path + sentinels to test graph rules."""
    # Chain: ROOM_A -> ITEM_A -> COND_A -> ACTION_A -> PHRASE_A -> SOUND_A
    # Plus diamond/cycle: ROOM_A -> ITEM_B -> COND_A (so COND_A has 2 paths)
    # Plus ROOM_B sharing SOUND_A to verify multiple ROOMS get the same color
    db = GameDatabase(
        rooms=[
            Room(
                index=-1,
                room_id="ROOM_NONE",
                background_sprites=["SPRITE_NONE"],
                background_music=["SOUND_NONE"],
                needed_background_sprites=["SPRITE_NONE"],
                needed_items=["ITEM_NONE"],
                needed_prefabs=["PREFAB_NONE"],
                needed_sounds=["SOUND_NONE"],
                background_action_conditions_6s=["UNCHAIN_NONE"],
                on_entry_conditions=["UNCHAIN_NONE"],
                on_exit_conditions=["UNCHAIN_NONE"],
            ),
            Room(
                index=0,
                room_id="ROOM_A",
                background_sprites=["SPRITE_NONE"],
                background_music=["SOUND_NONE"],
                needed_background_sprites=["SPRITE_NONE"],
                needed_items=["ITEM_A", "ITEM_B"],
                needed_prefabs=["PREFAB_NONE"],
                needed_sounds=["SOUND_NONE"],
                background_action_conditions_6s=["UNCHAIN_NONE"],
                on_entry_conditions=["UNCHAIN_NONE"],
                on_exit_conditions=["UNCHAIN_NONE"],
            ),
            Room(
                index=1,
                room_id="ROOM_B",
                background_sprites=["SPRITE_NONE"],
                background_music=["SOUND_A"],
                needed_background_sprites=["SPRITE_NONE"],
                needed_items=["ITEM_NONE"],
                needed_prefabs=["PREFAB_NONE"],
                needed_sounds=["SOUND_A"],
                background_action_conditions_6s=["UNCHAIN_NONE"],
                on_entry_conditions=["UNCHAIN_NONE"],
                on_exit_conditions=["UNCHAIN_NONE"],
            ),
        ],
        items=[
            Item(
                index=0,
                item_id="ITEM_NONE",
                name_id="NAME_NONE",
                family_type="ITEM_FAMILY_TYPE_NONE",
                sprite_ids=["SPRITE_NONE"],
                default_sprite_id="SPRITE_NONE",
                pickable=False,
                idea=False,
                ext_usable=False,
                sprite_pickable_id="SPRITE_NONE",
                prefab_id="PREFAB_NONE",
                is_prefab_detail=False,
                action_condition_ids=["COND_NONE"],
            ),
            Item(
                index=1,
                item_id="ITEM_A",
                name_id="NAME_NONE",
                family_type="ITEM_FAMILY_TYPE_NONE",
                sprite_ids=["SPRITE_NONE"],
                default_sprite_id="SPRITE_NONE",
                pickable=False,
                idea=False,
                ext_usable=False,
                sprite_pickable_id="SPRITE_NONE",
                prefab_id="PREFAB_NONE",
                is_prefab_detail=False,
                action_condition_ids=["COND_A"],
            ),
            Item(
                index=2,
                item_id="ITEM_B",
                name_id="NAME_NONE",
                family_type="ITEM_FAMILY_TYPE_NONE",
                sprite_ids=["SPRITE_NONE"],
                default_sprite_id="SPRITE_NONE",
                pickable=False,
                idea=False,
                ext_usable=False,
                sprite_pickable_id="SPRITE_NONE",
                prefab_id="PREFAB_NONE",
                is_prefab_detail=False,
                action_condition_ids=["COND_A"],
            ),
        ],
        action_conditions=[
            ActionCondition(
                index=0,
                cond_id="COND_A",
                needed_events=[EventRef("EVENT_NONE")],
                needed_moment_day="MOMENT_ANY",
                src_char="CHARACTER_NONE",
                src_item="ITEM_NONE",
                action_ok="INTERACTION_NONE",
                action_waypoint_tag="",
                triggered_actions=["ACTION_A"],
            )
        ],
        actions=[
            Action(
                index=0,
                action_id="ACTION_A",
                wait_for_end=False,
                action_type="ACTION_TYPE_NONE",
                target_item="ITEM_NONE",
                target_sprite="SPRITE_NONE",
                target_character="CHARACTER_NONE",
                target_memento="MEMENTO_NONE",
                target_events=[EventRef("EVENT_NONE")],
                target_decision="DECISION_NONE",
                target_moment_of_day="MOMENT_ANY",
                target_dialogue="DIALOG_NONE",
                target_dialogue_option="DIALOG_OPTION_NONE",
                target_phrase="PHRASE_A",
                trigger_animation="ANIMATION_TRIGGER_ZERO",
                target_animation="ANIMATION_NONE",
                target_sound="SOUND_NONE",
                target_scene="ROOM_NONE",
                target_waypoint_tag="",
                option_bool_nullable_1=NullableBool.NONE,
                option_bool_nullable_2=NullableBool.NONE,
                option_int=0,
                delay_ms=0,
                custom_function="CUSTOM_FUNCTION_NONE",
                target_card_game="CARD_GAME_NONE",
            )
        ],
        phrases=[
            Phrase(
                index=0,
                phrase_id="PHRASE_A",
                talker_index=0,
                sound_id="SOUND_A",
                animation_trigger_talker_1="ANIMATION_TRIGGER_ZERO",
                animation_trigger_talker_2="ANIMATION_TRIGGER_ZERO",
                animation_trigger_talker_3="ANIMATION_TRIGGER_ZERO",
                text_english="Hello",
                text_spanish="Hola",
            )
        ],
        sounds=[
            Sound(index=0, sound_id="SOUND_NONE", effect="", path=""),
            Sound(index=1, sound_id="SOUND_A", effect="", path="sfx/a.wav"),
        ],
        sprites=[
            Sprite(index=0, sprite_id="SPRITE_NONE", path="", atlas=""),
        ],
    )
    return db


def test_reference_field_specs_cover_all_editable_fk_rules() -> None:
    covered = {(spec.source_table, spec.column_header) for spec in _REFERENCE_FIELD_SPECS}
    expected = {
        (table, col)
        for (table, col), rule in COLUMN_REFERENCE_RULES.items()
        if rule.target_table is not None and not (table == "MEMENTO_PARENTS" and col == "Children")
    }
    assert expected == covered


def test_find_references_to_finds_all_referencing_tables_including_negated_events(
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database

    # SPRITE_BOX_CLOSED referenced by ITEMS (Sprites & DefaultSprite)
    sprite_refs = find_references_to(db, "SPRITES", "SPRITE_BOX_CLOSED")
    assert any(
        r.source_table == "ITEMS" and r.source_id == "ITEM_BOX" and r.column_header == "Sprites"
        for r in sprite_refs
    )
    assert any(
        r.source_table == "ITEMS"
        and r.source_id == "ITEM_BOX"
        and r.column_header == "DefaultSprite"
        for r in sprite_refs
    )

    # ITEM_BOX referenced across ROOMS, ACTIONS, MEMENTO_PARENTS, etc.
    item_refs = find_references_to(db, "ITEMS", "ITEM_BOX")
    item_ref_tables = {r.source_table for r in item_refs}
    assert "ROOMS" in item_ref_tables
    assert "ACTIONS" in item_ref_tables

    # EVENT_BOX_OPENED matches both positive and (NOT)EVENT_BOX_OPENED, even via EVENT_COMBIS
    event_refs = find_references_to(db, "EVENT_COMBIS", "(NOT)EVENT_BOX_OPENED")
    assert any(
        r.source_table == "ACTION_CONDITIONS" and r.raw_token == "(NOT)EVENT_BOX_OPENED"
        for r in event_refs
    )
    assert any(r.source_table == "ACTIONS" for r in event_refs)
    assert any(r.source_table == "UNCHAIN_CONDITIONS" for r in event_refs)

    # SOUND_HELLO referenced by PHRASES.Sound and ROOMS.NeededSounds
    sound_refs = find_references_to(db, "SOUNDS", "SOUND_HELLO")
    assert any(r.source_table == "PHRASES" and r.column_header == "Sound" for r in sound_refs)


def test_graph_session_loads_degrees_1_and_2_expands_on_demand_and_never_repeats() -> None:
    db = _build_chain_database()
    index = ReferenceGraphIndex(db)
    root = EntityKey("ROOMS", "ROOM_A")
    # Explicitly pass disabled_tables=() to test pure 5-degree traversal across PHRASES & SOUNDS
    session = ReferenceGraphSession(
        index,
        root,
        initial_depth=2,
        include_sentinels=False,
        disabled_tables=(),
    )

    # Degree 0: ROOM_A; Degree 1: ITEM_A, ITEM_B; Degree 2: COND_A (via both ITEM_A & ITEM_B)
    expected_initial = {
        EntityKey("ROOMS", "ROOM_A"),
        EntityKey("ITEMS", "ITEM_A"),
        EntityKey("ITEMS", "ITEM_B"),
        EntityKey("ACTION_CONDITIONS", "COND_A"),
    }
    assert set(session.loaded_nodes) == expected_initial
    # Strict uniqueness even with diamond paths ROOM_A->ITEM_A->COND_A and ROOM_A->ITEM_B->COND_A
    assert len(session.loaded_nodes) == len(set(session.loaded_nodes))
    assert EntityKey("ACTIONS", "ACTION_A") not in session.loaded_nodes
    assert session.unloaded_neighbor_count(EntityKey("ACTION_CONDITIONS", "COND_A")) == 1
    assert not session.is_fully_loaded()

    # Expand COND_A on demand -> loads degree 3 (ACTION_A), NOT degree 4 (PHRASE_A)
    delta3 = session.expand_node(EntityKey("ACTION_CONDITIONS", "COND_A"), depth=1)
    assert delta3.added_nodes == (EntityKey("ACTIONS", "ACTION_A"),)
    assert EntityKey("PHRASES", "PHRASE_A") not in session.loaded_nodes
    assert len(session.loaded_nodes) == len(set(session.loaded_nodes))

    # Expand ALL -> loads remaining degrees (PHRASE_A, SOUND_A, ROOM_B) with zero duplicates
    delta_all = session.expand_all()
    assert set(delta_all.added_nodes) == {
        EntityKey("PHRASES", "PHRASE_A"),
        EntityKey("SOUNDS", "SOUND_A"),
        EntityKey("ROOMS", "ROOM_B"),
    }
    assert session.is_fully_loaded()
    assert len(session.loaded_nodes) == len(set(session.loaded_nodes)) == 8
    # Sentinels like ITEM_NONE were NOT pulled in
    assert EntityKey("ITEMS", "ITEM_NONE") not in session.loaded_nodes


def test_graph_excludes_catalog_tables_and_defaults_disabled_types(
    sample_workbook_path: Path,
) -> None:
    db = load_from_excel(sample_workbook_path).database
    index = ReferenceGraphIndex(db)

    expected_excluded = {
        "ITEM_FAMILY_TYPES",
        "ACTION_TYPES",
        "INTERACTIONS",
        "MOMENT_TYPES",
        "ANIMATION_TRIGGERS",
    }
    assert expected_excluded == GRAPH_EXCLUDED_TABLES

    expected_default_disabled = {
        "SOUNDS",
        "SPRITES",
        "CHARACTER_TYPES",
        "NAMES",
        "PHRASES",
    }
    assert expected_default_disabled == DEFAULT_DISABLED_GRAPH_TABLES

    # Even with all user-toggles enabled and sentinels included, excluded tables never appear
    item_box = EntityKey("ITEMS", "ITEM_BOX")
    session_all = ReferenceGraphSession(
        index,
        item_box,
        initial_depth=2,
        include_sentinels=True,
        disabled_tables=(),
    )
    session_all.expand_all()
    loaded_tables = {node.table_key for node in session_all.loaded_nodes}
    assert loaded_tables.isdisjoint(GRAPH_EXCLUDED_TABLES)

    # Reverse reference search ('Find All References') still works for excluded catalog tables
    family_id = next(it.family_type for it in db.items if it.item_id == "ITEM_BOX")
    family_refs = find_references_to(db, "ITEM_FAMILY_TYPES", family_id)
    assert any(r.source_table == "ITEMS" and r.source_id == "ITEM_BOX" for r in family_refs)

    # Default session keeps SOUNDS, SPRITES, CHARACTER_TYPES, NAMES, PHRASES disabled
    default_session = ReferenceGraphSession(index, item_box, initial_depth=2)
    default_session.expand_all()
    default_tables = {node.table_key for node in default_session.loaded_nodes}
    assert default_tables.isdisjoint(DEFAULT_DISABLED_GRAPH_TABLES)
    # Yet available_component_tables still exposes them for the interactive legend
    assert "SPRITES" in default_session.available_component_tables()
    assert "NAMES" in default_session.available_component_tables()


def test_mainwindow_find_all_references_context_menu_tab_and_double_click_navigation(
    qt_app: QApplication,
) -> None:
    window = MainWindow()
    try:
        window.open_excel_file(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        # Right-click ITEM_BOX.DefaultSprite (SPRITE_BOX_CLOSED) in ITEMS
        window.select_table("ITEMS")
        box_row = next(i for i, it in enumerate(window.database.items) if it.item_id == "ITEM_BOX")
        default_sprite_col = 5
        proxy_idx = window._proxy_model.mapFromSource(
            window.table_model.index(box_row, default_sprite_col)
        )
        menu = window.build_context_menu_for_index(proxy_idx)

        ref_actions = [
            a for a in menu.actions() if a.text() == "Buscar referencias de SPRITE_BOX_CLOSED"
        ]
        map_actions = [
            a for a in menu.actions() if a.text() == "Mapa de referencias de SPRITE_BOX_CLOSED"
        ]
        assert len(ref_actions) == 1
        assert len(map_actions) == 1

        # Trigger "Find All References" -> opens Visual Studio-style tab in bottom panel
        ref_actions[0].trigger()
        qt_app.processEvents()

        target_key = EntityKey("SPRITES", "SPRITE_BOX_CLOSED")
        assert target_key in window.reference_tabs
        ref_tab = window.reference_tabs[target_key]
        assert window.bottom_tabs.currentWidget() is ref_tab
        assert ref_tab.usages_model.rowCount() >= 2

        # Navigate away to ROOMS, then double-click the ITEMS / ITEM_BOX result row
        window.select_table("ROOMS")
        assert window.table_model.spec is not None
        assert window.table_model.spec.key == "ROOMS"

        items_proxy_row = None
        for r in range(ref_tab.proxy_model.rowCount()):
            if (
                ref_tab.proxy_model.index(r, 0).data() == "ITEMS"
                and ref_tab.proxy_model.index(r, 1).data() == "ITEM_BOX"
            ):
                items_proxy_row = ref_tab.proxy_model.index(r, 0)
                break
        assert items_proxy_row is not None
        ref_tab.table_view.doubleClicked.emit(items_proxy_row)
        qt_app.processEvents()

        assert window.table_model.spec.key == "ITEMS"
        selected = window._selected_source_rows()
        assert len(selected) == 1
        assert window.database.items[selected[0]].item_id == "ITEM_BOX"
    finally:
        window.close()


def test_reference_map_window_colors_zoom_on_demand_expand_load_all_and_navigation(
    qt_app: QApplication,
) -> None:
    db = _build_chain_database()
    map_win = ReferenceMapWindow(db, EntityKey("ROOMS", "ROOM_A"))
    try:
        # Initial load: only degrees 0, 1, 2 (4 unique nodes)
        assert len(map_win.node_items) == 4
        assert EntityKey("ACTIONS", "ACTION_A") not in map_win.node_items

        # PHRASES & SOUNDS appear in the legend but are disabled by default
        dots = map_win.legend_dot_buttons()
        assert "PHRASES" in dots and "SOUNDS" in dots
        assert not map_win.is_table_filter_enabled("PHRASES")
        assert not map_win.is_table_filter_enabled("SOUNDS")
        assert map_win.is_table_filter_enabled("ROOMS")

        # Color schema: distinct colors for ROOMS, ITEMS, ACTIONS
        assert get_table_node_color("ROOMS") != get_table_node_color("ITEMS")
        assert get_table_node_color("ROOMS") != get_table_node_color("ACTIONS")
        assert get_table_node_color("ITEMS") != get_table_node_color("ACTIONS")

        # Click expandable degree-2 node COND_A -> loads degree 3 (ACTION_A) on demand
        cond_key = EntityKey("ACTION_CONDITIONS", "COND_A")
        assert map_win.node_items[cond_key].unloaded_count == 1
        map_win.handle_node_click(cond_key)
        qt_app.processEvents()
        assert EntityKey("ACTIONS", "ACTION_A") in map_win.node_items
        # PHRASES is still disabled by default, so PHRASE_A is not loaded yet
        assert EntityKey("PHRASES", "PHRASE_A") not in map_win.node_items
        assert map_win.node_items[cond_key].unloaded_count == 0

        # Click color dots in legend to enable PHRASES and SOUNDS
        map_win.legend_dot_buttons()["PHRASES"].click()
        qt_app.processEvents()
        map_win.legend_dot_buttons()["SOUNDS"].click()
        qt_app.processEvents()
        assert map_win.is_table_filter_enabled("PHRASES")
        assert map_win.is_table_filter_enabled("SOUNDS")

        # Zoom controls work
        before_zoom = map_win.graphics_view.zoom_factor
        map_win.graphics_view.zoom_in()
        assert map_win.graphics_view.zoom_factor > before_zoom
        map_win.graphics_view.zoom_out()

        # Click "Load ALL" button -> loads all remaining degrees with zero duplicate elements
        assert map_win._btn_load_all.isEnabled()
        map_win._btn_load_all.click()
        qt_app.processEvents()

        assert len(map_win.node_items) == 8
        assert EntityKey("SOUNDS", "SOUND_A") in map_win.node_items
        assert EntityKey("ROOMS", "ROOM_B") in map_win.node_items
        assert not map_win._btn_load_all.isEnabled()

        # Clicking the color dot for SOUNDS disables it and hides SOUND_A
        map_win.legend_dot_buttons()["SOUNDS"].click()
        qt_app.processEvents()
        assert not map_win.is_table_filter_enabled("SOUNDS")
        assert EntityKey("SOUNDS", "SOUND_A") not in map_win.node_items

        # Re-enabling SOUNDS brings SOUND_A and ROOM_B right back (preserving Load ALL state)
        map_win.legend_dot_buttons()["SOUNDS"].click()
        qt_app.processEvents()
        assert EntityKey("SOUNDS", "SOUND_A") in map_win.node_items
        assert EntityKey("ROOMS", "ROOM_B") in map_win.node_items

        # Same color for ROOM_A and ROOM_B; different color from ACTION_A and ITEM_A
        room_a_color = map_win.node_items[EntityKey("ROOMS", "ROOM_A")].accent_color.name()
        room_b_color = map_win.node_items[EntityKey("ROOMS", "ROOM_B")].accent_color.name()
        action_color = map_win.node_items[EntityKey("ACTIONS", "ACTION_A")].accent_color.name()
        item_color = map_win.node_items[EntityKey("ITEMS", "ITEM_A")].accent_color.name()
        assert room_a_color == room_b_color
        assert room_a_color != action_color
        assert room_a_color != item_color
        assert action_color != item_color
    finally:
        map_win.close()


def test_mainwindow_opens_reference_map_from_context_menu_and_navigates_back(
    qt_app: QApplication,
) -> None:
    window = MainWindow()
    try:
        window.open_excel_file(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        window.select_table("ROOMS")
        sample_row = next(
            i for i, r in enumerate(window.database.rooms) if r.room_id == "ROOM_SAMPLE"
        )
        proxy_idx = window._proxy_model.mapFromSource(window.table_model.index(sample_row, 1))
        menu = window.build_context_menu_for_index(proxy_idx)
        map_actions = [
            a for a in menu.actions() if a.text() == "Mapa de referencias de ROOM_SAMPLE"
        ]
        assert len(map_actions) == 1

        map_actions[0].trigger()
        qt_app.processEvents()

        assert len(window.reference_map_windows) == 1
        map_win = window.reference_map_windows[0]
        assert map_win.session.root == EntityKey("ROOMS", "ROOM_SAMPLE")
        assert EntityKey("ITEMS", "ITEM_BOX") in map_win.node_items

        # Navigate from Reference Map node back into MainWindow
        map_win.navigate_to_node(EntityKey("ITEMS", "ITEM_BOX"))
        qt_app.processEvents()
        assert window.table_model.spec is not None
        assert window.table_model.spec.key == "ITEMS"
        selected = window._selected_source_rows()
        assert len(selected) == 1
        assert window.database.items[selected[0]].item_id == "ITEM_BOX"
    finally:
        window.close()


def test_quick_action_builders_defaults_naming_and_suffixes(sample_workbook_path: Path) -> None:
    db = load_from_excel(sample_workbook_path).database

    # Event set/reset existence on sample fixture (EVENT_BOX_OPENED already has both)
    assert has_event_action(db, "EVENT_BOX_OPENED", negated=False)
    assert has_event_action(db, "EVENT_BOX_OPENED", negated=True)
    assert not has_event_action(db, "EVENT_NEW_FLAG", negated=False)
    assert not has_event_action(db, "EVENT_NEW_FLAG", negated=True)

    ev_set = build_event_action(db, "EVENT_NEW_FLAG", negated=False)
    assert ev_set.action_id == "ACTION_NEW_FLAG_SET"
    assert ev_set.action_type == ACTION_TYPE_EVENT
    assert ev_set.target_events == [EventRef("EVENT_NEW_FLAG", negated=False)]
    assert ev_set.target_item == "ITEM_NONE"
    assert ev_set.target_sprite == "SPRITE_NONE"
    assert ev_set.trigger_animation == "ANIMATION_TRIGGER_ZERO"
    assert ev_set.option_bool_nullable_1 is NullableBool.NONE
    assert ev_set.delay_ms == 0

    ev_reset = build_event_action(db, "EVENT_NEW_FLAG", negated=True)
    assert ev_reset.action_id == "ACTION_NEW_FLAG_RESET"
    assert ev_reset.target_events == [EventRef("EVENT_NEW_FLAG", negated=True)]

    # Item actions + automatic suffix when ACTION_ID already exists
    spawn = build_item_spawn_action(db, "ITEM_BOX")
    assert spawn.action_id == "ACTION_BOX_SPAWN"
    assert spawn.action_type == ACTION_TYPE_SPAWN
    assert spawn.target_item == "ITEM_BOX"
    assert spawn.target_events == [EventRef("EVENT_NONE")]

    insert_row(db, "actions", spawn)
    assert has_item_action(db, "ITEM_BOX", ACTION_TYPE_SPAWN)
    assert make_unique_action_id(db, "ACTION_BOX_SPAWN") == "ACTION_BOX_SPAWN_2"

    despawn = build_item_despawn_action(db, "ITEM_BOX")
    assert despawn.action_id == "ACTION_BOX_DESPAWN"
    assert despawn.action_type == ACTION_TYPE_DESPAWN
    assert despawn.target_item == "ITEM_BOX"

    obtain = build_item_obtain_action(db, "ITEM_BOX")
    assert obtain.action_id == "ACTION_BOX_OBTAIN"
    assert obtain.action_type == ACTION_TYPE_EARN_ITEM
    assert obtain.target_item == "ITEM_BOX"

    anim = build_item_trigger_animation_action(db, "ITEM_BOX", "ANIMATION_TRIGGER_TALK_ONE")
    assert anim.action_id == "ACTION_BOX_ANIMATE_TALK_ONE"
    assert anim.action_type == ACTION_TYPE_TRIGGER_ANIMATION
    assert anim.target_item == "ITEM_BOX"
    assert anim.trigger_animation == "ANIMATION_TRIGGER_TALK_ONE"
    insert_row(db, "actions", anim)
    anim_2 = build_item_trigger_animation_action(db, "ITEM_BOX", "ANIMATION_TRIGGER_TALK_ONE")
    assert anim_2.action_id == "ACTION_BOX_ANIMATE_TALK_ONE_2"


def test_mainwindow_context_menu_event_and_item_quick_actions(qt_app: QApplication) -> None:
    window = MainWindow()
    try:
        window.open_excel_file(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx")
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None
        db = window.database

        # 1. Existing event EVENT_BOX_OPENED already has Set & Reset -> both disabled
        window.select_table("EVENTS")
        ev_box_row = next(i for i, e in enumerate(db.events) if e.event_id == "EVENT_BOX_OPENED")
        proxy_ev_box = window._proxy_model.mapFromSource(window.table_model.index(ev_box_row, 1))
        menu_ev_box = window.build_context_menu_for_index(proxy_ev_box)
        set_disabled = [a for a in menu_ev_box.actions() if "Crear acción de set" in a.text()]
        reset_disabled = [a for a in menu_ev_box.actions() if "Crear acción de reset" in a.text()]
        assert len(set_disabled) == 1 and not set_disabled[0].isEnabled()
        assert len(reset_disabled) == 1 and not reset_disabled[0].isEnabled()

        # 2. New event EVENT_DOOR_UNLOCKED -> both Set & Reset enabled; triggering creates Actions
        insert_row(db, "events", Event(index=0, event_id="EVENT_DOOR_UNLOCKED"))
        window.select_table("EVENTS")
        ev_new_row = next(
            i for i, e in enumerate(db.events) if e.event_id == "EVENT_DOOR_UNLOCKED"
        )
        proxy_ev_new = window._proxy_model.mapFromSource(window.table_model.index(ev_new_row, 1))
        menu_ev_new = window.build_context_menu_for_index(proxy_ev_new)
        act_set = next(a for a in menu_ev_new.actions() if "Crear acción de set" in a.text())
        act_reset = next(a for a in menu_ev_new.actions() if "Crear acción de reset" in a.text())
        assert act_set.isEnabled() and act_reset.isEnabled()

        act_set.trigger()
        qt_app.processEvents()
        assert any(
            a.action_id == "ACTION_DOOR_UNLOCKED_SET"
            and a.action_type == ACTION_TYPE_EVENT
            and a.target_events == [EventRef("EVENT_DOOR_UNLOCKED", negated=False)]
            for a in db.actions
        )
        assert db.actions[-1].action_id == "ACTION_LAST"

        # Now Set is disabled while Reset stays enabled
        window.select_table("EVENTS")
        proxy_ev_new = window._proxy_model.mapFromSource(window.table_model.index(ev_new_row, 1))
        menu_after_set = window.build_context_menu_for_index(proxy_ev_new)
        act_set_after = next(
            a for a in menu_after_set.actions() if "Crear acción de set" in a.text()
        )
        act_reset_after = next(
            a for a in menu_after_set.actions() if "Crear acción de reset" in a.text()
        )
        assert not act_set_after.isEnabled()
        assert act_reset_after.isEnabled()

        act_reset_after.trigger()
        qt_app.processEvents()
        assert any(
            a.action_id == "ACTION_DOOR_UNLOCKED_RESET"
            and a.action_type == ACTION_TYPE_EVENT
            and a.target_events == [EventRef("EVENT_DOOR_UNLOCKED", negated=True)]
            for a in db.actions
        )

        # 3. Item ITEM_BOX (initially non-pickable) -> Spawn, Despawn, TriggerAnimation; NO Obtain
        window.select_table("ITEMS")
        box_row = next(i for i, it in enumerate(db.items) if it.item_id == "ITEM_BOX")
        db.items[box_row].pickable = False
        proxy_box = window._proxy_model.mapFromSource(window.table_model.index(box_row, 1))
        menu_box = window.build_context_menu_for_index(proxy_box)
        assert any("Spawn (ITEM_BOX)" in a.text() and a.isEnabled() for a in menu_box.actions())
        assert any("Despawn (ITEM_BOX)" in a.text() and a.isEnabled() for a in menu_box.actions())
        assert not any("ObtainItem" in a.text() for a in menu_box.actions())

        # TriggerAnimation submenu lists all ANIMATION_TRIGGER_IDs
        trig_action = next(a for a in menu_box.actions() if "TriggerAnimation" in a.text())
        trig_submenu = trig_action.menu()
        assert trig_submenu is not None
        submenu_labels = [a.text() for a in trig_submenu.actions()]
        assert "ANIMATION_TRIGGER_ZERO" in submenu_labels
        assert "ANIMATION_TRIGGER_TALK_ONE" in submenu_labels

        # Trigger Spawn & TriggerAnimation -> creates Actions before ACTION_LAST
        next(a for a in menu_box.actions() if "Spawn (ITEM_BOX)" in a.text()).trigger()
        qt_app.processEvents()
        next(a for a in trig_submenu.actions() if a.text() == "ANIMATION_TRIGGER_TALK_ONE").trigger()
        qt_app.processEvents()
        assert any(
            a.action_id == "ACTION_BOX_SPAWN"
            and a.action_type == ACTION_TYPE_SPAWN
            and a.target_item == "ITEM_BOX"
            for a in db.actions
        )
        assert any(
            a.action_id == "ACTION_BOX_ANIMATE_TALK_ONE"
            and a.action_type == ACTION_TYPE_TRIGGER_ANIMATION
            and a.target_item == "ITEM_BOX"
            and a.trigger_animation == "ANIMATION_TRIGGER_TALK_ONE"
            for a in db.actions
        )

        # 4. Make ITEM_BOX pickable -> ObtainItem now appears enabled; Spawn is disabled
        db.items[box_row].pickable = True
        window.select_table("ITEMS")
        proxy_box_pick = window._proxy_model.mapFromSource(window.table_model.index(box_row, 1))
        menu_box_pick = window.build_context_menu_for_index(proxy_box_pick)
        spawn_after = next(a for a in menu_box_pick.actions() if "Spawn (ITEM_BOX)" in a.text())
        obtain_act = next(
            a for a in menu_box_pick.actions() if "ObtainItem (ITEM_BOX)" in a.text()
        )
        assert not spawn_after.isEnabled()
        assert obtain_act.isEnabled()

        obtain_act.trigger()
        qt_app.processEvents()
        assert any(
            a.action_id == "ACTION_BOX_OBTAIN"
            and a.action_type == ACTION_TYPE_EARN_ITEM
            and a.target_item == "ITEM_BOX"
            for a in db.actions
        )

        # Undo removes the last quick-created action cleanly
        window.undo_stack.undo()
        qt_app.processEvents()
        assert not any(a.action_id == "ACTION_BOX_OBTAIN" for a in db.actions)
    finally:
        window.close()
