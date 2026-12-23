"""Pure domain referential-integrity and consistency validation for GameDatabase."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import (
    VARMAP_MODULE_ACCESS_VALUES,
    EventRef,
    ValidationIssue,
    ValidationSeverity,
    is_valid_varmap_access,
)


class _IndexedRow(Protocol):
    index: int


@dataclass
class ValidationReport:
    """Aggregated result of validating a GameDatabase."""

    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def errors(self) -> list[ValidationIssue]:
        """Return only ERROR-level issues."""
        return [issue for issue in self.issues if issue.severity == ValidationSeverity.ERROR]

    @property
    def warnings(self) -> list[ValidationIssue]:
        """Return only WARNING-level issues."""
        return [issue for issue in self.issues if issue.severity == ValidationSeverity.WARNING]

    @property
    def is_valid(self) -> bool:
        """Return True when there are zero ERROR-level issues."""
        return not self.errors


def _check_ids_and_indices(
    issues: list[ValidationIssue],
    sheet: str,
    table: str,
    id_column: str,
    rows: Sequence[_IndexedRow],
    ids: Sequence[str],
    start_index: int = 0,
) -> set[str]:
    seen: set[str] = set()
    for pos, (row, entry_id) in enumerate(zip(rows, ids, strict=True)):
        expected_index = start_index + pos
        if row.index != expected_index:
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.WARNING,
                    code="NON_SEQUENTIAL_INDEX",
                    sheet=sheet,
                    table=table,
                    row_index=pos,
                    column="N",
                    message=(
                        f"Row index N={row.index} does not match expected sequential value "
                        f"{expected_index}."
                    ),
                )
            )
        if not entry_id.strip():
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.ERROR,
                    code="EMPTY_ID",
                    sheet=sheet,
                    table=table,
                    row_index=pos,
                    column=id_column,
                    message=f"Empty identifier in column '{id_column}'.",
                )
            )
            continue
        if entry_id in seen:
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.ERROR,
                    code="DUPLICATE_ID",
                    sheet=sheet,
                    table=table,
                    row_index=pos,
                    column=id_column,
                    message=f"Duplicate identifier '{entry_id}' in '{table}'.",
                )
            )
        seen.add(entry_id)
    return seen


def _check_ref(
    issues: list[ValidationIssue],
    sheet: str,
    table: str,
    row_index: int,
    column: str,
    value: str,
    valid_ids: set[str],
    target_table: str,
    allow_empty: bool = False,
) -> None:
    if not value:
        if not allow_empty:
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.ERROR,
                    code="EMPTY_REFERENCE",
                    sheet=sheet,
                    table=table,
                    row_index=row_index,
                    column=column,
                    message=f"Empty reference to '{target_table}' in column '{column}'.",
                )
            )
        return
    if value not in valid_ids:
        issues.append(
            ValidationIssue(
                severity=ValidationSeverity.ERROR,
                code="BROKEN_REFERENCE",
                sheet=sheet,
                table=table,
                row_index=row_index,
                column=column,
                message=f"Unknown reference '{value}' (expected ID in '{target_table}').",
            )
        )


def _check_ref_list(
    issues: list[ValidationIssue],
    sheet: str,
    table: str,
    row_index: int,
    column: str,
    values: Iterable[str],
    valid_ids: set[str],
    target_table: str,
) -> None:
    for value in values:
        _check_ref(issues, sheet, table, row_index, column, value, valid_ids, target_table)


def _check_event_refs(
    issues: list[ValidationIssue],
    sheet: str,
    table: str,
    row_index: int,
    column: str,
    refs: Iterable[EventRef],
    valid_events: set[str],
) -> None:
    for ref in refs:
        _check_ref(issues, sheet, table, row_index, column, ref.event_id, valid_events, "EVENTS")


def validate_game_database(db: GameDatabase) -> ValidationReport:
    """Validate uniqueness, indices, ranges, and cross-table references in a GameDatabase."""
    issues: list[ValidationIssue] = []

    # 1. Collect IDs and verify uniqueness & sequential indices
    _check_ids_and_indices(
        issues, "VARMAP", "VARMAP", "ENUM_ID", db.varmap, [r.enum_id for r in db.varmap]
    )
    _check_ids_and_indices(
        issues,
        "SERVICES",
        "SERVICES",
        "SERVICE_ID",
        db.services,
        [r.service_id for r in db.services],
    )
    item_ids = _check_ids_and_indices(
        issues, "ITEMS", "ITEMS", "ITEM_ID", db.items, [r.item_id for r in db.items]
    )
    cond_ids = _check_ids_and_indices(
        issues,
        "ACTION_CONDS",
        "ACTION_CONDITIONS",
        "ACTION_COND_ID",
        db.action_conditions,
        [r.cond_id for r in db.action_conditions],
    )
    unchain_ids = _check_ids_and_indices(
        issues,
        "ACTION_CONDS",
        "UNCHAIN_CONDITIONS",
        "UNCHAIN_ID",
        db.unchain_conditions,
        [r.unchain_id for r in db.unchain_conditions],
    )
    action_ids = _check_ids_and_indices(
        issues,
        "ACTION_CONDS",
        "ACTIONS",
        "ACTION_ID",
        db.actions,
        [r.action_id for r in db.actions],
    )
    sprite_ids = _check_ids_and_indices(
        issues, "SPRITES", "SPRITES", "SPRITE_ID", db.sprites, [r.sprite_id for r in db.sprites]
    )
    sound_ids = _check_ids_and_indices(
        issues, "SOUNDS", "SOUNDS", "SOUND_ID", db.sounds, [r.sound_id for r in db.sounds]
    )
    dialog_ids = _check_ids_and_indices(
        issues, "DIALOGS", "DIALOGS", "DIALOG_ID", db.dialogs, [r.dialog_id for r in db.dialogs]
    )
    dialog_option_ids = _check_ids_and_indices(
        issues,
        "DIALOGS",
        "DIALOG_OPTIONS",
        "DIALOG_OPTION_ID",
        db.dialog_options,
        [r.option_id for r in db.dialog_options],
    )
    decision_ids = _check_ids_and_indices(
        issues,
        "DECISIONS",
        "DECISIONS",
        "DECISION_ID",
        db.decisions,
        [r.decision_id for r in db.decisions],
    )
    decision_option_ids = _check_ids_and_indices(
        issues,
        "DECISIONS",
        "DECISION_OPTIONS",
        "DECISION_OPTION_ID",
        db.decision_options,
        [r.option_id for r in db.decision_options],
    )
    name_ids = _check_ids_and_indices(
        issues, "NAMES", "NAMES", "NAME_ID", db.names, [r.name_id for r in db.names]
    )
    phrase_ids = _check_ids_and_indices(
        issues, "PHRASES", "PHRASES", "PHRASE_ID", db.phrases, [r.phrase_id for r in db.phrases]
    )
    room_ids = _check_ids_and_indices(
        issues,
        "ROOMS",
        "ROOMS",
        "ROOM_ID",
        db.rooms,
        [r.room_id for r in db.rooms],
        start_index=-1,
    )
    character_ids = _check_ids_and_indices(
        issues,
        "TYPES",
        "CHARACTER_TYPES",
        "CHARACTER_TYPE_ID",
        db.character_types,
        [r.entry_id for r in db.character_types],
    )
    _check_ids_and_indices(
        issues,
        "TYPES",
        "ITEM_USE_ANIMATIONS",
        "ANIMATION_ID",
        db.item_use_animations,
        [r.entry_id for r in db.item_use_animations],
    )
    interaction_ids = _check_ids_and_indices(
        issues,
        "TYPES",
        "INTERACTIONS",
        "INTERACTION_ID",
        db.interactions,
        [r.entry_id for r in db.interactions],
    )
    action_type_ids = _check_ids_and_indices(
        issues,
        "TYPES",
        "ACTION_TYPES",
        "ACTION_TYPE_ID",
        db.action_types,
        [r.entry_id for r in db.action_types],
    )
    animation_trigger_ids = _check_ids_and_indices(
        issues,
        "TYPES",
        "ANIMATION_TRIGGERS",
        "ANIMATION_TRIGGER_ID",
        db.animation_triggers,
        [r.entry_id for r in db.animation_triggers],
    )
    item_family_ids = _check_ids_and_indices(
        issues,
        "TYPES",
        "ITEM_FAMILY_TYPES",
        "ITEM_FAMILY_TYPE_ID",
        db.item_family_types,
        [r.entry_id for r in db.item_family_types],
    )
    moment_ids = _check_ids_and_indices(
        issues,
        "TYPES",
        "MOMENT_TYPES",
        "MOMENT_TYPE_ID",
        db.moment_types,
        [r.entry_id for r in db.moment_types],
    )
    custom_fn_ids = _check_ids_and_indices(
        issues,
        "TYPES",
        "CUSTOM_FUNCTIONS",
        "CUSTOM_FUNCTION_ID",
        db.custom_functions,
        [r.entry_id for r in db.custom_functions],
    )
    event_ids = _check_ids_and_indices(
        issues, "EVENTS", "EVENTS", "EVENT_ID", db.events, [r.event_id for r in db.events]
    )
    memento_parent_ids = _check_ids_and_indices(
        issues,
        "EVENTS",
        "MEMENTO_PARENTS",
        "MEMENTO_PARENT_ID",
        db.memento_parents,
        [r.parent_id for r in db.memento_parents],
    )
    memento_ids = _check_ids_and_indices(
        issues,
        "EVENTS",
        "MEMENTOS",
        "MEMENTO_ID",
        db.mementos,
        [r.memento_id for r in db.mementos],
    )
    prefab_ids = _check_ids_and_indices(
        issues, "PREFABS", "PREFABS", "DETAIL_ID", db.prefabs, [r.detail_id for r in db.prefabs]
    )
    animation_ids = _check_ids_and_indices(
        issues,
        "ANIMATIONS",
        "ANIMATIONS",
        "ANIMATION_ID",
        db.animations,
        [r.animation_id for r in db.animations],
    )
    card_game_ids = _check_ids_and_indices(
        issues,
        "ANIMATIONS",
        "CARD_GAMES",
        "CARD_GAME_ID",
        db.card_games,
        [r.card_game_id for r in db.card_games],
    )

    # 2. Cross-table foreign keys & consistency rules
    allowed_varmap_display = ", ".join(VARMAP_MODULE_ACCESS_VALUES)
    for pos, varmap_entry in enumerate(db.varmap):
        for mod in db.varmap_modules:
            access_val = varmap_entry.module_access.get(mod, "-")
            if not is_valid_varmap_access(access_val):
                issues.append(
                    ValidationIssue(
                        severity=ValidationSeverity.ERROR,
                        code="INVALID_VARMAP_ACCESS",
                        sheet="VARMAP",
                        table="VARMAP",
                        row_index=pos,
                        column=mod,
                        message=(
                            f"Invalid VARMAP access '{access_val}' for '{varmap_entry.enum_id}' "
                            f"in module '{mod}' (expected one of: {allowed_varmap_display})."
                        ),
                    )
                )

    for pos, item in enumerate(db.items):
        _check_ref(issues, "ITEMS", "ITEMS", pos, "Name", item.name_id, name_ids, "NAMES")
        _check_ref(
            issues,
            "ITEMS",
            "ITEMS",
            pos,
            "FamilyType",
            item.family_type,
            item_family_ids,
            "ITEM_FAMILY_TYPES",
        )
        _check_ref_list(
            issues, "ITEMS", "ITEMS", pos, "Sprites", item.sprite_ids, sprite_ids, "SPRITES"
        )
        _check_ref(
            issues,
            "ITEMS",
            "ITEMS",
            pos,
            "DefaultSprite",
            item.default_sprite_id,
            sprite_ids,
            "SPRITES",
        )
        _check_ref(
            issues,
            "ITEMS",
            "ITEMS",
            pos,
            "SpritePickable",
            item.sprite_pickable_id,
            sprite_ids,
            "SPRITES",
        )
        _check_ref(issues, "ITEMS", "ITEMS", pos, "PrefabID", item.prefab_id, prefab_ids, "PREFABS")
        _check_ref_list(
            issues,
            "ITEMS",
            "ITEMS",
            pos,
            "ActionConditions",
            item.action_condition_ids,
            cond_ids,
            "ACTION_CONDITIONS",
        )
        if (
            item.default_sprite_id not in ("SPRITE_NONE", "SPRITE_BLANK")
            and item.default_sprite_id in sprite_ids
            and item.default_sprite_id not in item.sprite_ids
        ):
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.WARNING,
                    code="DEFAULT_SPRITE_NOT_IN_SPRITES",
                    sheet="ITEMS",
                    table="ITEMS",
                    row_index=pos,
                    column="DefaultSprite",
                    message=(
                        f"Item '{item.item_id}' DefaultSprite '{item.default_sprite_id}' is not "
                        f"listed in Sprites {item.sprite_ids}."
                    ),
                )
            )

    for pos, cond in enumerate(db.action_conditions):
        _check_event_refs(
            issues,
            "ACTION_CONDS",
            "ACTION_CONDITIONS",
            pos,
            "NeededEvents",
            cond.needed_events,
            event_ids,
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTION_CONDITIONS",
            pos,
            "NeededMomentDay",
            cond.needed_moment_day,
            moment_ids,
            "MOMENT_TYPES",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTION_CONDITIONS",
            pos,
            "srcChar",
            cond.src_char,
            character_ids,
            "CHARACTER_TYPES",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTION_CONDITIONS",
            pos,
            "srcItem",
            cond.src_item,
            item_ids,
            "ITEMS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTION_CONDITIONS",
            pos,
            "Action_OK",
            cond.action_ok,
            interaction_ids,
            "INTERACTIONS",
        )
        _check_ref_list(
            issues,
            "ACTION_CONDS",
            "ACTION_CONDITIONS",
            pos,
            "TriggeredActions",
            cond.triggered_actions,
            action_ids,
            "ACTIONS",
        )

    for pos, unchain in enumerate(db.unchain_conditions):
        _check_event_refs(
            issues,
            "ACTION_CONDS",
            "UNCHAIN_CONDITIONS",
            pos,
            "IgnoreIfEvent",
            [unchain.ignore_if_event],
            event_ids,
        )
        _check_event_refs(
            issues,
            "ACTION_CONDS",
            "UNCHAIN_CONDITIONS",
            pos,
            "NeededEvents",
            unchain.needed_events,
            event_ids,
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "UNCHAIN_CONDITIONS",
            pos,
            "NeededMomentDay",
            unchain.needed_moment_day,
            moment_ids,
            "MOMENT_TYPES",
        )
        _check_ref_list(
            issues,
            "ACTION_CONDS",
            "UNCHAIN_CONDITIONS",
            pos,
            "TriggeredActions",
            unchain.triggered_actions,
            action_ids,
            "ACTIONS",
        )

    for pos, action in enumerate(db.actions):
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "Type",
            action.action_type,
            action_type_ids,
            "ACTION_TYPES",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetItem",
            action.target_item,
            item_ids,
            "ITEMS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetSprite",
            action.target_sprite,
            sprite_ids,
            "SPRITES",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetCharacter",
            action.target_character,
            character_ids,
            "CHARACTER_TYPES",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetMemento",
            action.target_memento,
            memento_ids,
            "MEMENTOS",
        )
        _check_event_refs(
            issues, "ACTION_CONDS", "ACTIONS", pos, "TargetEvents", action.target_events, event_ids
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetDecision",
            action.target_decision,
            decision_ids,
            "DECISIONS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetMomentOfDay",
            action.target_moment_of_day,
            moment_ids,
            "MOMENT_TYPES",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetDialogue",
            action.target_dialogue,
            dialog_ids,
            "DIALOGS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetDialogueOption",
            action.target_dialogue_option,
            dialog_option_ids,
            "DIALOG_OPTIONS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetPhrase",
            action.target_phrase,
            phrase_ids,
            "PHRASES",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TriggerAnimation",
            action.trigger_animation,
            animation_trigger_ids,
            "ANIMATION_TRIGGERS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetAnimation",
            action.target_animation,
            animation_ids,
            "ANIMATIONS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetSound",
            action.target_sound,
            sound_ids,
            "SOUNDS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetScene",
            action.target_scene,
            room_ids,
            "ROOMS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "CustomFunction",
            action.custom_function,
            custom_fn_ids,
            "CUSTOM_FUNCTIONS",
        )
        _check_ref(
            issues,
            "ACTION_CONDS",
            "ACTIONS",
            pos,
            "TargetCardGame",
            action.target_card_game,
            card_game_ids,
            "CARD_GAMES",
        )
        if action.delay_ms < 0:
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.ERROR,
                    code="NEGATIVE_DELAY_MS",
                    sheet="ACTION_CONDS",
                    table="ACTIONS",
                    row_index=pos,
                    column="Delay (ms)",
                    message=f"Action '{action.action_id}' has negative delay_ms={action.delay_ms}.",
                )
            )

    phrase_by_id = {p.phrase_id: p for p in db.phrases}
    dialog_option_by_id = {opt.option_id: opt for opt in db.dialog_options}

    for pos, dialog in enumerate(db.dialogs):
        _check_ref_list(
            issues, "DIALOGS", "DIALOGS", pos, "Talkers", dialog.talker_item_ids, item_ids, "ITEMS"
        )
        _check_ref_list(
            issues,
            "DIALOGS",
            "DIALOGS",
            pos,
            "Options",
            dialog.option_ids,
            dialog_option_ids,
            "DIALOG_OPTIONS",
        )
        if dialog.dialog_id not in ("DIALOG_NONE", "DIALOG_SIMPLE", "DIALOG_LAST"):
            talker_count = len(dialog.talker_item_ids)
            for opt_id in dialog.option_ids:
                opt = dialog_option_by_id.get(opt_id)
                if opt is None:
                    continue
                for p_id in opt.phrase_ids:
                    phrase = phrase_by_id.get(p_id)
                    if phrase is not None and phrase.talker_index >= talker_count:
                        issues.append(
                            ValidationIssue(
                                severity=ValidationSeverity.WARNING,
                                code="TALKER_INDEX_OUT_OF_RANGE",
                                sheet="DIALOGS",
                                table="DIALOGS",
                                row_index=pos,
                                column="Talkers",
                                message=(
                                    f"Dialog '{dialog.dialog_id}' has {talker_count} talker(s), "
                                    f"but phrase '{phrase.phrase_id}' uses TalkerIndex="
                                    f"{phrase.talker_index}."
                                ),
                            )
                        )

    for pos, opt in enumerate(db.dialog_options):
        _check_event_refs(
            issues, "DIALOGS", "DIALOG_OPTIONS", pos, "NeededEvents", opt.needed_events, event_ids
        )
        _check_ref(
            issues,
            "DIALOGS",
            "DIALOG_OPTIONS",
            pos,
            "NeededMomentOfDay",
            opt.needed_moment_of_day,
            moment_ids,
            "MOMENT_TYPES",
        )
        _check_ref_list(
            issues,
            "DIALOGS",
            "DIALOG_OPTIONS",
            pos,
            "ActionsTriggered",
            opt.actions_triggered,
            action_ids,
            "ACTIONS",
        )
        _check_ref(
            issues,
            "DIALOGS",
            "DIALOG_OPTIONS",
            pos,
            "DialogTriggered",
            opt.dialog_triggered,
            dialog_ids,
            "DIALOGS",
        )
        _check_ref_list(
            issues,
            "DIALOGS",
            "DIALOG_OPTIONS",
            pos,
            "Phrases",
            opt.phrase_ids,
            phrase_ids,
            "PHRASES",
        )

    for pos, decision in enumerate(db.decisions):
        _check_ref_list(
            issues,
            "DECISIONS",
            "DECISIONS",
            pos,
            "OPTIONS",
            decision.option_ids,
            decision_option_ids,
            "DECISION_OPTIONS",
        )

    for pos, dec_opt in enumerate(db.decision_options):
        _check_ref(
            issues,
            "DECISIONS",
            "DECISION_OPTIONS",
            pos,
            "Phrase",
            dec_opt.phrase_id,
            phrase_ids,
            "PHRASES",
        )
        _check_ref_list(
            issues,
            "DECISIONS",
            "DECISION_OPTIONS",
            pos,
            "ActionsTriggered",
            dec_opt.actions_triggered,
            action_ids,
            "ACTIONS",
        )

    for pos, phrase in enumerate(db.phrases):
        if phrase.talker_index < 0:
            issues.append(
                ValidationIssue(
                    severity=ValidationSeverity.ERROR,
                    code="NEGATIVE_TALKER_INDEX",
                    sheet="PHRASES",
                    table="PHRASES",
                    row_index=pos,
                    column="TalkerIndex",
                    message=(
                        f"Phrase '{phrase.phrase_id}' has negative TalkerIndex="
                        f"{phrase.talker_index}."
                    ),
                )
            )
        _check_ref(issues, "PHRASES", "PHRASES", pos, "Sound", phrase.sound_id, sound_ids, "SOUNDS")
        _check_ref(
            issues,
            "PHRASES",
            "PHRASES",
            pos,
            "AnimationTriggerTalker1",
            phrase.animation_trigger_talker_1,
            animation_trigger_ids,
            "ANIMATION_TRIGGERS",
        )
        _check_ref(
            issues,
            "PHRASES",
            "PHRASES",
            pos,
            "AnimationTriggerTalker2",
            phrase.animation_trigger_talker_2,
            animation_trigger_ids,
            "ANIMATION_TRIGGERS",
        )
        _check_ref(
            issues,
            "PHRASES",
            "PHRASES",
            pos,
            "AnimationTriggerTalker3",
            phrase.animation_trigger_talker_3,
            animation_trigger_ids,
            "ANIMATION_TRIGGERS",
        )
        for col_name, text_val in (
            ("Text_English", phrase.text_english),
            ("Text_Spanish", phrase.text_spanish),
        ):
            if "," in text_val:
                issues.append(
                    ValidationIssue(
                        severity=ValidationSeverity.WARNING,
                        code="UNESCAPED_COMMA_IN_PHRASE",
                        sheet="PHRASES",
                        table="PHRASES",
                        row_index=pos,
                        column=col_name,
                        message=(
                            f"Phrase '{phrase.phrase_id}' contains raw ',' in {col_name} "
                            "(use '%' as comma escape)."
                        ),
                    )
                )

    for pos, room in enumerate(db.rooms):
        _check_ref_list(
            issues,
            "ROOMS",
            "ROOMS",
            pos,
            "BackgroundSprite",
            room.background_sprites,
            sprite_ids,
            "SPRITES",
        )
        _check_ref_list(
            issues,
            "ROOMS",
            "ROOMS",
            pos,
            "BackgroundMusic",
            room.background_music,
            sound_ids,
            "SOUNDS",
        )
        _check_ref_list(
            issues,
            "ROOMS",
            "ROOMS",
            pos,
            "NeededBackgrounds_Sprites",
            room.needed_background_sprites,
            sprite_ids,
            "SPRITES",
        )
        _check_ref_list(
            issues, "ROOMS", "ROOMS", pos, "NeededItems", room.needed_items, item_ids, "ITEMS"
        )
        _check_ref_list(
            issues,
            "ROOMS",
            "ROOMS",
            pos,
            "NeededPrefabs",
            room.needed_prefabs,
            prefab_ids,
            "PREFABS",
        )
        _check_ref_list(
            issues, "ROOMS", "ROOMS", pos, "NeededSounds", room.needed_sounds, sound_ids, "SOUNDS"
        )
        _check_ref_list(
            issues,
            "ROOMS",
            "ROOMS",
            pos,
            "BackgroundActionConditions (6s)",
            room.background_action_conditions_6s,
            unchain_ids,
            "UNCHAIN_CONDITIONS",
        )
        _check_ref_list(
            issues,
            "ROOMS",
            "ROOMS",
            pos,
            "OnEntryConditions",
            room.on_entry_conditions,
            unchain_ids,
            "UNCHAIN_CONDITIONS",
        )
        _check_ref_list(
            issues,
            "ROOMS",
            "ROOMS",
            pos,
            "OnExitConditions",
            room.on_exit_conditions,
            unchain_ids,
            "UNCHAIN_CONDITIONS",
        )

    for pos, parent in enumerate(db.memento_parents):
        _check_ref(
            issues, "EVENTS", "MEMENTO_PARENTS", pos, "Name", parent.name_id, name_ids, "NAMES"
        )
        _check_ref(
            issues,
            "EVENTS",
            "MEMENTO_PARENTS",
            pos,
            "Sprite",
            parent.sprite_id,
            sprite_ids,
            "SPRITES",
        )
        _check_ref(
            issues,
            "EVENTS",
            "MEMENTO_PARENTS",
            pos,
            "AssocItem",
            parent.assoc_item_id,
            item_ids,
            "ITEMS",
        )
        _check_ref(
            issues,
            "EVENTS",
            "MEMENTO_PARENTS",
            pos,
            "AssocChar",
            parent.assoc_char_id,
            character_ids,
            "CHARACTER_TYPES",
        )

    for pos, memento in enumerate(db.mementos):
        _check_ref(
            issues,
            "EVENTS",
            "MEMENTOS",
            pos,
            "Parent",
            memento.parent_id,
            memento_parent_ids,
            "MEMENTO_PARENTS",
        )
        _check_ref(
            issues, "EVENTS", "MEMENTOS", pos, "Phrase", memento.phrase_id, phrase_ids, "PHRASES"
        )

    return ValidationReport(issues=issues)
