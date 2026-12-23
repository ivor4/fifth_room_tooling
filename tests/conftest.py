"""Pytest fixtures and synthetic workbook builders for Fifth Room Tooling tests."""

from pathlib import Path

import pytest
from openpyxl import Workbook

from fifth_room_tooling.domain.types import DEFAULT_MODULE_NAMES


def build_minimal_valid_workbook(target_path: Path) -> Path:
    """Create a complete, anonymized, valid 17-sheet Fifth Room .xlsx workbook."""
    wb = Workbook()
    # Replace default sheet with FN (ignored helper sheet)
    ws_fn = wb.active
    assert ws_fn is not None
    ws_fn.title = "FN"
    ws_fn.append(["NewItem", "NewName", "Output"])
    ws_fn.append(["ITEM_SAMPLE", "NAME_SAMPLE", ""])

    # 1. VARMAP
    ws_vm = wb.create_sheet("VARMAP")
    ws_vm.append(
        [
            "N",
            "ENUM_ID",
            "TYPE",
            "SAFE",
            "ARRAY",
            "DEFVALUE",
            "SAVE",
            "Separator",
            *DEFAULT_MODULE_NAMES,
        ]
    )
    varmap_rows = [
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
            "W",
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
    ]
    for row in varmap_rows:
        ws_vm.append(row)

    # 2. SERVICES
    ws_svc = wb.create_sheet("SERVICES")
    ws_svc.append(
        [
            "N",
            "SERVICE_ID",
            "SPECIAL_DELEGATE",
            "SERVICE_ROUTE",
            "Description",
            "Separator",
            *DEFAULT_MODULE_NAMES,
        ]
    )
    ws_svc.append(
        [
            0,
            "START_GAME",
            "START_GAME_DELEGATE",
            "GameMasterClass.StartGameService",
            "Starts game",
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
        ]
    )
    ws_svc.append(
        [
            1,
            "LAST_SERVICE",
            "EXIT_GAME_DELEGATE",
            "GameMasterClass.ExitGameService",
            "Last service",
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
        ]
    )

    # 3. ITEMS
    ws_items = wb.create_sheet("ITEMS")
    ws_items.append(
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
        ]
    )
    ws_items.append(
        [
            0,
            "ITEM_NONE",
            "NAME_NONE",
            "ITEM_FAMILY_TYPE_NONE",
            "SPRITE_NONE",
            "SPRITE_NONE",
            False,
            False,
            False,
            "SPRITE_NONE",
            "PREFAB_NONE",
            False,
            "COND_OK",
        ]
    )
    ws_items.append(
        [
            1,
            "ITEM_PLAYER_MAIN",
            "NAME_CHAR_MAIN",
            "ITEM_FAMILY_TYPE_PLAYER",
            "SPRITE_MAIN_STEADY",
            "SPRITE_MAIN_STEADY",
            False,
            False,
            False,
            "SPRITE_NONE",
            "PREFAB_MAINCHAR",
            False,
            "COND_OK",
        ]
    )
    ws_items.append(
        [
            2,
            "ITEM_BOX",
            "NAME_BOX",
            "ITEM_FAMILY_TYPE_OBJECT",
            "SPRITE_BOX_CLOSED, SPRITE_BOX_OPEN",
            "SPRITE_BOX_CLOSED",
            True,
            False,
            False,
            "SPRITE_BOX_CLOSED",
            "PREFAB_NONE",
            False,
            "COND_OPEN_BOX, COND_CLOSE_BOX",
        ]
    )
    ws_items.append(
        [
            3,
            "ITEM_NPC_GUIDE",
            "NAME_NPC_GUIDE",
            "ITEM_FAMILY_TYPE_NPC",
            "SPRITE_GUIDE",
            "SPRITE_GUIDE",
            False,
            False,
            False,
            "SPRITE_NONE",
            "PREFAB_NONE",
            False,
            "COND_TALK_GUIDE",
        ]
    )
    ws_items.append(
        [
            4,
            "ITEM_LAST",
            "NAME_LAST",
            "ITEM_FAMILY_TYPE_NONE",
            "SPRITE_LAST",
            "SPRITE_LAST",
            False,
            False,
            False,
            "SPRITE_NONE",
            "PREFAB_NONE",
            False,
            "COND_OK",
        ]
    )

    # 4. ACTION_CONDS (3 stacked tables)
    ws_ac = wb.create_sheet("ACTION_CONDS")
    ws_ac.append(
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
        ]
    )
    ws_ac.append(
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
        ]
    )
    ws_ac.append(
        [
            1,
            "COND_OPEN_BOX",
            "(NOT)EVENT_BOX_OPENED",
            "MOMENT_ANY",
            "CHARACTER_MAIN",
            "ITEM_NONE",
            "INTERACTION_TAKE",
            "boxSpot",
            "ACTION_EVENT_OPEN_BOX, ACTION_SET_BOX_OPEN",
        ]
    )
    ws_ac.append(
        [
            2,
            "COND_CLOSE_BOX",
            "EVENT_BOX_OPENED",
            "MOMENT_MORNING",
            "CHARACTER_MAIN",
            "ITEM_NONE",
            "INTERACTION_TAKE",
            "",
            "ACTION_EVENT_CLOSE_BOX",
        ]
    )
    ws_ac.append(
        [
            3,
            "COND_TALK_GUIDE",
            "EVENT_NONE",
            "MOMENT_ANY",
            "CHARACTER_MAIN",
            "ITEM_NONE",
            "INTERACTION_TALK",
            "",
            "ACTION_TALK_GUIDE",
        ]
    )
    ws_ac.append(
        [
            4,
            "COND_LAST",
            "EVENT_NONE",
            "MOMENT_ANY",
            "CHARACTER_NONE",
            "ITEM_NONE",
            "INTERACTION_NONE",
            "",
            "ACTION_NONE",
        ]
    )
    ws_ac.append([])
    ws_ac.append(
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
        ]
    )
    ws_ac.append(
        [
            0,
            "UNCHAIN_NONE",
            True,
            False,
            False,
            "EVENT_NONE",
            "EVENT_NONE",
            "MOMENT_ANY",
            "ACTION_NONE",
        ]
    )
    ws_ac.append(
        [
            1,
            "UNCHAIN_ENTRY_BOX",
            False,
            True,
            False,
            "(NOT)EVENT_BOX_OPENED",
            "EVENT_BOX_OPENED",
            "MOMENT_ANY",
            "ACTION_SET_BOX_OPEN",
        ]
    )
    ws_ac.append(
        [
            2,
            "UNCHAIN_LAST",
            False,
            False,
            False,
            "EVENT_NONE",
            "EVENT_NONE",
            "MOMENT_ANY",
            "ACTION_NONE",
        ]
    )
    ws_ac.append([])
    ws_ac.append(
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
        ]
    )
    ws_ac.append(
        [
            0,
            "ACTION_NONE",
            False,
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
        ]
    )
    ws_ac.append(
        [
            1,
            "ACTION_EVENT_OPEN_BOX",
            False,
            "ACTION_TYPE_EVENT",
            "ITEM_NONE",
            "SPRITE_NONE",
            "CHARACTER_NONE",
            "MEMENTO_NONE",
            "EVENT_BOX_OPENED",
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
        ]
    )
    ws_ac.append(
        [
            2,
            "ACTION_EVENT_CLOSE_BOX",
            False,
            "ACTION_TYPE_EVENT",
            "ITEM_NONE",
            "SPRITE_NONE",
            "CHARACTER_NONE",
            "MEMENTO_NONE",
            "(NOT)EVENT_BOX_OPENED",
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
        ]
    )
    ws_ac.append(
        [
            3,
            "ACTION_SET_BOX_OPEN",
            True,
            "ACTION_TYPE_SET_SPRITE",
            "ITEM_BOX",
            "SPRITE_BOX_OPEN",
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
            "TRUE",
            "FALSE",
            1,
            250,
            "CUSTOM_FUNCTION_NONE",
            "CARD_GAME_NONE",
        ]
    )
    ws_ac.append(
        [
            4,
            "ACTION_TALK_GUIDE",
            False,
            "ACTION_TYPE_START_DIALOGUE",
            "ITEM_NONE",
            "SPRITE_NONE",
            "CHARACTER_NONE",
            "MEMENTO_NONE",
            "EVENT_NONE",
            "DECISION_NONE",
            "MOMENT_ANY",
            "DIALOG_GUIDE",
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
        ]
    )
    ws_ac.append(
        [
            5,
            "ACTION_LAST",
            False,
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
        ]
    )

    # 5. SPRITES
    ws_spr = wb.create_sheet("SPRITES")
    ws_spr.append(["N", "SPRITE_ID", "PATH", "ATLAS"])
    ws_spr.append([0, "SPRITE_NONE", "", ""])
    ws_spr.append([1, "SPRITE_BG_SAMPLE", "BG_SAMPLE", "ATLAS_SAMPLE"])
    ws_spr.append([2, "SPRITE_MAIN_STEADY", "MAIN_STEADY", "ATLAS_SAMPLE"])
    ws_spr.append([3, "SPRITE_BOX_CLOSED", "BOX_CLOSED", "ATLAS_SAMPLE"])
    ws_spr.append([4, "SPRITE_BOX_OPEN", "BOX_OPEN", "ATLAS_SAMPLE"])
    ws_spr.append([5, "SPRITE_GUIDE", "GUIDE", "ATLAS_SAMPLE"])
    ws_spr.append([6, "SPRITE_LAST", "SPRITE_LAST", ""])

    # 6. SOUNDS
    ws_snd = wb.create_sheet("SOUNDS")
    ws_snd.append(["N", "SOUND_ID", "Effect", "PATH"])
    ws_snd.append([0, "SOUND_NONE", "EFFECT_NONE", ""])
    ws_snd.append([1, "MUSIC_SAMPLE", "EFFECT_NONE", "MUSIC_SAMPLE"])
    ws_snd.append([2, "SOUND_HELLO", "EFFECT_NONE", "SOUND_HELLO_SPANISH"])
    ws_snd.append([3, "SOUND_LAST", "EFFECT_NONE", ""])

    # 7. DIALOGS (2 stacked tables)
    ws_dlg = wb.create_sheet("DIALOGS")
    ws_dlg.append(["N", "DIALOG_ID", "Talkers", "Options"])
    ws_dlg.append([0, "DIALOG_NONE", "ITEM_NONE", "DIALOG_OPTION_NONE"])
    ws_dlg.append([1, "DIALOG_SIMPLE", "ITEM_NONE", "DIALOG_OPTION_SIMPLE"])
    ws_dlg.append(
        [2, "DIALOG_GUIDE", "ITEM_PLAYER_MAIN, ITEM_NPC_GUIDE", "DIALOG_OPTION_GUIDE_HELLO"]
    )
    ws_dlg.append([3, "DIALOG_LAST", "ITEM_NONE", "DIALOG_OPTION_NONE"])
    ws_dlg.append([])
    ws_dlg.append(
        [
            "N",
            "DIALOG_OPTION_ID",
            "NeededEvents",
            "NeededMomentOfDay",
            "ActionsTriggered",
            "DialogTriggered",
            "IsRandomized",
            "Phrases",
        ]
    )
    ws_dlg.append(
        [
            0,
            "DIALOG_OPTION_NONE",
            "EVENT_NONE",
            "MOMENT_ANY",
            "ACTION_NONE",
            "DIALOG_NONE",
            False,
            "PHRASE_NONE",
        ]
    )
    ws_dlg.append(
        [
            1,
            "DIALOG_OPTION_SIMPLE",
            "EVENT_NONE",
            "MOMENT_ANY",
            "ACTION_NONE",
            "DIALOG_NONE",
            False,
            "PHRASE_NONE",
        ]
    )
    ws_dlg.append(
        [
            2,
            "DIALOG_OPTION_GUIDE_HELLO",
            "EVENT_NONE",
            "MOMENT_ANY",
            "ACTION_NONE",
            "DIALOG_NONE",
            False,
            "PHRASE_HELLO_1, PHRASE_HELLO_2",
        ]
    )
    ws_dlg.append(
        [
            3,
            "DIALOG_OPTION_LAST",
            "EVENT_NONE",
            "MOMENT_ANY",
            "ACTION_NONE",
            "DIALOG_NONE",
            False,
            "PHRASE_NONE",
        ]
    )

    # 8. DECISIONS (2 stacked tables)
    ws_dec = wb.create_sheet("DECISIONS")
    ws_dec.append(["N", "DECISION_ID", "OPTIONS"])
    ws_dec.append([0, "DECISION_NONE", "DECISION_OPTION_NONE"])
    ws_dec.append([1, "DECISION_SLEEP", "DECISION_OPTION_STAY"])
    ws_dec.append([2, "DECISION_ID_LAST", "DECISION_OPTION_LAST"])
    ws_dec.append([])
    ws_dec.append(["N", "DECISION_OPTION_ID", "Phrase", "ActionsTriggered"])
    ws_dec.append([0, "DECISION_OPTION_NONE", "PHRASE_NONE", "ACTION_NONE"])
    ws_dec.append([1, "DECISION_OPTION_STAY", "PHRASE_STAY", "ACTION_NONE"])
    ws_dec.append([2, "DECISION_OPTION_LAST", "PHRASE_NONE", "ACTION_NONE"])

    # 9. NAMES
    ws_names = wb.create_sheet("NAMES")
    ws_names.append(["N", "NAME_ID", "Name_English", "Name_Spanish"])
    ws_names.append([0, "NAME_NONE", "", ""])
    ws_names.append([1, "NAME_CHAR_MAIN", "Protagonist", "Protagonista"])
    ws_names.append([2, "NAME_BOX", "Sample box", "Caja de muestra"])
    ws_names.append([3, "NAME_NPC_GUIDE", "Guide", "Guía"])
    ws_names.append([4, "NAME_MEMENTO_BOX", "Box mystery", "Misterio de la caja"])
    ws_names.append([5, "NAME_LAST", "Last", "Último"])

    # 10. PHRASES (with '%' comma escape)
    ws_phr = wb.create_sheet("PHRASES")
    ws_phr.append(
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
        ]
    )
    ws_phr.append(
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
        ]
    )
    ws_phr.append(
        [
            1,
            "PHRASE_HELLO_1",
            0,
            "SOUND_HELLO",
            "ANIMATION_TRIGGER_TALK_ONE",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "Hello% friend!",
            "¡Hola% amigo!",
        ]
    )
    ws_phr.append(
        [
            2,
            "PHRASE_HELLO_2",
            1,
            "SOUND_NONE",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_TALK_ONE",
            "ANIMATION_TRIGGER_ZERO",
            "Welcome!",
            "¡Bienvenido!",
        ]
    )
    ws_phr.append(
        [
            3,
            "PHRASE_STAY",
            0,
            "SOUND_NONE",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "Stay awake",
            "Seguir despierto",
        ]
    )
    ws_phr.append(
        [
            4,
            "PHRASE_MEMENTO_1",
            0,
            "SOUND_NONE",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "Found a box% locked.",
            "Encontré una caja% cerrada.",
        ]
    )
    ws_phr.append(
        [
            5,
            "PHRASE_MEMENTO_2",
            0,
            "SOUND_NONE",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "Opened the box.",
            "Abrí la caja.",
        ]
    )
    ws_phr.append(
        [
            6,
            "PHRASE_DIALOG_LAST",
            0,
            "SOUND_NONE",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "ANIMATION_TRIGGER_ZERO",
            "Last one",
            "Última",
        ]
    )

    # 11. ROOMS (N starts at -1)
    ws_rooms = wb.create_sheet("ROOMS")
    ws_rooms.append(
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
        ]
    )
    ws_rooms.append(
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
        ]
    )
    ws_rooms.append(
        [
            0,
            "ROOM_SAMPLE",
            "SPRITE_BG_SAMPLE",
            "MUSIC_SAMPLE",
            "SPRITE_BG_SAMPLE",
            "ITEM_PLAYER_MAIN, ITEM_BOX, ITEM_NPC_GUIDE",
            "PREFAB_NONE",
            "MUSIC_SAMPLE",
            "UNCHAIN_NONE",
            "UNCHAIN_ENTRY_BOX",
            "UNCHAIN_NONE",
        ]
    )
    ws_rooms.append(
        [
            1,
            "ROOM_LAST",
            "SPRITE_NONE",
            "SOUND_NONE",
            "SPRITE_LAST",
            "ITEM_LAST",
            "PREFAB_NONE",
            "SOUND_NONE",
            "UNCHAIN_NONE",
            "UNCHAIN_NONE",
            "UNCHAIN_NONE",
        ]
    )

    # 12. TYPES (8 stacked tables + side table in D:E)
    ws_types = wb.create_sheet("TYPES")
    ws_types.append(["N", "CHARACTER_TYPE_ID", None, "N", "Value"])
    ws_types.append([0, "CHARACTER_NONE", None, 0, "TRUE"])
    ws_types.append([1, "CHARACTER_MAIN", None, 1, "FALSE"])
    ws_types.append([2, "CHARACTER_NPC", None, 2, "NONE"])
    ws_types.append([])
    ws_types.append(["N", "ANIMATION_ID"])
    ws_types.append([0, "ITEM_USE_ANIMATION_NONE"])
    ws_types.append([1, "ITEM_USE_ANIMATION_NORMAL"])
    ws_types.append([])
    ws_types.append(["N", "INTERACTION_ID"])
    ws_types.append([0, "INTERACTION_NONE"])
    ws_types.append([1, "INTERACTION_TAKE"])
    ws_types.append([2, "INTERACTION_TALK"])
    ws_types.append([])
    ws_types.append(["N", "ACTION_TYPE_ID"])
    ws_types.append([0, "ACTION_TYPE_NONE"])
    ws_types.append([1, "ACTION_TYPE_SET_SPRITE"])
    ws_types.append([2, "ACTION_TYPE_EVENT"])
    ws_types.append([3, "ACTION_TYPE_START_DIALOGUE"])
    ws_types.append([])
    ws_types.append(["N", "ANIMATION_TRIGGER_ID", "Comment"])
    ws_types.append([0, "ANIMATION_TRIGGER_ZERO", "No trigger"])
    ws_types.append([1, "ANIMATION_TRIGGER_TALK_ONE", "Talk cycle"])
    ws_types.append([])
    ws_types.append(["N", "ITEM_FAMILY_TYPE_ID"])
    ws_types.append([0, "ITEM_FAMILY_TYPE_NONE"])
    ws_types.append([1, "ITEM_FAMILY_TYPE_PLAYER"])
    ws_types.append([2, "ITEM_FAMILY_TYPE_NPC"])
    ws_types.append([3, "ITEM_FAMILY_TYPE_OBJECT"])
    ws_types.append([])
    ws_types.append(["N", "MOMENT_TYPE_ID"])
    ws_types.append([0, "MOMENT_MORNING"])
    ws_types.append([1, "MOMENT_NIGHT"])
    ws_types.append([2, "MOMENT_ANY"])
    ws_types.append([])
    ws_types.append(["N", "CUSTOM_FUNCTION_ID"])
    ws_types.append([0, "CUSTOM_FUNCTION_NONE"])
    ws_types.append([1, "CUSTOM_FUNCTION_LAST"])

    # 13. EVENTS (includes Err:509 regression in MementoParent.Children and Table_EventsCombi)
    ws_ev = wb.create_sheet("EVENTS")
    ws_ev.append(["N", "EVENT_ID"])
    ws_ev.append([0, "EVENT_NONE"])
    ws_ev.append([1, "EVENT_BOX_OPENED"])
    ws_ev.append([2, "EVENT_LAST"])
    ws_ev.append([])
    ws_ev.append(["N", "MEMENTO_PARENT_ID", "Name", "Sprite", "AssocItem", "AssocChar", "Children"])
    ws_ev.append(
        [
            0,
            "MEMENTO_PARENT_NONE",
            "NAME_NONE",
            "SPRITE_NONE",
            "ITEM_NONE",
            "CHARACTER_NONE",
            "Err:509",
        ]
    )
    ws_ev.append(
        [
            1,
            "MEMENTO_PARENT_BOX",
            "NAME_MEMENTO_BOX",
            "SPRITE_BOX_CLOSED",
            "ITEM_BOX",
            "CHARACTER_MAIN",
            "Err:509",
        ]
    )
    ws_ev.append(
        [
            2,
            "MEMENTO_PARENT_LAST",
            "NAME_LAST",
            "SPRITE_NONE",
            "ITEM_NONE",
            "CHARACTER_MAIN",
            "Err:509",
        ]
    )
    ws_ev.append([])
    ws_ev.append(["N", "MEMENTO_ID", "Parent", "Phrase", "Final"])
    ws_ev.append([0, "MEMENTO_NONE", "MEMENTO_PARENT_NONE", "PHRASE_NONE", False])
    ws_ev.append([1, "MEMENTO_BOX_1", "MEMENTO_PARENT_BOX", "PHRASE_MEMENTO_1", False])
    ws_ev.append([2, "MEMENTO_BOX_2", "MEMENTO_PARENT_BOX", "PHRASE_MEMENTO_2", True])
    ws_ev.append([3, "MEMENTO_LAST", "MEMENTO_PARENT_LAST", "PHRASE_NONE", False])
    ws_ev.append([])
    ws_ev.append(["N", "EVENT_COMBI_ID"])
    ws_ev.append([0, "Err:509"])
    ws_ev.append([1, "Err:509"])

    # 14. PREFABS
    ws_pref = wb.create_sheet("PREFABS")
    ws_pref.append(["N", "DETAIL_ID", "PREFAB_ADDRESSABLE"])
    ws_pref.append([0, "PREFAB_NONE", "PrefabEnum.PREFAB_NONE"])
    ws_pref.append([1, "PREFAB_MAINCHAR", "PrefabEnum.PREFAB_MAINCHARACTER"])
    ws_pref.append([2, "DETAIL_LAST", "PrefabEnum.PREFAB_NONE"])

    # 15. ANIMATIONS (2 stacked tables)
    ws_anim = wb.create_sheet("ANIMATIONS")
    ws_anim.append(["N", "ANIMATION_ID", "CAUSES_GAME_ANIM_MODE"])
    ws_anim.append([0, "ANIMATION_NONE", False])
    ws_anim.append([1, "ANIMATION_OPEN_BOX", True])
    ws_anim.append([2, "ANIMATION_LAST", False])
    ws_anim.append([])
    ws_anim.append(["N", "CARD_GAME_ID", "Useless_"])
    ws_anim.append([0, "CARD_GAME_NONE", False])
    ws_anim.append([1, "CARD_GAME_TEST", False])

    # 16. _TODO (ignored auxiliary sheet)
    ws_todo = wb.create_sheet("_TODO")
    ws_todo.append(["TASK", "PRIO", "DONE", "ONGOING"])
    ws_todo.append(["Sample task", 1, False, True])

    target_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(target_path)
    return target_path


@pytest.fixture
def sample_workbook_path(tmp_path: Path) -> Path:
    """Return a path to a freshly created minimal valid .xlsx workbook in tmp_path."""
    return build_minimal_valid_workbook(tmp_path / "minimal_valid.xlsx")
