"""Per-table uppercase CSV exporter for GameDatabase (standard RFC 4180 comma delimiter)."""

import csv
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import EventRef
from fifth_room_tooling.io.errors import CsvExportError


@dataclass(frozen=True)
class CsvExportSummary:
    """Structured result of a batch CSV export across all GameDatabase tables."""

    output_dir: Path
    written_files: dict[str, Path]
    row_counts: dict[str, int]
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def files_written_count(self) -> int:
        """Return total number of CSV files successfully written."""
        return len(self.written_files)

    @property
    def total_rows(self) -> int:
        """Return total number of data rows (excluding headers) exported across all tables."""
        return sum(self.row_counts.values())

    @property
    def has_errors(self) -> bool:
        """Return True if at least one table failed to export."""
        return bool(self.errors)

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
) -> tuple[Path, int]:
    file_path = output_dir / filename
    count = 0
    try:
        with file_path.open("w", encoding=encoding, newline="") as handle:
            writer = csv.writer(handle, delimiter=",", lineterminator="\n")
            writer.writerow(headers)
            for row in rows:
                writer.writerow(row)
                count += 1
    except OSError as exc:
        raise CsvExportError(f"Failed to write CSV '{file_path}': {exc}") from exc
    return file_path, count


def _build_export_specs(
    db: GameDatabase,
) -> list[tuple[str, str, list[str], list[list[object]]]]:
    """Build deterministic (table_key, filename, headers, rows) specs for all 30 tables."""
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
    services_headers = [
        "N",
        "SERVICE_ID",
        "SPECIAL_DELEGATE",
        "SERVICE_ROUTE",
        "Description",
        "Separator",
        *db.service_modules,
    ]
    return [
        (
            "VARMAP",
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
        ),
        (
            "SERVICES",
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
        ),
        (
            "ITEMS",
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
        ),
        (
            "ACTION_CONDITIONS",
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
        ),
        (
            "UNCHAIN_CONDITIONS",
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
        ),
        (
            "ACTIONS",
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
        ),
        (
            "SPRITES",
            "SPRITES.csv",
            ["N", "SPRITE_ID", "PATH", "ATLAS"],
            [[r.index, r.sprite_id, r.path, r.atlas] for r in db.sprites],
        ),
        (
            "SOUNDS",
            "SOUNDS.csv",
            ["N", "SOUND_ID", "Effect", "PATH"],
            [[r.index, r.sound_id, r.effect, r.path] for r in db.sounds],
        ),
        (
            "DIALOGS",
            "DIALOGS.csv",
            ["N", "DIALOG_ID", "Talkers", "Options"],
            [
                [r.index, r.dialog_id, _fmt_list(r.talker_item_ids), _fmt_list(r.option_ids)]
                for r in db.dialogs
            ],
        ),
        (
            "DIALOG_OPTIONS",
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
        ),
        (
            "DECISIONS",
            "DECISIONS.csv",
            ["N", "DECISION_ID", "OPTIONS"],
            [[r.index, r.decision_id, _fmt_list(r.option_ids)] for r in db.decisions],
        ),
        (
            "DECISION_OPTIONS",
            "DECISION_OPTIONS.csv",
            ["N", "DECISION_OPTION_ID", "Phrase", "ActionsTriggered"],
            [
                [r.index, r.option_id, r.phrase_id, _fmt_list(r.actions_triggered)]
                for r in db.decision_options
            ],
        ),
        (
            "NAMES",
            "NAMES.csv",
            ["N", "NAME_ID", "Name_English", "Name_Spanish"],
            [[r.index, r.name_id, r.name_english, r.name_spanish] for r in db.names],
        ),
        (
            "PHRASES",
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
        ),
        (
            "ROOMS",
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
        ),
        (
            "CHARACTER_TYPES",
            "CHARACTER_TYPES.csv",
            ["N", "CHARACTER_TYPE_ID"],
            [[r.index, r.entry_id] for r in db.character_types],
        ),
        (
            "ITEM_USE_ANIMATIONS",
            "ITEM_USE_ANIMATIONS.csv",
            ["N", "ANIMATION_ID"],
            [[r.index, r.entry_id] for r in db.item_use_animations],
        ),
        (
            "INTERACTIONS",
            "INTERACTIONS.csv",
            ["N", "INTERACTION_ID"],
            [[r.index, r.entry_id] for r in db.interactions],
        ),
        (
            "ACTION_TYPES",
            "ACTION_TYPES.csv",
            ["N", "ACTION_TYPE_ID"],
            [[r.index, r.entry_id] for r in db.action_types],
        ),
        (
            "ANIMATION_TRIGGERS",
            "ANIMATION_TRIGGERS.csv",
            ["N", "ANIMATION_TRIGGER_ID", "Comment"],
            [[r.index, r.entry_id, r.comment] for r in db.animation_triggers],
        ),
        (
            "ITEM_FAMILY_TYPES",
            "ITEM_FAMILY_TYPES.csv",
            ["N", "ITEM_FAMILY_TYPE_ID"],
            [[r.index, r.entry_id] for r in db.item_family_types],
        ),
        (
            "MOMENT_TYPES",
            "MOMENT_TYPES.csv",
            ["N", "MOMENT_TYPE_ID"],
            [[r.index, r.entry_id] for r in db.moment_types],
        ),
        (
            "CUSTOM_FUNCTIONS",
            "CUSTOM_FUNCTIONS.csv",
            ["N", "CUSTOM_FUNCTION_ID"],
            [[r.index, r.entry_id] for r in db.custom_functions],
        ),
        (
            "EVENTS",
            "EVENTS.csv",
            ["N", "EVENT_ID"],
            [[r.index, r.event_id] for r in db.events],
        ),
        (
            "MEMENTO_PARENTS",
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
        ),
        (
            "MEMENTOS",
            "MEMENTOS.csv",
            ["N", "MEMENTO_ID", "Parent", "Phrase", "Final"],
            [
                [r.index, r.memento_id, r.parent_id, r.phrase_id, _fmt_bool(r.final)]
                for r in db.mementos
            ],
        ),
        (
            "EVENT_COMBIS",
            "EVENT_COMBIS.csv",
            ["N", "EVENT_COMBI_ID"],
            [[idx, combi] for idx, combi in enumerate(db.get_event_combinations())],
        ),
        (
            "PREFABS",
            "PREFABS.csv",
            ["N", "DETAIL_ID", "PREFAB_ADDRESSABLE"],
            [[r.index, r.detail_id, r.prefab_addressable] for r in db.prefabs],
        ),
        (
            "ANIMATIONS",
            "ANIMATIONS.csv",
            ["N", "ANIMATION_ID", "CAUSES_GAME_ANIM_MODE"],
            [[r.index, r.animation_id, _fmt_bool(r.causes_game_anim_mode)] for r in db.animations],
        ),
        (
            "CARD_GAMES",
            "CARD_GAMES.csv",
            ["N", "CARD_GAME_ID", "Useless_"],
            [[r.index, r.card_game_id, _fmt_bool(r.useless)] for r in db.card_games],
        ),
    ]


def export_database_to_csv_dir_with_report(
    db: GameDatabase,
    output_dir: Path,
    *,
    recalculate: bool = True,
    encoding: str = "utf-8",
    on_progress: Callable[[int, int, str], None] | None = None,
    continue_on_error: bool = False,
) -> CsvExportSummary:
    """Export all tables in GameDatabase as UPPERCASE .csv files with progress & summary."""
    if recalculate:
        db.recalculate_derived_values()

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CsvExportError(f"Could not create export directory '{output_dir}': {exc}") from exc

    specs = _build_export_specs(db)
    total = len(specs)
    written: dict[str, Path] = {}
    row_counts: dict[str, int] = {}
    errors: dict[str, str] = {}

    for step, (table_key, filename, headers, rows) in enumerate(specs, start=1):
        try:
            file_path, count = _write_csv(output_dir, filename, headers, rows, encoding=encoding)
            written[table_key] = file_path
            row_counts[table_key] = count
        except CsvExportError as exc:
            if not continue_on_error:
                raise
            errors[table_key] = str(exc)
        if on_progress is not None:
            on_progress(step, total, table_key)

    return CsvExportSummary(
        output_dir=output_dir,
        written_files=written,
        row_counts=row_counts,
        errors=errors,
    )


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
    summary = export_database_to_csv_dir_with_report(
        db,
        output_dir,
        recalculate=recalculate,
        encoding=encoding,
        continue_on_error=False,
    )
    return summary.written_files
