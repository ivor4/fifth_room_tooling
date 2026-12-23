"""Tests for CSV directory import, UI CSV folder loading, and zero-diff dummy CSV roundtrip."""

import csv
import difflib
import os
import time
from collections.abc import Callable, Sequence
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from fifth_room_tooling.config import DEFAULT_SAMPLES_DIR
from fifth_room_tooling.domain.types import DEFAULT_MODULE_NAMES
from fifth_room_tooling.io.csv_exporter import CSV_TABLE_FILENAMES
from fifth_room_tooling.io.errors import (
    CsvImportError,
    CsvTableParseError,
    MissingCsvFilesError,
)
from fifth_room_tooling.services.database_service import (
    export_to_csv_dir,
    load_from_csv_dir,
    load_from_excel,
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


def _write_dummy_csv(
    directory: Path,
    filename: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[object]],
) -> None:
    with (directory / filename).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=",", lineterminator="\n")
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)


def _create_dummy_csv_dataset(target_dir: Path) -> Path:
    """Create a complete, standalone, valid dummy set of all 30 exported CSV files."""
    target_dir.mkdir(parents=True, exist_ok=True)
    mods = list(DEFAULT_MODULE_NAMES)

    _write_dummy_csv(
        target_dir,
        "VARMAP.csv",
        ["N", "ENUM_ID", "TYPE", "SAFE", "ARRAY", "DEFVALUE", "SAVE", "Separator", *mods],
        [
            [
                0,
                "GAME_OPTIONS",
                "GameOptionsStruct",
                0,
                0,
                "GameOptionsStruct_Default",
                "Y",
                "",
                "-",
                "R",
                "R",
                "R",
                "-",
                "W",
                "-",
                "-",
                "-",
                "-",
                "-",
            ],
            [
                1,
                "EVENTS_OCCURRED",
                "MultiBitFieldStruct",
                2,
                16,
                "default",
                "Y",
                "",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "W",
            ],
            [
                2,
                "UNLOCKED_MEMENTO",
                "MultiBitFieldStruct",
                2,
                16,
                "default",
                "Y",
                "",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "W",
            ],
            [
                3,
                "UNWATCHED_PARENT_MEMENTO",
                "MultiBitFieldStruct",
                0,
                16,
                "default",
                "Y",
                "",
                "-",
                "-",
                "R",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "W",
            ],
            [
                4,
                "PICKABLE_ITEM_OWNER",
                "CharacterType",
                2,
                512,
                "CharacterType.CHARACTER_NONE",
                "Y",
                "",
                "-",
                "-",
                "R",
                "-",
                "-",
                "R E",
                "-",
                "-",
                "W E",
                "-",
                "-",
            ],
            [
                5,
                "PLAYER_ACTUAL_WAYPOINT",
                "WaypointIdTupleStruct",
                2,
                2,
                "WaypointIdTuple_Default",
                "Y",
                "",
                "-",
                "-",
                "W",
                "-",
                "-",
                "-",
                "-",
                "R",
                "-",
                "-",
                "-",
            ],
            [
                6,
                "LAST_VARMAP_VAL",
                "bool",
                0,
                0,
                "false",
                "N",
                "",
                "W",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "SERVICES.csv",
        [
            "N",
            "SERVICE_ID",
            "SPECIAL_DELEGATE",
            "SERVICE_ROUTE",
            "Description",
            "Separator",
            *mods,
        ],
        [
            [
                0,
                "START_DUMMY",
                "START_DUMMY_DELEGATE",
                "GameMasterClass.StartDummy",
                "Starts dummy scene, safely",
                "",
                "W",
                "-",
                "-",
                "-",
                "-",
                "X",
                "-",
                "-",
                "-",
                "-",
                "-",
            ],
            [
                1,
                "LAST_SERVICE",
                "LAST_SERVICE_DELEGATE",
                "GameMasterClass.StopDummy",
                "Sentinel service",
                "",
                "W",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
                "-",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "ITEMS.csv",
        [
            "N",
            "ITEM_ID",
            "Name",
            "FamilyType",
            "Sprites",
            "DefaultSprite",
            "PICKABLE",
            "IDEA",
            "EXTUSABLE",
            "SpritePickable",
            "PrefabID",
            "IsPrefabDetail",
            "ActionConditions",
        ],
        [
            [
                0,
                "ITEM_NONE",
                "NAME_NONE",
                "ITEM_FAMILY_TYPE_NONE",
                "SPRITE_NONE",
                "SPRITE_NONE",
                "FALSE",
                "FALSE",
                "FALSE",
                "SPRITE_NONE",
                "PREFAB_NONE",
                "FALSE",
                "COND_OK",
            ],
            [
                1,
                "ITEM_KEY",
                "NAME_KEY",
                "ITEM_FAMILY_TYPE_OBJECT",
                "SPRITE_KEY_IDLE, SPRITE_KEY_GLOW",
                "SPRITE_KEY_IDLE",
                "TRUE",
                "FALSE",
                "TRUE",
                "SPRITE_KEY_GLOW",
                "PREFAB_KEY",
                "TRUE",
                "COND_TAKE_KEY, COND_LOOK_KEY",
            ],
            [
                2,
                "ITEM_LAST",
                "NAME_LAST",
                "ITEM_FAMILY_TYPE_NONE",
                "SPRITE_LAST",
                "SPRITE_LAST",
                "FALSE",
                "FALSE",
                "FALSE",
                "SPRITE_NONE",
                "PREFAB_NONE",
                "FALSE",
                "COND_OK",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "ACTION_CONDITIONS.csv",
        [
            "N",
            "ACTION_COND_ID",
            "NeededEvents",
            "NeededMomentDay",
            "srcChar",
            "srcItem",
            "Action_OK",
            "ActionWaypointTag",
            "TriggeredActions",
        ],
        [
            [
                0,
                "COND_OK",
                "EVENT_NONE",
                "MOMENT_ANY",
                "CHARACTER_NONE",
                "ITEM_NONE",
                "INTERACTION_NONE",
                "",
                "ACTION_NONE",
            ],
            [
                1,
                "COND_TAKE_KEY",
                "(NOT)EVENT_KEY_TAKEN, EVENT_NONE",
                "MOMENT_NIGHT",
                "CHARACTER_HERO",
                "ITEM_NONE",
                "INTERACTION_TAKE",
                "wpKey",
                "ACTION_PICK_KEY, ACTION_PLAY_CHIME",
            ],
            [
                2,
                "COND_LOOK_KEY",
                "EVENT_KEY_TAKEN",
                "MOMENT_ANY",
                "CHARACTER_HERO",
                "ITEM_KEY",
                "INTERACTION_OBSERVE",
                "",
                "ACTION_PLAY_CHIME",
            ],
            [
                3,
                "COND_LAST",
                "EVENT_NONE",
                "MOMENT_ANY",
                "CHARACTER_NONE",
                "ITEM_NONE",
                "INTERACTION_NONE",
                "",
                "ACTION_NONE",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "UNCHAIN_CONDITIONS.csv",
        [
            "N",
            "UNCHAIN_ID",
            "OnlyByRequest",
            "Repeat (reloaded several times in same Scene)",
            "IsOneShot (not linked to scene items)",
            "IgnoreIfEvent",
            "NeededEvents",
            "NeededMomentDay",
            "TriggeredActions",
        ],
        [
            [
                0,
                "UNCHAIN_NONE",
                "TRUE",
                "FALSE",
                "FALSE",
                "EVENT_NONE",
                "EVENT_NONE",
                "MOMENT_ANY",
                "ACTION_NONE",
            ],
            [
                1,
                "UNCHAIN_INTRO",
                "FALSE",
                "TRUE",
                "TRUE",
                "(NOT)EVENT_KEY_TAKEN",
                "EVENT_KEY_TAKEN",
                "MOMENT_NIGHT",
                "ACTION_PLAY_CHIME",
            ],
            [
                2,
                "UNCHAIN_LAST",
                "FALSE",
                "FALSE",
                "FALSE",
                "EVENT_NONE",
                "EVENT_NONE",
                "MOMENT_ANY",
                "ACTION_NONE",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "ACTIONS.csv",
        [
            "N",
            "ACTION_ID",
            "WaitForEnd",
            "Type",
            "TargetItem",
            "TargetSprite",
            "TargetCharacter",
            "TargetMemento",
            "TargetEvents",
            "TargetDecision",
            "TargetMomentOfDay",
            "TargetDialogue",
            "TargetDialogueOption",
            "TargetPhrase",
            "TriggerAnimation",
            "TargetAnimation",
            "TargetSound",
            "TargetScene",
            "TargetWaypointTag",
            "OptionBoolNullable1",
            "OptionBoolNullable2",
            "OptionInt",
            "Delay (ms)",
            "CustomFunction",
            "TargetCardGame",
        ],
        [
            [
                0,
                "ACTION_NONE",
                "FALSE",
                "ACTION_TYPE_NONE",
                "ITEM_NONE",
                "SPRITE_NONE",
                "CHARACTER_NONE",
                "MEMENTO_NONE",
                "EVENT_NONE",
                "DECISION_NONE",
                "MOMENT_ANY",
                "DIALOG_NONE",
                "DIALOG_OPTION_NONE",
                "PHRASE_NONE",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_NONE",
                "SOUND_NONE",
                "ROOM_NONE",
                "",
                "NONE",
                "NONE",
                0,
                0,
                "CUSTOM_FUNCTION_NONE",
                "CARD_GAME_NONE",
            ],
            [
                1,
                "ACTION_PICK_KEY",
                "TRUE",
                "ACTION_TYPE_EVENT",
                "ITEM_KEY",
                "SPRITE_KEY_GLOW",
                "CHARACTER_HERO",
                "MEMENTO_KEY_1",
                "EVENT_KEY_TAKEN, (NOT)EVENT_NONE",
                "DECISION_DOOR",
                "MOMENT_NIGHT",
                "DIALOG_INTRO",
                "DIALOG_OPTION_INTRO",
                "PHRASE_KEY_FOUND",
                "ANIMATION_TRIGGER_TALK",
                "ANIMATION_OPEN",
                "SOUND_CHIME",
                "ROOM_HALL",
                "wpDoor",
                "TRUE",
                "FALSE",
                42,
                150,
                "CUSTOM_FUNCTION_KEY",
                "CARD_GAME_POKER",
            ],
            [
                2,
                "ACTION_PLAY_CHIME",
                "FALSE",
                "ACTION_TYPE_SOUND",
                "ITEM_NONE",
                "SPRITE_NONE",
                "CHARACTER_NONE",
                "MEMENTO_NONE",
                "EVENT_NONE",
                "DECISION_NONE",
                "MOMENT_ANY",
                "DIALOG_NONE",
                "DIALOG_OPTION_NONE",
                "PHRASE_NONE",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_NONE",
                "SOUND_CHIME",
                "ROOM_NONE",
                "",
                "FALSE",
                "NONE",
                -1,
                0,
                "CUSTOM_FUNCTION_NONE",
                "CARD_GAME_NONE",
            ],
            [
                3,
                "ACTION_LAST",
                "FALSE",
                "ACTION_TYPE_NONE",
                "ITEM_NONE",
                "SPRITE_NONE",
                "CHARACTER_NONE",
                "MEMENTO_NONE",
                "EVENT_NONE",
                "DECISION_NONE",
                "MOMENT_ANY",
                "DIALOG_NONE",
                "DIALOG_OPTION_NONE",
                "PHRASE_NONE",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_NONE",
                "SOUND_NONE",
                "ROOM_NONE",
                "",
                "NONE",
                "NONE",
                0,
                0,
                "CUSTOM_FUNCTION_NONE",
                "CARD_GAME_NONE",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "SPRITES.csv",
        ["N", "SPRITE_ID", "PATH", "ATLAS"],
        [
            [0, "SPRITE_NONE", "", ""],
            [1, "SPRITE_BG_HALL", "BG_HALL", "ATLAS_DUMMY"],
            [2, "SPRITE_KEY_IDLE", "KEY_IDLE", "ATLAS_DUMMY"],
            [3, "SPRITE_KEY_GLOW", "KEY_GLOW", "ATLAS_DUMMY"],
            [4, "SPRITE_LAST", "SPRITE_LAST", ""],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "SOUNDS.csv",
        ["N", "SOUND_ID", "Effect", "PATH"],
        [
            [0, "SOUND_NONE", "EFFECT_NONE", ""],
            [1, "SOUND_CHIME", "EFFECT_NONE", "SFX_CHIME"],
            [2, "MUSIC_HALL", "EFFECT_NONE", "BGM_HALL"],
            [3, "SOUND_LAST", "EFFECT_NONE", ""],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "DIALOGS.csv",
        ["N", "DIALOG_ID", "Talkers", "Options"],
        [
            [0, "DIALOG_NONE", "ITEM_NONE", "DIALOG_OPTION_NONE"],
            [1, "DIALOG_INTRO", "ITEM_NONE, ITEM_KEY", "DIALOG_OPTION_INTRO"],
            [2, "DIALOG_LAST", "ITEM_NONE", "DIALOG_OPTION_NONE"],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "DIALOG_OPTIONS.csv",
        [
            "N",
            "DIALOG_OPTION_ID",
            "NeededEvents",
            "NeededMomentOfDay",
            "ActionsTriggered",
            "DialogTriggered",
            "IsRandomized",
            "Phrases",
        ],
        [
            [
                0,
                "DIALOG_OPTION_NONE",
                "EVENT_NONE",
                "MOMENT_ANY",
                "ACTION_NONE",
                "DIALOG_NONE",
                "FALSE",
                "PHRASE_NONE",
            ],
            [
                1,
                "DIALOG_OPTION_INTRO",
                "(NOT)EVENT_KEY_TAKEN",
                "MOMENT_NIGHT",
                "ACTION_PLAY_CHIME",
                "DIALOG_NONE",
                "TRUE",
                "PHRASE_KEY_FOUND, PHRASE_KEY_DETAIL",
            ],
            [
                2,
                "DIALOG_OPTION_LAST",
                "EVENT_NONE",
                "MOMENT_ANY",
                "ACTION_NONE",
                "DIALOG_NONE",
                "FALSE",
                "PHRASE_NONE",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "DECISIONS.csv",
        ["N", "DECISION_ID", "OPTIONS"],
        [
            [0, "DECISION_NONE", "DECISION_OPTION_NONE"],
            [1, "DECISION_DOOR", "DECISION_OPTION_OPEN"],
            [2, "DECISION_ID_LAST", "DECISION_OPTION_LAST"],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "DECISION_OPTIONS.csv",
        ["N", "DECISION_OPTION_ID", "Phrase", "ActionsTriggered"],
        [
            [0, "DECISION_OPTION_NONE", "PHRASE_NONE", "ACTION_NONE"],
            [1, "DECISION_OPTION_OPEN", "PHRASE_KEY_FOUND", "ACTION_PICK_KEY, ACTION_PLAY_CHIME"],
            [2, "DECISION_OPTION_LAST", "PHRASE_NONE", "ACTION_NONE"],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "NAMES.csv",
        ["N", "NAME_ID", "Name_English", "Name_Spanish"],
        [
            [0, "NAME_NONE", "", ""],
            [1, "NAME_KEY", "Brass key", "Llave de latón"],
            [2, "NAME_MEMENTO_KEY", "Key mystery", "Misterio de la llave"],
            [3, "NAME_LAST", "Last", "Último"],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "PHRASES.csv",
        [
            "N",
            "PHRASE_ID",
            "TalkerIndex",
            "Sound",
            "AnimationTriggerTalker1",
            "AnimationTriggerTalker2",
            "AnimationTriggerTalker3",
            "Text_English",
            "Text_Spanish",
        ],
        [
            [
                0,
                "PHRASE_NONE",
                0,
                "SOUND_NONE",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_TRIGGER_ZERO",
                "",
                "",
            ],
            [
                1,
                "PHRASE_KEY_FOUND",
                0,
                "SOUND_CHIME",
                "ANIMATION_TRIGGER_TALK",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_TRIGGER_ZERO",
                "Look% a brass key!",
                "¡Mira% una llave de latón!",
            ],
            [
                2,
                "PHRASE_KEY_DETAIL",
                1,
                "SOUND_NONE",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_TRIGGER_TALK",
                "ANIMATION_TRIGGER_ZERO",
                "It fits the old door.",
                "Encaja en la puerta antigua.",
            ],
            [
                3,
                "PHRASE_DIALOG_LAST",
                0,
                "SOUND_NONE",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_TRIGGER_ZERO",
                "ANIMATION_TRIGGER_ZERO",
                "",
                "",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "ROOMS.csv",
        [
            "N",
            "ROOM_ID",
            "BackgroundSprite",
            "BackgroundMusic",
            "NeededBackgrounds_Sprites",
            "NeededItems",
            "NeededPrefabs",
            "NeededSounds",
            "BackgroundActionConditions (6s)",
            "OnEntryConditions",
            "OnExitConditions",
        ],
        [
            [
                -1,
                "ROOM_NONE",
                "SPRITE_NONE",
                "SOUND_NONE",
                "SPRITE_NONE",
                "ITEM_NONE",
                "PREFAB_NONE",
                "SOUND_NONE",
                "UNCHAIN_NONE",
                "UNCHAIN_NONE",
                "UNCHAIN_NONE",
            ],
            [
                0,
                "ROOM_HALL",
                "SPRITE_BG_HALL",
                "MUSIC_HALL",
                "SPRITE_BG_HALL, SPRITE_KEY_IDLE",
                "ITEM_KEY",
                "PREFAB_KEY",
                "MUSIC_HALL, SOUND_CHIME",
                "UNCHAIN_INTRO",
                "UNCHAIN_INTRO",
                "UNCHAIN_NONE",
            ],
            [
                1,
                "ROOM_LAST",
                "SPRITE_NONE",
                "SOUND_NONE",
                "SPRITE_NONE",
                "ITEM_NONE",
                "PREFAB_NONE",
                "SOUND_NONE",
                "UNCHAIN_NONE",
                "UNCHAIN_NONE",
                "UNCHAIN_NONE",
            ],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "CHARACTER_TYPES.csv",
        ["N", "CHARACTER_TYPE_ID"],
        [
            [0, "CHARACTER_NONE"],
            [1, "CHARACTER_HERO"],
            [2, "CHARACTER_LAST"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "ITEM_USE_ANIMATIONS.csv",
        ["N", "ANIMATION_ID"],
        [
            [0, "ITEM_USE_ANIMATION_NONE"],
            [1, "ITEM_USE_ANIMATION_LAST"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "INTERACTIONS.csv",
        ["N", "INTERACTION_ID"],
        [
            [0, "INTERACTION_NONE"],
            [1, "INTERACTION_OBSERVE"],
            [2, "INTERACTION_TAKE"],
            [3, "INTERACTION_LAST"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "ACTION_TYPES.csv",
        ["N", "ACTION_TYPE_ID"],
        [
            [0, "ACTION_TYPE_NONE"],
            [1, "ACTION_TYPE_EVENT"],
            [2, "ACTION_TYPE_SOUND"],
            [3, "ACTION_TYPE_LAST"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "ANIMATION_TRIGGERS.csv",
        ["N", "ANIMATION_TRIGGER_ID", "Comment"],
        [
            [0, "ANIMATION_TRIGGER_ZERO", "Default idle trigger"],
            [1, "ANIMATION_TRIGGER_TALK", "Speaking loop, expressive"],
            [2, "ANIMATION_TRIGGER_LAST", ""],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "ITEM_FAMILY_TYPES.csv",
        ["N", "ITEM_FAMILY_TYPE_ID"],
        [
            [0, "ITEM_FAMILY_TYPE_NONE"],
            [1, "ITEM_FAMILY_TYPE_OBJECT"],
            [2, "ITEM_FAMILY_TYPE_LAST"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "MOMENT_TYPES.csv",
        ["N", "MOMENT_TYPE_ID"],
        [
            [0, "MOMENT_ANY"],
            [1, "MOMENT_NIGHT"],
            [2, "MOMENT_LAST"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "CUSTOM_FUNCTIONS.csv",
        ["N", "CUSTOM_FUNCTION_ID"],
        [
            [0, "CUSTOM_FUNCTION_NONE"],
            [1, "CUSTOM_FUNCTION_KEY"],
            [2, "CUSTOM_FUNCTION_LAST"],
        ],
    )

    _write_dummy_csv(
        target_dir,
        "EVENTS.csv",
        ["N", "EVENT_ID"],
        [
            [0, "EVENT_NONE"],
            [1, "EVENT_KEY_TAKEN"],
            [2, "EVENT_LAST"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "MEMENTO_PARENTS.csv",
        ["N", "MEMENTO_PARENT_ID", "Name", "Sprite", "AssocItem", "AssocChar", "Children"],
        [
            [
                0,
                "MEMENTO_PARENT_NONE",
                "NAME_NONE",
                "SPRITE_NONE",
                "ITEM_NONE",
                "CHARACTER_NONE",
                "MEMENTO_NONE|MEMENTO_LAST",
            ],
            [
                1,
                "MEMENTO_PARENT_KEY",
                "NAME_MEMENTO_KEY",
                "SPRITE_KEY_IDLE",
                "ITEM_KEY",
                "CHARACTER_HERO",
                "MEMENTO_KEY_1|MEMENTO_KEY_2",
            ],
            [
                2,
                "MEMENTO_PARENT_LAST",
                "NAME_LAST",
                "SPRITE_NONE",
                "ITEM_NONE",
                "CHARACTER_NONE",
                "",
            ],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "MEMENTOS.csv",
        ["N", "MEMENTO_ID", "Parent", "Phrase", "Final"],
        [
            [0, "MEMENTO_NONE", "MEMENTO_PARENT_NONE", "PHRASE_NONE", "FALSE"],
            [1, "MEMENTO_KEY_1", "MEMENTO_PARENT_KEY", "PHRASE_KEY_FOUND", "FALSE"],
            [2, "MEMENTO_KEY_2", "MEMENTO_PARENT_KEY", "PHRASE_KEY_DETAIL", "TRUE"],
            [3, "MEMENTO_LAST", "MEMENTO_PARENT_NONE", "PHRASE_NONE", "FALSE"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "EVENT_COMBIS.csv",
        ["N", "EVENT_COMBI_ID"],
        [
            [0, "EVENT_NONE"],
            [1, "EVENT_KEY_TAKEN"],
            [2, "EVENT_LAST"],
            [3, "(NOT)EVENT_NONE"],
            [4, "(NOT)EVENT_KEY_TAKEN"],
            [5, "(NOT)EVENT_LAST"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "PREFABS.csv",
        ["N", "DETAIL_ID", "PREFAB_ADDRESSABLE"],
        [
            [0, "PREFAB_NONE", "PrefabEnum.PREFAB_NONE"],
            [1, "PREFAB_KEY", "PrefabEnum.PREFAB_KEY"],
            [2, "PREFAB_LAST", "PrefabEnum.PREFAB_NONE"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "ANIMATIONS.csv",
        ["N", "ANIMATION_ID", "CAUSES_GAME_ANIM_MODE"],
        [
            [0, "ANIMATION_NONE", "FALSE"],
            [1, "ANIMATION_OPEN", "TRUE"],
            [2, "ANIMATION_LAST", "FALSE"],
        ],
    )
    _write_dummy_csv(
        target_dir,
        "CARD_GAMES.csv",
        ["N", "CARD_GAME_ID", "Useless_"],
        [
            [0, "CARD_GAME_NONE", "FALSE"],
            [1, "CARD_GAME_POKER", "TRUE"],
            [2, "CARD_GAME_LAST", "FALSE"],
        ],
    )

    return target_dir


def test_csv_directory_import_validation_errors(tmp_path: Path) -> None:
    # 1. Non-existent directory
    with pytest.raises(CsvImportError, match="not found"):
        load_from_csv_dir(tmp_path / "does_not_exist")

    # 2. Missing required CSV files
    partial_dir = _create_dummy_csv_dataset(tmp_path / "partial_csv")
    (partial_dir / "SPRITES.csv").unlink()
    (partial_dir / "ACTIONS.csv").unlink()
    with pytest.raises(MissingCsvFilesError) as exc_info:
        load_from_csv_dir(partial_dir)
    assert set(exc_info.value.missing_files) == {"SPRITES.csv", "ACTIONS.csv"}

    # 3. Missing required column in a CSV file
    bad_header_dir = _create_dummy_csv_dataset(tmp_path / "bad_header_csv")
    _write_dummy_csv(
        bad_header_dir,
        "SPRITES.csv",
        ["N", "SPRITE_ID", "PATH"],
        [[0, "SPRITE_NONE", ""]],
    )
    with pytest.raises(CsvTableParseError, match="ATLAS"):
        load_from_csv_dir(bad_header_dir)


def test_main_window_imports_csv_directory_and_reports_errors(
    qt_app: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_dir = _create_dummy_csv_dataset(tmp_path / "ui_csv_in")

    window = MainWindow()
    try:
        assert window._act_open_csv.text() == "Abrir carpeta CSV..."
        window.open_csv_directory(csv_dir)
        _wait_until(qt_app, lambda: window.database is not None and not window._active_workers)

        assert window.database is not None
        assert window.issues_model.rowCount() == 0
        assert "(CSV)" in window.windowTitle()
        assert window.table_model.spec is not None
        assert window.table_model.spec.key == "ITEMS"
        assert window.table_model.rowCount() == 3

        # Navigate to ACTIONS and verify loaded rows
        window.select_table("ACTIONS")
        assert window.table_model.rowCount() == 4
        assert window.database.actions[1].action_id == "ACTION_PICK_KEY"
        assert window.database.actions[1].delay_ms == 150

        # Error handling for incomplete CSV folder
        broken_dir = tmp_path / "broken_csv"
        broken_dir.mkdir()
        shown_errors: list[tuple[str, str]] = []

        def _fake_critical(_parent: object, title: str, text: str) -> QMessageBox.StandardButton:
            shown_errors.append((title, text))
            return QMessageBox.StandardButton.Ok

        monkeypatch.setattr(QMessageBox, "critical", _fake_critical)
        window.open_csv_directory(broken_dir)
        _wait_until(qt_app, lambda: len(shown_errors) == 1 and not window._active_workers)
        title, message = shown_errors[0]
        assert "CSV" in title
        assert "VARMAP.csv" in message
    finally:
        window.close()


def test_excel_to_csv_to_import_to_csv_matches_identically(tmp_path: Path) -> None:
    """Verify exporting the sample .xlsx to CSV, re-importing it, and re-exporting is lossless."""
    xlsx_db = load_from_excel(DEFAULT_SAMPLES_DIR / "minimal_valid.xlsx").database
    first_export = tmp_path / "export_1"
    second_export = tmp_path / "export_2"

    export_to_csv_dir(xlsx_db, first_export)
    reloaded = load_from_csv_dir(first_export)
    assert reloaded.is_valid
    assert not reloaded.parse_issues
    export_to_csv_dir(reloaded.database, second_export)

    for filename in CSV_TABLE_FILENAMES:
        assert (second_export / filename).read_bytes() == (first_export / filename).read_bytes()


def test_dummy_csv_tables_import_and_export_roundtrip_has_zero_differences(
    tmp_path: Path,
) -> None:
    """Import a complete dummy set of CSV tables and re-export them observing zero differences."""
    dummy_in = _create_dummy_csv_dataset(tmp_path / "dummy_csv_in")
    dummy_out = tmp_path / "dummy_csv_out"

    # Import all 30 dummy CSV files
    load_result = load_from_csv_dir(dummy_in, strict_parse=True)
    assert load_result.parse_issues == []
    assert load_result.errors == []
    assert load_result.is_valid

    # Export immediately without modifications
    written = export_to_csv_dir(load_result.database, dummy_out)
    assert len(written) == len(CSV_TABLE_FILENAMES)

    in_files = sorted(p.name for p in dummy_in.glob("*.csv"))
    out_files = sorted(p.name for p in dummy_out.glob("*.csv"))
    assert in_files == sorted(CSV_TABLE_FILENAMES)
    assert out_files == in_files

    # Assert exact line-by-line and byte-by-byte identity across every single CSV table
    for filename in CSV_TABLE_FILENAMES:
        src_text = (dummy_in / filename).read_text(encoding="utf-8")
        dst_text = (dummy_out / filename).read_text(encoding="utf-8")
        if src_text != dst_text:
            diff = "".join(
                difflib.unified_diff(
                    src_text.splitlines(keepends=True),
                    dst_text.splitlines(keepends=True),
                    fromfile=f"in/{filename}",
                    tofile=f"out/{filename}",
                )
            )
            pytest.fail(f"Roundtrip diff detected in {filename}:\n{diff}")
        assert (dummy_out / filename).read_bytes() == (dummy_in / filename).read_bytes()
