"""Unit and offscreen Qt tests for Visual Studio-style Back/Forward navigation history."""

import os
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.domain.models import Sprite
from fifth_room_tooling.services.database_service import insert_row, load_from_excel
from fifth_room_tooling.services.navigation_service import (
    NavigationHistory,
    NavigationLocation,
    resolve_location_row,
)
from fifth_room_tooling.ui.app import create_application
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


def test_navigation_history_deduplication_and_forward_truncation() -> None:
    history = NavigationHistory()
    assert not history.can_go_back
    assert not history.can_go_forward

    loc_items = NavigationLocation("ITEMS", "ITEM_BOX", 2)
    loc_sprites = NavigationLocation("SPRITES", "SPRITE_BLANK", 6)
    loc_sounds = NavigationLocation("SOUNDS", "SOUND_HELLO", 2)

    assert history.visit(loc_items) is True
    # Consecutive identical visit is deduplicated
    assert history.visit(NavigationLocation("ITEMS", "ITEM_BOX", 2)) is False
    assert not history.can_go_back

    assert history.visit(loc_sprites) is True
    assert history.can_go_back
    assert not history.can_go_forward
    assert history.peek_back() == loc_items

    # Go back -> returns to ITEMS; forward points to SPRITES
    assert history.go_back() == loc_items
    assert not history.can_go_back
    assert history.can_go_forward
    assert history.peek_forward() == loc_sprites

    # Navigating to a new destination from the middle truncates forward stack
    assert history.visit(loc_sounds) is True
    assert not history.can_go_forward
    assert history.can_go_back
    assert history.peek_back() == loc_items

    # Going back and forward again restores SOUNDS
    assert history.go_back() == loc_items
    assert history.go_forward() == loc_sounds


def test_navigation_location_resolves_by_row_id_after_shifts(sample_workbook_path: Path) -> None:
    db = load_from_excel(sample_workbook_path).database
    loc = NavigationLocation("SPRITES", "SPRITE_GUIDE", 5)
    assert resolve_location_row(db, loc) == 5

    # Insert a new sprite before SPRITE_GUIDE -> index shifts, row_id still resolves accurately
    db.sprites.insert(1, Sprite(index=1, sprite_id="SPRITE_EXTRA", path="", atlas=""))
    db.reindex_all()
    resolved = resolve_location_row(db, loc)
    assert resolved == 6
    assert db.sprites[resolved].sprite_id == "SPRITE_GUIDE"


def test_mainwindow_goto_sprite_blank_back_forward_and_project_reset(
    qt_app: QApplication,
    sample_workbook_path: Path,
) -> None:
    window = MainWindow()
    try:
        sample_file = DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx"
        window.open_excel_file(sample_file)
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)
        assert window.database is not None

        # Setup SPRITE_BLANK on ITEM_BOX and select ITEM_BOX as starting origin
        insert_row(
            window.database,
            "sprites",
            Sprite(index=0, sprite_id="SPRITE_BLANK", path="", atlas=""),
        )
        window.database.items[2].default_sprite_id = "SPRITE_BLANK"
        window.table_model.refresh()
        window._select_source_rows([2])
        # Simulate user selecting row 2 explicitly
        proxy_origin = window._proxy_model.mapFromSource(window.table_model.index(2, 5))
        window._table_view.setCurrentIndex(proxy_origin)

        # Jump via context menu 'Ir a SPRITES: SPRITE_BLANK'
        menu = window.build_context_menu_for_index(proxy_origin)
        goto_action = next(
            a for a in menu.actions() if a.text() == "Ir a SPRITES: SPRITE_BLANK"
        )
        goto_action.trigger()

        assert window.table_model.spec is not None
        assert window.table_model.spec.key == "SPRITES"
        assert window._act_nav_back.isEnabled()
        assert not window._act_nav_forward.isEnabled()
        assert "ITEMS" in window._act_nav_back.toolTip()

        # Press Back -> returns to ITEMS / ITEM_BOX
        assert window.navigate_back()
        assert window.table_model.spec.key == "ITEMS"
        selected_back = window._selected_source_rows()
        assert selected_back == [2]
        assert window.database.items[selected_back[0]].item_id == "ITEM_BOX"
        assert window._act_nav_forward.isEnabled()
        assert "SPRITE_BLANK" in window._act_nav_forward.toolTip()

        # Press Forward -> reopens SPRITES / SPRITE_BLANK
        assert window.navigate_forward()
        assert window.table_model.spec.key == "SPRITES"
        selected_fwd = window._selected_source_rows()
        assert len(selected_fwd) == 1
        assert window.database.sprites[selected_fwd[0]].sprite_id == "SPRITE_BLANK"

        # Switching to a different workbook resets history cleanly
        window.open_excel_file(sample_workbook_path)
        _wait_until(qt_app, lambda: not window._active_workers)
        assert not window.navigation_history.can_go_back
        assert not window.navigation_history.can_go_forward
        assert not window._act_nav_back.isEnabled()
        assert not window._act_nav_forward.isEnabled()
    finally:
        window.close()

