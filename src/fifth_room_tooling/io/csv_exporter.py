"""Per-table uppercase CSV exporter for GameDatabase (standard RFC 4180 comma delimiter)."""

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import EventRef
from fifth_room_tooling.io.errors import CsvExportError

CSV_TABLE_FILENAMES: tuple[str, ...] = (
    "VARMAP.csv",
    "SERVICES.csv",
    "ITEMS.csv",
    "ACTION_CONDITIONS.csv",
    "UNCHAIN_CONDITIONS.csv",
    "ACTIONS.csv",
    "SPRITES.csv",
    "SOUNDS.csv",
    "DIALOGS.csv",
    "DIALOG_OPTIONS.csv",
    "DECISIONS.csv",
    "DECISION_OPTIONS.csv",
    "NAMES.csv",
    "PHRASES.csv",
    "ROOMS.csv",
    "CHARACTER_TYPES.csv",
    "ITEM_USE_ANIMATIONS.csv",
    "INTERACTIONS.csv",
    "ACTION_TYPES.csv",
    "ANIMATION_TRIGGERS.csv",
    "ITEM_FAMILY_TYPES.csv",
    "MOMENT_TYPES.csv",
    "CUSTOM_FUNCTIONS.csv",
    "EVENTS.csv",
    "MEMENTO_PARENTS.csv",
    "MEMENTOS.csv",
    "EVENT_COMBIS.csv",
    "PREFABS.csv",
    "ANIMATIONS.csv",
    "CARD_GAMES.csv",
)


def _fmt_bool(value: bool) -> str:
    return "TRUE" if value else "FALSE"


def _fmt_yn(value: bool) -> str:
    return "Y" if value else "N"


def _fmt_list(values: Sequence[str]) -> str:
    return ", ".join(values)


def _fmt_events(events: Sequence[EventRef]) -> str:
    return ", ".join(ref.format() for ref in events)


def _write_csv(
    output_dir: Path,
    filename: str,
    headers: Sequence[str],
    rows: Iterable[Sequence[object]],
    encoding: str = "utf-8",
) -> Path:
    file_path = output_dir / filename
    try:
        with file_path.open("w", encoding=encoding, newline="") as handle:
            writer = csv.writer(handle, delimiter=",", lineterminator="\n")
            writer.writerow(headers)
            for row in rows:
                writer.writerow(row)
    except OSError as exc:
        raise CsvExportError(f"Failed to write CSV '{file_path}': {exc}") from exc
    return file_path


def export_database_to_csv_dir(
    db: GameDatabase,
    output_dir: Path,
    *,
    recalculate: bool = True,
    encoding: str = "utf-8",
) -> dict[str, Path]:
    """Export every table in GameDatabase as a separate UPPERCASE .csv file.

    Preserves sentinel rows, ', ' separators in list fields, '|' in MEMENTO_PARENTS.Children,
    and '%' comma escapes in PHRASES.
    """
    if recalculate:
        db.recalculate_derived_values()

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CsvExportError(f"Could not create export directory '{output_dir}': {exc}") from exc

    written: dict[str, Path] = {}

    # 1. VARMAP
    varmap_headers = [
        "N",
        "ENUM_ID",
        "TYPE",
        "SAFE",
        "ARRAY",
        "DEFVALUE",
        "SAVE",
        "Separator",
        *db.varmap_modules,
    ]
    written["VARMAP"] = _write_csv(
        output_dir,
        "VARMAP.csv",
        varmap_headers,
        [
            [
                r.index,
                r.enum_id,
                r.var_type,
                r.safe,
                r.array_size,
                r.default_value,
                _fmt_yn(r.save),
                "",
                *(r.module_access.get(mod, "-") for mod in db.varmap_modules),
            ]
            for r in db.varmap
        ],
        encoding=encoding,
    )

    # 2. SERVICES
    services_headers = [
        "N",
        "SERVICE_ID",
        "SPECIAL_DELEGATE",
        "SERVICE_ROUTE",
        "Description",
        "Separator",
        *db.service_modules,
    ]
    written["SERVICES"] = _write_csv(
        output_dir,
        "SERVICES.csv",
        services_headers,
        [
            [
                r.index,
                r.service_id,
                r.special_delegate,
                r.service_route,
                r.description,
                "",
                *(r.module_access.get(mod, "-") for mod in db.service_modules),
            ]
            for r in db.services
        ],
        encoding=encoding,
    )

    # 3. ITEMS
    written["ITEMS"] = _write_csv(
        output_dir,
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
                r.index,
                r.item_id,
                r.name_id,
                r.family_type,
                _fmt_list(r.sprite_ids),
                r.default_sprite_id,
                _fmt_bool(r.pickable),
                _fmt_bool(r.idea),
                _fmt_bool(r.ext_usable),
                r.sprite_pickable_id,
                r.prefab_id,
                _fmt_bool(r.is_prefab_detail),
                _fmt_list(r.action_condition_ids),
            ]
            for r in db.items
        ],
        encoding=encoding,
    )

    # 4. ACTION_CONDITIONS
    written["ACTION_CONDITIONS"] = _write_csv(
        output_dir,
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
                r.index,
                r.cond_id,
                _fmt_events(r.needed_events),
                r.needed_moment_day,
                r.src_char,
                r.src_item,
                r.action_ok,
                r.action_waypoint_tag,
                _fmt_list(r.triggered_actions),
            ]
            for r in db.action_conditions
        ],
        encoding=encoding,
    )

    # 5. UNCHAIN_CONDITIONS
    written["UNCHAIN_CONDITIONS"] = _write_csv(
        output_dir,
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
                r.index,
                r.unchain_id,
                _fmt_bool(r.only_by_request),
                _fmt_bool(r.repeat),
                _fmt_bool(r.is_one_shot),
                r.ignore_if_event.format(),
                _fmt_events(r.needed_events),
                r.needed_moment_day,
                _fmt_list(r.triggered_actions),
            ]
            for r in db.unchain_conditions
        ],
        encoding=encoding,
    )

    # 6. ACTIONS
    written["ACTIONS"] = _write_csv(
        output_dir,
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
                r.index,
                r.action_id,
                _fmt_bool(r.wait_for_end),
                r.action_type,
                r.target_item,
                r.target_sprite,
                r.target_character,
                r.target_memento,
                _fmt_events(r.target_events),
                r.target_decision,
                r.target_moment_of_day,
                r.target_dialogue,
                r.target_dialogue_option,
                r.target_phrase,
                r.trigger_animation,
                r.target_animation,
                r.target_sound,
                r.target_scene,
                r.target_waypoint_tag,
                r.option_bool_nullable_1.value,
                r.option_bool_nullable_2.value,
                r.option_int,
                r.delay_ms,
                r.custom_function,
                r.target_card_game,
            ]
            for r in db.actions
        ],
        encoding=encoding,
    )

    # 7. SPRITES
    written["SPRITES"] = _write_csv(
        output_dir,
        "SPRITES.csv",
        ["N", "SPRITE_ID", "PATH", "ATLAS"],
        [[r.index, r.sprite_id, r.path, r.atlas] for r in db.sprites],
        encoding=encoding,
    )

    # 8. SOUNDS
    written["SOUNDS"] = _write_csv(
        output_dir,
        "SOUNDS.csv",
        ["N", "SOUND_ID", "Effect", "PATH"],
        [[r.index, r.sound_id, r.effect, r.path] for r in db.sounds],
        encoding=encoding,
    )

    # 9. DIALOGS
    written["DIALOGS"] = _write_csv(
        output_dir,
        "DIALOGS.csv",
        ["N", "DIALOG_ID", "Talkers", "Options"],
        [
            [r.index, r.dialog_id, _fmt_list(r.talker_item_ids), _fmt_list(r.option_ids)]
            for r in db.dialogs
        ],
        encoding=encoding,
    )

    # 10. DIALOG_OPTIONS
    written["DIALOG_OPTIONS"] = _write_csv(
        output_dir,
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
                r.index,
                r.option_id,
                _fmt_events(r.needed_events),
                r.needed_moment_of_day,
                _fmt_list(r.actions_triggered),
                r.dialog_triggered,
                _fmt_bool(r.is_randomized),
                _fmt_list(r.phrase_ids),
            ]
            for r in db.dialog_options
        ],
        encoding=encoding,
    )

    # 11. DECISIONS
    written["DECISIONS"] = _write_csv(
        output_dir,
        "DECISIONS.csv",
        ["N", "DECISION_ID", "OPTIONS"],
        [[r.index, r.decision_id, _fmt_list(r.option_ids)] for r in db.decisions],
        encoding=encoding,
    )

    # 12. DECISION_OPTIONS
    written["DECISION_OPTIONS"] = _write_csv(
        output_dir,
        "DECISION_OPTIONS.csv",
        ["N", "DECISION_OPTION_ID", "Phrase", "ActionsTriggered"],
        [
            [r.index, r.option_id, r.phrase_id, _fmt_list(r.actions_triggered)]
            for r in db.decision_options
        ],
        encoding=encoding,
    )

    # 13. NAMES
    written["NAMES"] = _write_csv(
        output_dir,
        "NAMES.csv",
        ["N", "NAME_ID", "Name_English", "Name_Spanish"],
        [[r.index, r.name_id, r.name_english, r.name_spanish] for r in db.names],
        encoding=encoding,
    )

    # 14. PHRASES
    written["PHRASES"] = _write_csv(
        output_dir,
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
                r.index,
                r.phrase_id,
                r.talker_index,
                r.sound_id,
                r.animation_trigger_talker_1,
                r.animation_trigger_talker_2,
                r.animation_trigger_talker_3,
                r.text_english,
                r.text_spanish,
            ]
            for r in db.phrases
        ],
        encoding=encoding,
    )

    # 15. ROOMS
    written["ROOMS"] = _write_csv(
        output_dir,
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
                r.index,
                r.room_id,
                _fmt_list(r.background_sprites),
                _fmt_list(r.background_music),
                _fmt_list(r.needed_background_sprites),
                _fmt_list(r.needed_items),
                _fmt_list(r.needed_prefabs),
                _fmt_list(r.needed_sounds),
                _fmt_list(r.background_action_conditions_6s),
                _fmt_list(r.on_entry_conditions),
                _fmt_list(r.on_exit_conditions),
            ]
            for r in db.rooms
        ],
        encoding=encoding,
    )

    # 16..23. TYPES catalogs
    written["CHARACTER_TYPES"] = _write_csv(
        output_dir,
        "CHARACTER_TYPES.csv",
        ["N", "CHARACTER_TYPE_ID"],
        [[r.index, r.entry_id] for r in db.character_types],
        encoding=encoding,
    )
    written["ITEM_USE_ANIMATIONS"] = _write_csv(
        output_dir,
        "ITEM_USE_ANIMATIONS.csv",
        ["N", "ANIMATION_ID"],
        [[r.index, r.entry_id] for r in db.item_use_animations],
        encoding=encoding,
    )
    written["INTERACTIONS"] = _write_csv(
        output_dir,
        "INTERACTIONS.csv",
        ["N", "INTERACTION_ID"],
        [[r.index, r.entry_id] for r in db.interactions],
        encoding=encoding,
    )
    written["ACTION_TYPES"] = _write_csv(
        output_dir,
        "ACTION_TYPES.csv",
        ["N", "ACTION_TYPE_ID"],
        [[r.index, r.entry_id] for r in db.action_types],
        encoding=encoding,
    )
    written["ANIMATION_TRIGGERS"] = _write_csv(
        output_dir,
        "ANIMATION_TRIGGERS.csv",
        ["N", "ANIMATION_TRIGGER_ID", "Comment"],
        [[r.index, r.entry_id, r.comment] for r in db.animation_triggers],
        encoding=encoding,
    )
    written["ITEM_FAMILY_TYPES"] = _write_csv(
        output_dir,
        "ITEM_FAMILY_TYPES.csv",
        ["N", "ITEM_FAMILY_TYPE_ID"],
        [[r.index, r.entry_id] for r in db.item_family_types],
        encoding=encoding,
    )
    written["MOMENT_TYPES"] = _write_csv(
        output_dir,
        "MOMENT_TYPES.csv",
        ["N", "MOMENT_TYPE_ID"],
        [[r.index, r.entry_id] for r in db.moment_types],
        encoding=encoding,
    )
    written["CUSTOM_FUNCTIONS"] = _write_csv(
        output_dir,
        "CUSTOM_FUNCTIONS.csv",
        ["N", "CUSTOM_FUNCTION_ID"],
        [[r.index, r.entry_id] for r in db.custom_functions],
        encoding=encoding,
    )

    # 24..27. EVENTS & MEMENTOS (+ derived EVENT_COMBIS)
    written["EVENTS"] = _write_csv(
        output_dir,
        "EVENTS.csv",
        ["N", "EVENT_ID"],
        [[r.index, r.event_id] for r in db.events],
        encoding=encoding,
    )
    written["MEMENTO_PARENTS"] = _write_csv(
        output_dir,
        "MEMENTO_PARENTS.csv",
        ["N", "MEMENTO_PARENT_ID", "Name", "Sprite", "AssocItem", "AssocChar", "Children"],
        [
            [
                r.index,
                r.parent_id,
                r.name_id,
                r.sprite_id,
                r.assoc_item_id,
                r.assoc_char_id,
                db.get_memento_children_joined(r.parent_id),
            ]
            for r in db.memento_parents
        ],
        encoding=encoding,
    )
    written["MEMENTOS"] = _write_csv(
        output_dir,
        "MEMENTOS.csv",
        ["N", "MEMENTO_ID", "Parent", "Phrase", "Final"],
        [
            [r.index, r.memento_id, r.parent_id, r.phrase_id, _fmt_bool(r.final)]
            for r in db.mementos
        ],
        encoding=encoding,
    )
    written["EVENT_COMBIS"] = _write_csv(
        output_dir,
        "EVENT_COMBIS.csv",
        ["N", "EVENT_COMBI_ID"],
        [[idx, combi] for idx, combi in enumerate(db.get_event_combinations())],
        encoding=encoding,
    )

    # 28. PREFABS
    written["PREFABS"] = _write_csv(
        output_dir,
        "PREFABS.csv",
        ["N", "DETAIL_ID", "PREFAB_ADDRESSABLE"],
        [[r.index, r.detail_id, r.prefab_addressable] for r in db.prefabs],
        encoding=encoding,
    )

    # 29..30. ANIMATIONS & CARD_GAMES
    written["ANIMATIONS"] = _write_csv(
        output_dir,
        "ANIMATIONS.csv",
        ["N", "ANIMATION_ID", "CAUSES_GAME_ANIM_MODE"],
        [[r.index, r.animation_id, _fmt_bool(r.causes_game_anim_mode)] for r in db.animations],
        encoding=encoding,
    )
    written["CARD_GAMES"] = _write_csv(
        output_dir,
        "CARD_GAMES.csv",
        ["N", "CARD_GAME_ID", "Useless_"],
        [[r.index, r.card_game_id, _fmt_bool(r.useless)] for r in db.card_games],
        encoding=encoding,
    )

    return written
