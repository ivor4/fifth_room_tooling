"""Mutable domain models representing all Fifth Room game data tables."""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from fifth_room_tooling.domain.types import DEFAULT_MODULE_NAMES, EventRef, NullableBool


class _HasIndex(Protocol):
    index: int


@dataclass
class CatalogEntry:
    """Entry in one of the enum/catalog tables defined in the TYPES sheet."""

    index: int
    entry_id: str
    comment: str = ""


@dataclass
class VarMapEntry:
    """Row in the VARMAP sheet defining a shared runtime variable and module permissions."""

    index: int
    enum_id: str
    var_type: str
    safe: int
    array_size: int
    default_value: str
    save: bool
    module_access: dict[str, str] = field(default_factory=dict)


@dataclass
class ServiceEntry:
    """Row in the SERVICES sheet defining a module service delegate and callers."""

    index: int
    service_id: str
    special_delegate: str
    service_route: str
    description: str
    module_access: dict[str, str] = field(default_factory=dict)


@dataclass
class Item:
    """Row in the ITEMS sheet."""

    index: int
    item_id: str
    name_id: str
    family_type: str
    sprite_ids: list[str]
    default_sprite_id: str
    pickable: bool
    idea: bool
    ext_usable: bool
    sprite_pickable_id: str
    prefab_id: str
    is_prefab_detail: bool
    action_condition_ids: list[str]


@dataclass
class ActionCondition:
    """Row in ACTION_CONDS / Table_Action_Conditions."""

    index: int
    cond_id: str
    needed_events: list[EventRef]
    needed_moment_day: str
    src_char: str
    src_item: str
    action_ok: str
    action_waypoint_tag: str
    triggered_actions: list[str]


@dataclass
class UnchainCondition:
    """Row in ACTION_CONDS / Table_Unchain_Conditions."""

    index: int
    unchain_id: str
    only_by_request: bool
    repeat: bool
    is_one_shot: bool
    ignore_if_event: EventRef
    needed_events: list[EventRef]
    needed_moment_day: str
    triggered_actions: list[str]


@dataclass
class Action:
    """Row in ACTION_CONDS / Table_Actions.

    Physical units:
        delay_ms: execution delay in milliseconds (ms).
    """

    index: int
    action_id: str
    wait_for_end: bool
    action_type: str
    target_item: str
    target_sprite: str
    target_character: str
    target_memento: str
    target_events: list[EventRef]
    target_decision: str
    target_moment_of_day: str
    target_dialogue: str
    target_dialogue_option: str
    target_phrase: str
    trigger_animation: str
    target_animation: str
    target_sound: str
    target_scene: str
    target_waypoint_tag: str
    option_bool_nullable_1: NullableBool
    option_bool_nullable_2: NullableBool
    option_int: int
    delay_ms: int
    custom_function: str
    target_card_game: str


@dataclass
class Sprite:
    """Row in the SPRITES sheet."""

    index: int
    sprite_id: str
    path: str
    atlas: str


@dataclass
class Sound:
    """Row in the SOUNDS sheet."""

    index: int
    sound_id: str
    effect: str
    path: str


@dataclass
class Dialog:
    """Row in DIALOGS / Table_Dialogs."""

    index: int
    dialog_id: str
    talker_item_ids: list[str]
    option_ids: list[str]


@dataclass
class DialogOption:
    """Row in DIALOGS / Table_Dialog_Options."""

    index: int
    option_id: str
    needed_events: list[EventRef]
    needed_moment_of_day: str
    actions_triggered: list[str]
    dialog_triggered: str
    is_randomized: bool
    phrase_ids: list[str]


@dataclass
class Decision:
    """Row in DECISIONS / Table_Decisions."""

    index: int
    decision_id: str
    option_ids: list[str]


@dataclass
class DecisionOption:
    """Row in DECISIONS / Table_Decision_Options."""

    index: int
    option_id: str
    phrase_id: str
    actions_triggered: list[str]


@dataclass
class LocalizedName:
    """Row in the NAMES sheet."""

    index: int
    name_id: str
    name_english: str
    name_spanish: str


@dataclass
class Phrase:
    """Row in the PHRASES sheet (preserves '%' comma escapes verbatim)."""

    index: int
    phrase_id: str
    talker_index: int
    sound_id: str
    animation_trigger_talker_1: str
    animation_trigger_talker_2: str
    animation_trigger_talker_3: str
    text_english: str
    text_spanish: str


@dataclass
class Room:
    """Row in the ROOMS sheet.

    Notes:
        index starts at -1 for ROOM_NONE.
        background_action_conditions_6s are unchainers polled every 6 seconds (s).
    """

    index: int
    room_id: str
    background_sprites: list[str]
    background_music: list[str]
    needed_background_sprites: list[str]
    needed_items: list[str]
    needed_prefabs: list[str]
    needed_sounds: list[str]
    background_action_conditions_6s: list[str]
    on_entry_conditions: list[str]
    on_exit_conditions: list[str]


@dataclass
class Event:
    """Row in EVENTS / Table_Events."""

    index: int
    event_id: str


@dataclass
class MementoParent:
    """Row in EVENTS / Table_Memento_Parent (children are derived from Memento.parent_id)."""

    index: int
    parent_id: str
    name_id: str
    sprite_id: str
    assoc_item_id: str
    assoc_char_id: str


@dataclass
class Memento:
    """Row in EVENTS / Table_Memento."""

    index: int
    memento_id: str
    parent_id: str
    phrase_id: str
    final: bool


@dataclass
class Prefab:
    """Row in the PREFABS sheet."""

    index: int
    detail_id: str
    prefab_addressable: str


@dataclass
class Animation:
    """Row in ANIMATIONS / Table_Animations."""

    index: int
    animation_id: str
    causes_game_anim_mode: bool


@dataclass
class CardGame:
    """Row in ANIMATIONS / Table_CardGames."""

    index: int
    card_game_id: str
    useless: bool


@dataclass
class GameDatabase:
    """Complete in-memory representation of all Fifth Room master data tables."""

    varmap: list[VarMapEntry] = field(default_factory=list)
    varmap_modules: list[str] = field(default_factory=lambda: list(DEFAULT_MODULE_NAMES))
    services: list[ServiceEntry] = field(default_factory=list)
    service_modules: list[str] = field(default_factory=lambda: list(DEFAULT_MODULE_NAMES))
    items: list[Item] = field(default_factory=list)
    action_conditions: list[ActionCondition] = field(default_factory=list)
    unchain_conditions: list[UnchainCondition] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    sprites: list[Sprite] = field(default_factory=list)
    sounds: list[Sound] = field(default_factory=list)
    dialogs: list[Dialog] = field(default_factory=list)
    dialog_options: list[DialogOption] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    decision_options: list[DecisionOption] = field(default_factory=list)
    names: list[LocalizedName] = field(default_factory=list)
    phrases: list[Phrase] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)

    # TYPES catalogs
    character_types: list[CatalogEntry] = field(default_factory=list)
    item_use_animations: list[CatalogEntry] = field(default_factory=list)
    interactions: list[CatalogEntry] = field(default_factory=list)
    action_types: list[CatalogEntry] = field(default_factory=list)
    animation_triggers: list[CatalogEntry] = field(default_factory=list)
    item_family_types: list[CatalogEntry] = field(default_factory=list)
    moment_types: list[CatalogEntry] = field(default_factory=list)
    custom_functions: list[CatalogEntry] = field(default_factory=list)

    # EVENTS & MEMENTOS
    events: list[Event] = field(default_factory=list)
    memento_parents: list[MementoParent] = field(default_factory=list)
    mementos: list[Memento] = field(default_factory=list)

    # PREFABS & ANIMATIONS
    prefabs: list[Prefab] = field(default_factory=list)
    animations: list[Animation] = field(default_factory=list)
    card_games: list[CardGame] = field(default_factory=list)

    def get_memento_children(self, parent_id: str) -> list[str]:
        """Derive ordered Memento IDs belonging to a MementoParent."""
        seen: set[str] = set()
        children: list[str] = []
        for memento in self.mementos:
            if memento.parent_id == parent_id and memento.memento_id not in seen:
                seen.add(memento.memento_id)
                children.append(memento.memento_id)
        return children

    def get_memento_children_joined(self, parent_id: str) -> str:
        """Return derived child Memento IDs joined by '|' (matching Excel convention)."""
        return "|".join(self.get_memento_children(parent_id))

    def get_event_combinations(self) -> list[str]:
        """Derive Table_EventsCombi values: all EVENT_IDs followed by '(NOT)' + EVENT_ID."""
        positive = [event.event_id for event in self.events]
        negated = [EventRef(event.event_id, negated=True).format() for event in self.events]
        return positive + negated

    def compute_varmap_derived_array_sizes(self) -> dict[str, int]:
        """Recompute formula-based VARMAP array sizes from current table counts."""
        events_words = max(16, math.ceil(max(len(self.events) - 1, 0) / 64))
        mementos_words = max(16, math.ceil(max(len(self.mementos) - 1, 0) / 64))
        parents_words = max(16, math.ceil(max(len(self.memento_parents) - 1, 0) / 64))
        pickable_items = max(512, sum(1 for item in self.items if item.pickable))
        waypoint_slots = max(len(self.character_types) - 1, 0)
        return {
            "EVENTS_OCCURRED": events_words,
            "UNLOCKED_MEMENTO": mementos_words,
            "UNWATCHED_PARENT_MEMENTO": parents_words,
            "PICKABLE_ITEM_OWNER": pickable_items,
            "PLAYER_ACTUAL_WAYPOINT": waypoint_slots,
        }

    def reindex_all(self) -> None:
        """Recalculate sequential N indices for all tables (ROOMS starts at -1)."""
        zero_based_tables: tuple[Sequence[_HasIndex], ...] = (
            self.varmap,
            self.services,
            self.items,
            self.action_conditions,
            self.unchain_conditions,
            self.actions,
            self.sprites,
            self.sounds,
            self.dialogs,
            self.dialog_options,
            self.decisions,
            self.decision_options,
            self.names,
            self.phrases,
            self.character_types,
            self.item_use_animations,
            self.interactions,
            self.action_types,
            self.animation_triggers,
            self.item_family_types,
            self.moment_types,
            self.custom_functions,
            self.events,
            self.memento_parents,
            self.mementos,
            self.prefabs,
            self.animations,
            self.card_games,
        )
        for rows in zero_based_tables:
            for idx, row in enumerate(rows):
                row.index = idx
        for idx, room in enumerate(self.rooms):
            room.index = idx - 1

    def recalculate_derived_values(self) -> None:
        """Reindex all tables and update formula-driven VARMAP array sizes."""
        self.reindex_all()
        derived_sizes = self.compute_varmap_derived_array_sizes()
        for entry in self.varmap:
            if entry.enum_id in derived_sizes:
                entry.array_size = derived_sizes[entry.enum_id]
