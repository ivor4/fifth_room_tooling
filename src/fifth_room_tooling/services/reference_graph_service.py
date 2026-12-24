"""Reverse reference search and incremental relationship graph traversal (UI-independent)."""

from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import EventRef
from fifth_room_tooling.services.reference_service import (
    COLUMN_REFERENCE_RULES,
    find_row_index_by_id,
    get_table_ids,
)

_SENTINEL_SUFFIXES: tuple[str, ...] = ("_NONE", "_LAST", "_ZERO", "_ANY")

# Tables permanently excluded from the 2D Reference Map (still supported in Find All References)
GRAPH_EXCLUDED_TABLES: frozenset[str] = frozenset(
    {
        "ITEM_FAMILY_TYPES",
        "ACTION_TYPES",
        "INTERACTIONS",
        "MOMENT_TYPES",
        "ANIMATION_TRIGGERS",
    }
)

# Tables disabled by default in the 2D Reference Map (user can toggle them on/off from the legend)
DEFAULT_DISABLED_GRAPH_TABLES: frozenset[str] = frozenset(
    {
        "SOUNDS",
        "SPRITES",
        "CHARACTER_TYPES",
        "NAMES",
        "PHRASES",
    }
)


@dataclass(frozen=True)
class EntityKey:
    """Canonical unique identity of a game element across all tables."""

    table_key: str
    entity_id: str

    def format_label(self) -> str:
        """Return a concise 'TABLE: ID' label."""
        return f"{self.table_key}: {self.entity_id}"


@dataclass(frozen=True)
class ReferenceUsage:
    """One concrete reference from a source row/column to a target entity."""

    source_table: str
    source_row_index: int
    source_id: str
    column_header: str
    target_table: str
    target_id: str
    raw_token: str

    @property
    def source_key(self) -> EntityKey:
        """Return the canonical EntityKey of the referencing element."""
        return EntityKey(self.source_table, self.source_id)

    @property
    def target_key(self) -> EntityKey:
        """Return the canonical EntityKey of the referenced element."""
        return EntityKey(self.target_table, self.target_id)


@dataclass(frozen=True)
class GraphEdge:
    """Aggregated directed reference edge between two unique EntityKeys."""

    source: EntityKey
    target: EntityKey
    columns: tuple[str, ...]

    @property
    def label(self) -> str:
        """Return a compact comma-joined column label for visual display."""
        return ", ".join(self.columns)


@dataclass(frozen=True)
class ExpansionDelta:
    """Nodes and edges newly added by an incremental or full graph expansion."""

    added_nodes: tuple[EntityKey, ...]
    added_edges: tuple[GraphEdge, ...]


@dataclass(frozen=True)
class _ReferenceFieldSpec:
    source_table: str
    table_attr: str
    id_attr: str
    column_header: str
    field_attr: str
    target_table: str
    is_list: bool = False
    is_event_ref: bool = False
    include_in_graph: bool = True


def canonical_table_key(table_key: str) -> str:
    """Normalize derived table keys (e.g. EVENT_COMBIS -> EVENTS)."""
    if table_key == "EVENT_COMBIS":
        return "EVENTS"
    return table_key


def normalize_entity_key(table_key: str, raw_id: str) -> EntityKey:
    """Normalize a (table_key, raw_id) pair to its canonical EntityKey."""
    canonical_table = canonical_table_key(table_key)
    cleaned = raw_id.strip()
    if canonical_table == "EVENTS" and cleaned:
        cleaned = EventRef.parse(cleaned).event_id
    return EntityKey(table_key=canonical_table, entity_id=cleaned)


def is_sentinel_id(entity_id: str) -> bool:
    """Return True for placeholder/null sentinel IDs (e.g. ITEM_NONE, SPRITE_LAST, MOMENT_ANY)."""
    upper = entity_id.strip().upper()
    if not upper:
        return True
    return any(upper.endswith(suffix) for suffix in _SENTINEL_SUFFIXES)


# Complete declarative mapping of every editable FK column in GameDatabase.
# Derived read-only MEMENTO_PARENTS.Children is intentionally omitted because its
# canonical relationship is already represented by MEMENTOS.Parent -> MEMENTO_PARENTS.
_REFERENCE_FIELD_SPECS: tuple[_ReferenceFieldSpec, ...] = (
    # ITEMS
    _ReferenceFieldSpec("ITEMS", "items", "item_id", "Name", "name_id", "NAMES"),
    _ReferenceFieldSpec(
        "ITEMS",
        "items",
        "item_id",
        "FamilyType",
        "family_type",
        "ITEM_FAMILY_TYPES",
        include_in_graph=False,
    ),
    _ReferenceFieldSpec(
        "ITEMS", "items", "item_id", "Sprites", "sprite_ids", "SPRITES", is_list=True
    ),
    _ReferenceFieldSpec(
        "ITEMS", "items", "item_id", "DefaultSprite", "default_sprite_id", "SPRITES"
    ),
    _ReferenceFieldSpec(
        "ITEMS", "items", "item_id", "SpritePickable", "sprite_pickable_id", "SPRITES"
    ),
    _ReferenceFieldSpec("ITEMS", "items", "item_id", "PrefabID", "prefab_id", "PREFABS"),
    _ReferenceFieldSpec(
        "ITEMS",
        "items",
        "item_id",
        "ActionConditions",
        "action_condition_ids",
        "ACTION_CONDITIONS",
        is_list=True,
    ),
    # ROOMS
    _ReferenceFieldSpec(
        "ROOMS",
        "rooms",
        "room_id",
        "BackgroundSprite",
        "background_sprites",
        "SPRITES",
        is_list=True,
    ),
    _ReferenceFieldSpec(
        "ROOMS",
        "rooms",
        "room_id",
        "BackgroundMusic",
        "background_music",
        "SOUNDS",
        is_list=True,
    ),
    _ReferenceFieldSpec(
        "ROOMS",
        "rooms",
        "room_id",
        "NeededBackgrounds_Sprites",
        "needed_background_sprites",
        "SPRITES",
        is_list=True,
    ),
    _ReferenceFieldSpec(
        "ROOMS", "rooms", "room_id", "NeededItems", "needed_items", "ITEMS", is_list=True
    ),
    _ReferenceFieldSpec(
        "ROOMS", "rooms", "room_id", "NeededPrefabs", "needed_prefabs", "PREFABS", is_list=True
    ),
    _ReferenceFieldSpec(
        "ROOMS", "rooms", "room_id", "NeededSounds", "needed_sounds", "SOUNDS", is_list=True
    ),
    _ReferenceFieldSpec(
        "ROOMS",
        "rooms",
        "room_id",
        "BackgroundActionConditions (6s)",
        "background_action_conditions_6s",
        "UNCHAIN_CONDITIONS",
        is_list=True,
    ),
    _ReferenceFieldSpec(
        "ROOMS",
        "rooms",
        "room_id",
        "OnEntryConditions",
        "on_entry_conditions",
        "UNCHAIN_CONDITIONS",
        is_list=True,
    ),
    _ReferenceFieldSpec(
        "ROOMS",
        "rooms",
        "room_id",
        "OnExitConditions",
        "on_exit_conditions",
        "UNCHAIN_CONDITIONS",
        is_list=True,
    ),
    # ACTION_CONDITIONS
    _ReferenceFieldSpec(
        "ACTION_CONDITIONS",
        "action_conditions",
        "cond_id",
        "NeededEvents",
        "needed_events",
        "EVENTS",
        is_list=True,
        is_event_ref=True,
    ),
    _ReferenceFieldSpec(
        "ACTION_CONDITIONS",
        "action_conditions",
        "cond_id",
        "NeededMomentDay",
        "needed_moment_day",
        "MOMENT_TYPES",
    ),
    _ReferenceFieldSpec(
        "ACTION_CONDITIONS",
        "action_conditions",
        "cond_id",
        "srcChar",
        "src_char",
        "CHARACTER_TYPES",
    ),
    _ReferenceFieldSpec(
        "ACTION_CONDITIONS", "action_conditions", "cond_id", "srcItem", "src_item", "ITEMS"
    ),
    _ReferenceFieldSpec(
        "ACTION_CONDITIONS",
        "action_conditions",
        "cond_id",
        "Action_OK",
        "action_ok",
        "INTERACTIONS",
    ),
    _ReferenceFieldSpec(
        "ACTION_CONDITIONS",
        "action_conditions",
        "cond_id",
        "TriggeredActions",
        "triggered_actions",
        "ACTIONS",
        is_list=True,
    ),
    # UNCHAIN_CONDITIONS
    _ReferenceFieldSpec(
        "UNCHAIN_CONDITIONS",
        "unchain_conditions",
        "unchain_id",
        "IgnoreIfEvent",
        "ignore_if_event",
        "EVENTS",
        is_list=False,
        is_event_ref=True,
    ),
    _ReferenceFieldSpec(
        "UNCHAIN_CONDITIONS",
        "unchain_conditions",
        "unchain_id",
        "NeededEvents",
        "needed_events",
        "EVENTS",
        is_list=True,
        is_event_ref=True,
    ),
    _ReferenceFieldSpec(
        "UNCHAIN_CONDITIONS",
        "unchain_conditions",
        "unchain_id",
        "NeededMomentDay",
        "needed_moment_day",
        "MOMENT_TYPES",
    ),
    _ReferenceFieldSpec(
        "UNCHAIN_CONDITIONS",
        "unchain_conditions",
        "unchain_id",
        "TriggeredActions",
        "triggered_actions",
        "ACTIONS",
        is_list=True,
    ),
    # ACTIONS
    _ReferenceFieldSpec("ACTIONS", "actions", "action_id", "Type", "action_type", "ACTION_TYPES"),
    _ReferenceFieldSpec("ACTIONS", "actions", "action_id", "TargetItem", "target_item", "ITEMS"),
    _ReferenceFieldSpec(
        "ACTIONS", "actions", "action_id", "TargetSprite", "target_sprite", "SPRITES"
    ),
    _ReferenceFieldSpec(
        "ACTIONS",
        "actions",
        "action_id",
        "TargetCharacter",
        "target_character",
        "CHARACTER_TYPES",
    ),
    _ReferenceFieldSpec(
        "ACTIONS", "actions", "action_id", "TargetMemento", "target_memento", "MEMENTOS"
    ),
    _ReferenceFieldSpec(
        "ACTIONS",
        "actions",
        "action_id",
        "TargetEvents",
        "target_events",
        "EVENTS",
        is_list=True,
        is_event_ref=True,
    ),
    _ReferenceFieldSpec(
        "ACTIONS", "actions", "action_id", "TargetDecision", "target_decision", "DECISIONS"
    ),
    _ReferenceFieldSpec(
        "ACTIONS",
        "actions",
        "action_id",
        "TargetMomentOfDay",
        "target_moment_of_day",
        "MOMENT_TYPES",
    ),
    _ReferenceFieldSpec(
        "ACTIONS", "actions", "action_id", "TargetDialogue", "target_dialogue", "DIALOGS"
    ),
    _ReferenceFieldSpec(
        "ACTIONS",
        "actions",
        "action_id",
        "TargetDialogueOption",
        "target_dialogue_option",
        "DIALOG_OPTIONS",
    ),
    _ReferenceFieldSpec(
        "ACTIONS", "actions", "action_id", "TargetPhrase", "target_phrase", "PHRASES"
    ),
    _ReferenceFieldSpec(
        "ACTIONS",
        "actions",
        "action_id",
        "TriggerAnimation",
        "trigger_animation",
        "ANIMATION_TRIGGERS",
    ),
    _ReferenceFieldSpec(
        "ACTIONS",
        "actions",
        "action_id",
        "TargetAnimation",
        "target_animation",
        "ANIMATIONS",
    ),
    _ReferenceFieldSpec("ACTIONS", "actions", "action_id", "TargetSound", "target_sound", "SOUNDS"),
    _ReferenceFieldSpec("ACTIONS", "actions", "action_id", "TargetScene", "target_scene", "ROOMS"),
    _ReferenceFieldSpec(
        "ACTIONS",
        "actions",
        "action_id",
        "CustomFunction",
        "custom_function",
        "CUSTOM_FUNCTIONS",
    ),
    _ReferenceFieldSpec(
        "ACTIONS",
        "actions",
        "action_id",
        "TargetCardGame",
        "target_card_game",
        "CARD_GAMES",
    ),
    # DIALOGS
    _ReferenceFieldSpec(
        "DIALOGS", "dialogs", "dialog_id", "Talkers", "talker_item_ids", "ITEMS", is_list=True
    ),
    _ReferenceFieldSpec(
        "DIALOGS",
        "dialogs",
        "dialog_id",
        "Options",
        "option_ids",
        "DIALOG_OPTIONS",
        is_list=True,
    ),
    # DIALOG_OPTIONS
    _ReferenceFieldSpec(
        "DIALOG_OPTIONS",
        "dialog_options",
        "option_id",
        "NeededEvents",
        "needed_events",
        "EVENTS",
        is_list=True,
        is_event_ref=True,
    ),
    _ReferenceFieldSpec(
        "DIALOG_OPTIONS",
        "dialog_options",
        "option_id",
        "NeededMomentOfDay",
        "needed_moment_of_day",
        "MOMENT_TYPES",
    ),
    _ReferenceFieldSpec(
        "DIALOG_OPTIONS",
        "dialog_options",
        "option_id",
        "ActionsTriggered",
        "actions_triggered",
        "ACTIONS",
        is_list=True,
    ),
    _ReferenceFieldSpec(
        "DIALOG_OPTIONS",
        "dialog_options",
        "option_id",
        "DialogTriggered",
        "dialog_triggered",
        "DIALOGS",
    ),
    _ReferenceFieldSpec(
        "DIALOG_OPTIONS",
        "dialog_options",
        "option_id",
        "Phrases",
        "phrase_ids",
        "PHRASES",
        is_list=True,
    ),
    # DECISIONS
    _ReferenceFieldSpec(
        "DECISIONS",
        "decisions",
        "decision_id",
        "OPTIONS",
        "option_ids",
        "DECISION_OPTIONS",
        is_list=True,
    ),
    # DECISION_OPTIONS
    _ReferenceFieldSpec(
        "DECISION_OPTIONS",
        "decision_options",
        "option_id",
        "Phrase",
        "phrase_id",
        "PHRASES",
    ),
    _ReferenceFieldSpec(
        "DECISION_OPTIONS",
        "decision_options",
        "option_id",
        "ActionsTriggered",
        "actions_triggered",
        "ACTIONS",
        is_list=True,
    ),
    # PHRASES
    _ReferenceFieldSpec("PHRASES", "phrases", "phrase_id", "Sound", "sound_id", "SOUNDS"),
    _ReferenceFieldSpec(
        "PHRASES",
        "phrases",
        "phrase_id",
        "AnimationTriggerTalker1",
        "animation_trigger_talker_1",
        "ANIMATION_TRIGGERS",
    ),
    _ReferenceFieldSpec(
        "PHRASES",
        "phrases",
        "phrase_id",
        "AnimationTriggerTalker2",
        "animation_trigger_talker_2",
        "ANIMATION_TRIGGERS",
    ),
    _ReferenceFieldSpec(
        "PHRASES",
        "phrases",
        "phrase_id",
        "AnimationTriggerTalker3",
        "animation_trigger_talker_3",
        "ANIMATION_TRIGGERS",
    ),
    # MEMENTO_PARENTS
    _ReferenceFieldSpec(
        "MEMENTO_PARENTS", "memento_parents", "parent_id", "Name", "name_id", "NAMES"
    ),
    _ReferenceFieldSpec(
        "MEMENTO_PARENTS", "memento_parents", "parent_id", "Sprite", "sprite_id", "SPRITES"
    ),
    _ReferenceFieldSpec(
        "MEMENTO_PARENTS", "memento_parents", "parent_id", "AssocItem", "assoc_item_id", "ITEMS"
    ),
    _ReferenceFieldSpec(
        "MEMENTO_PARENTS",
        "memento_parents",
        "parent_id",
        "AssocChar",
        "assoc_char_id",
        "CHARACTER_TYPES",
    ),
    # MEMENTOS
    _ReferenceFieldSpec(
        "MEMENTOS", "mementos", "memento_id", "Parent", "parent_id", "MEMENTO_PARENTS"
    ),
    _ReferenceFieldSpec("MEMENTOS", "mementos", "memento_id", "Phrase", "phrase_id", "PHRASES"),
)


def _group_specs_by_target() -> dict[str, tuple[_ReferenceFieldSpec, ...]]:
    grouped: dict[str, list[_ReferenceFieldSpec]] = {}
    for spec in _REFERENCE_FIELD_SPECS:
        grouped.setdefault(spec.target_table, []).append(spec)
    return {k: tuple(v) for k, v in grouped.items()}


def _group_specs_by_source() -> dict[str, tuple[_ReferenceFieldSpec, ...]]:
    grouped: dict[str, list[_ReferenceFieldSpec]] = {}
    for spec in _REFERENCE_FIELD_SPECS:
        grouped.setdefault(spec.source_table, []).append(spec)
    return {k: tuple(v) for k, v in grouped.items()}


_SPECS_BY_TARGET: dict[str, tuple[_ReferenceFieldSpec, ...]] = _group_specs_by_target()
_SPECS_BY_SOURCE: dict[str, tuple[_ReferenceFieldSpec, ...]] = _group_specs_by_source()

REFERENCABLE_TABLES: frozenset[str] = frozenset(
    {spec.source_table for spec in _REFERENCE_FIELD_SPECS}
    | {spec.target_table for spec in _REFERENCE_FIELD_SPECS}
    | {
        canonical_table_key(rule.target_table)
        for rule in COLUMN_REFERENCE_RULES.values()
        if rule.target_table is not None
    }
)


def is_referencable_table(table_key: str) -> bool:
    """Return True if rows of `table_key` participate in cross-table references."""
    return canonical_table_key(table_key) in REFERENCABLE_TABLES


def _extract_field_tokens(row: Any, spec: _ReferenceFieldSpec) -> list[tuple[str, str]]:
    """Return `(canonical_target_id, raw_token)` pairs for one field on `row`."""
    raw = getattr(row, spec.field_attr)
    if spec.is_list:
        results: list[tuple[str, str]] = []
        if spec.is_event_ref:
            for ref in raw:
                if isinstance(ref, EventRef):
                    eid = ref.event_id.strip()
                    if eid:
                        results.append((eid, ref.format()))
                else:
                    tok = str(ref).strip()
                    if tok:
                        results.append((EventRef.parse(tok).event_id, tok))
        else:
            for item in raw:
                tok = str(item).strip()
                if tok:
                    results.append((tok, tok))
        return results

    if spec.is_event_ref:
        if isinstance(raw, EventRef):
            eid = raw.event_id.strip()
            return [(eid, raw.format())] if eid else []
        tok = str(raw).strip()
        return [(EventRef.parse(tok).event_id, tok)] if tok else []

    tok = str(raw).strip()
    return [(tok, tok)] if tok else []


def find_references_to(
    db: GameDatabase,
    target_table: str,
    target_id: str,
) -> list[ReferenceUsage]:
    """Find every row/column across `db` referencing `(target_table, target_id)`."""
    target = normalize_entity_key(target_table, target_id)
    if not target.entity_id:
        return []

    specs = _SPECS_BY_TARGET.get(target.table_key, ())
    if not specs:
        return []

    # Group specs by source table so each source table is scanned once
    specs_by_src: dict[str, list[_ReferenceFieldSpec]] = {}
    for spec in specs:
        specs_by_src.setdefault(spec.source_table, []).append(spec)

    usages: list[ReferenceUsage] = []
    for src_specs in specs_by_src.values():
        first = src_specs[0]
        rows: Sequence[Any] = getattr(db, first.table_attr)
        for row_idx, row in enumerate(rows):
            src_id = str(getattr(row, first.id_attr, "")).strip()
            for spec in src_specs:
                for canonical_id, raw_token in _extract_field_tokens(row, spec):
                    if canonical_id == target.entity_id:
                        usages.append(
                            ReferenceUsage(
                                source_table=spec.source_table,
                                source_row_index=row_idx,
                                source_id=src_id,
                                column_header=spec.column_header,
                                target_table=target.table_key,
                                target_id=target.entity_id,
                                raw_token=raw_token,
                            )
                        )
    return usages


def find_outgoing_references(
    db: GameDatabase,
    source_table: str,
    source_id: str,
) -> list[ReferenceUsage]:
    """Return all outgoing FK references declared on row `(source_table, source_id)`."""
    source = normalize_entity_key(source_table, source_id)
    specs = _SPECS_BY_SOURCE.get(source.table_key, ())
    if not specs or not source.entity_id:
        return []

    row_idx = find_row_index_by_id(db, source.table_key, source.entity_id)
    if row_idx is None:
        return []

    rows: Sequence[Any] = getattr(db, specs[0].table_attr)
    row = rows[row_idx]
    usages: list[ReferenceUsage] = []
    for spec in specs:
        for canonical_id, raw_token in _extract_field_tokens(row, spec):
            usages.append(
                ReferenceUsage(
                    source_table=spec.source_table,
                    source_row_index=row_idx,
                    source_id=source.entity_id,
                    column_header=spec.column_header,
                    target_table=spec.target_table,
                    target_id=canonical_id,
                    raw_token=raw_token,
                )
            )
    return usages


class ReferenceGraphIndex:
    """Precomputed full-database directed reference index for fast graph traversal."""

    def __init__(self, db: GameDatabase) -> None:
        self._incoming: dict[EntityKey, list[GraphEdge]] = {}
        self._outgoing: dict[EntityKey, list[GraphEdge]] = {}
        self._existing_nodes: set[EntityKey] = set()
        self._edge_map: dict[tuple[EntityKey, EntityKey], GraphEdge] = {}
        self._build(db)

    def _build(self, db: GameDatabase) -> None:
        for table_key in REFERENCABLE_TABLES:
            for entity_id in get_table_ids(db, table_key):
                self._existing_nodes.add(EntityKey(table_key, entity_id))

        # Aggregate duplicate (source, target) pairs across multiple columns cleanly
        pair_columns: dict[tuple[EntityKey, EntityKey], list[str]] = {}
        for source_table, specs in _SPECS_BY_SOURCE.items():
            first = specs[0]
            rows: Sequence[Any] = getattr(db, first.table_attr)
            for row in rows:
                src_id = str(getattr(row, first.id_attr, "")).strip()
                if not src_id:
                    continue
                src_key = EntityKey(source_table, src_id)
                for spec in specs:
                    if (
                        not spec.include_in_graph
                        or spec.target_table in GRAPH_EXCLUDED_TABLES
                        or spec.source_table in GRAPH_EXCLUDED_TABLES
                    ):
                        continue
                    for target_id, _raw_token in _extract_field_tokens(row, spec):
                        if not target_id:
                            continue
                        tgt_key = EntityKey(spec.target_table, target_id)
                        if tgt_key == src_key:
                            continue
                        cols = pair_columns.setdefault((src_key, tgt_key), [])
                        if spec.column_header not in cols:
                            cols.append(spec.column_header)

        for (src_key, tgt_key), cols in pair_columns.items():
            edge = GraphEdge(source=src_key, target=tgt_key, columns=tuple(cols))
            self._edge_map[(src_key, tgt_key)] = edge
            self._outgoing.setdefault(src_key, []).append(edge)
            self._incoming.setdefault(tgt_key, []).append(edge)

    def node_exists(self, key: EntityKey) -> bool:
        """Return True when `key` corresponds to an existing row in the database."""
        return key in self._existing_nodes

    def incoming_edges(self, key: EntityKey) -> tuple[GraphEdge, ...]:
        """Return directed edges where `key` is the target (others referencing `key`)."""
        return tuple(self._incoming.get(key, ()))

    def outgoing_edges(self, key: EntityKey) -> tuple[GraphEdge, ...]:
        """Return directed edges where `key` is the source (`key` referencing others)."""
        return tuple(self._outgoing.get(key, ()))

    def incident_edges(
        self,
        key: EntityKey,
        *,
        include_sentinels: bool = False,
        allowed_sentinels: frozenset[EntityKey] = frozenset(),
        disabled_tables: frozenset[str] = frozenset(),
    ) -> list[GraphEdge]:
        """Return incoming/outgoing edges touching `key`, respecting sentinel & table filters."""
        edges: list[GraphEdge] = []
        for edge in (*self._incoming.get(key, ()), *self._outgoing.get(key, ())):
            other = edge.source if edge.target == key else edge.target
            if other not in allowed_sentinels:
                if other.table_key in disabled_tables:
                    continue
                if not include_sentinels and is_sentinel_id(other.entity_id):
                    continue
            edges.append(edge)
        return edges

    def neighbors(
        self,
        key: EntityKey,
        *,
        include_sentinels: bool = False,
        allowed_sentinels: frozenset[EntityKey] = frozenset(),
        disabled_tables: frozenset[str] = frozenset(),
    ) -> list[EntityKey]:
        """Return deduplicated neighbor EntityKeys (both incoming and outgoing)."""
        seen: set[EntityKey] = set()
        result: list[EntityKey] = []
        for edge in self.incident_edges(
            key,
            include_sentinels=include_sentinels,
            allowed_sentinels=allowed_sentinels,
            disabled_tables=disabled_tables,
        ):
            other = edge.source if edge.target == key else edge.target
            if other not in seen:
                seen.add(other)
                result.append(other)
        return result


class ReferenceGraphSession:
    """Stateful on-demand graph expansion session guaranteeing unique nodes.

    Starts by loading degrees 0..`initial_depth` (default: 0, 1, 2) around `root`,
    then allows expanding individual nodes on demand or loading the entire connected
    component at once (`expand_all`). Table types in `disabled_tables` can be toggled
    dynamically (defaulting to `DEFAULT_DISABLED_GRAPH_TABLES`).
    """

    def __init__(
        self,
        index: ReferenceGraphIndex,
        root: EntityKey,
        *,
        initial_depth: int = 2,
        include_sentinels: bool = False,
        disabled_tables: Iterable[str] | None = None,
    ) -> None:
        self._index = index
        self._root = normalize_entity_key(root.table_key, root.entity_id)
        self._initial_depth = initial_depth
        self._include_sentinels = include_sentinels
        self._disabled_tables: set[str] = (
            set(DEFAULT_DISABLED_GRAPH_TABLES)
            if disabled_tables is None
            else {canonical_table_key(t) for t in disabled_tables}
        )
        self._loaded_degrees: dict[EntityKey, int] = {}
        self._loaded_parents: dict[EntityKey, EntityKey | None] = {}
        self._loaded_edges: dict[tuple[EntityKey, EntityKey], GraphEdge] = {}
        self._expanded_anchors: list[tuple[EntityKey, int]] = []
        self._all_loaded_mode: bool = False
        self._cached_component_size: int | None = None
        self._cached_available_tables: frozenset[str] | None = None
        self.reset(initial_depth=initial_depth)

    @property
    def index(self) -> ReferenceGraphIndex:
        """Return the underlying ReferenceGraphIndex."""
        return self._index

    @property
    def root(self) -> EntityKey:
        """Return the canonical starting element."""
        return self._root

    @property
    def include_sentinels(self) -> bool:
        """Return True if *_NONE / *_LAST / *_ZERO / *_ANY sentinels are included."""
        return self._include_sentinels

    @property
    def disabled_tables(self) -> frozenset[str]:
        """Return the currently disabled table keys in this graph session."""
        return frozenset(self._disabled_tables)

    def is_table_enabled(self, table_key: str) -> bool:
        """Return True if `table_key` is currently enabled in this graph session."""
        return canonical_table_key(table_key) not in self._disabled_tables

    def set_table_enabled(self, table_key: str, enabled: bool) -> None:
        """Enable or disable a table type and rebuild the active graph view consistently."""
        canonical = canonical_table_key(table_key)
        if canonical in GRAPH_EXCLUDED_TABLES:
            return
        if enabled:
            self._disabled_tables.discard(canonical)
        else:
            self._disabled_tables.add(canonical)
        self._cached_component_size = None
        self._rebuild_preserving_expansion()

    def toggle_table(self, table_key: str) -> bool:
        """Toggle visibility of `table_key` in the graph and return its new enabled state."""
        new_state = not self.is_table_enabled(table_key)
        self.set_table_enabled(table_key, new_state)
        return new_state

    def available_component_tables(self) -> frozenset[str]:
        """Return all table keys reachable in `root`'s unfiltered component (for the legend)."""
        if self._cached_available_tables is not None:
            return self._cached_available_tables
        visited: set[EntityKey] = {self._root}
        queue: deque[EntityKey] = deque([self._root])
        allowed = self._allowed_sentinels()
        tables: set[str] = {self._root.table_key}
        while queue:
            current = queue.popleft()
            for nbr in self._index.neighbors(
                current,
                include_sentinels=self._include_sentinels,
                allowed_sentinels=allowed,
                disabled_tables=frozenset(),
            ):
                if nbr not in visited:
                    visited.add(nbr)
                    tables.add(nbr.table_key)
                    queue.append(nbr)
        self._cached_available_tables = frozenset(tables)
        return self._cached_available_tables

    @property
    def loaded_nodes(self) -> tuple[EntityKey, ...]:
        """Return all currently loaded unique EntityKeys in insertion order."""
        return tuple(self._loaded_degrees.keys())

    @property
    def loaded_edges(self) -> tuple[GraphEdge, ...]:
        """Return all currently loaded directed edges between loaded nodes."""
        return tuple(self._loaded_edges.values())

    def degree_of(self, key: EntityKey) -> int | None:
        """Return the loaded BFS degree from root for `key`, or None if not loaded."""
        return self._loaded_degrees.get(key)

    def parent_of(self, key: EntityKey) -> EntityKey | None:
        """Return the discovery parent of `key`, or None for root / unloaded nodes."""
        return self._loaded_parents.get(key)

    def max_loaded_degree(self) -> int:
        """Return the highest BFS degree currently loaded in this session."""
        if not self._loaded_degrees:
            return 0
        return max(self._loaded_degrees.values())

    def set_include_sentinels(
        self,
        include_sentinels: bool,
        *,
        initial_depth: int = 2,
    ) -> None:
        """Update sentinel filtering and rebuild the initial degree 0..`initial_depth` graph."""
        self._include_sentinels = include_sentinels
        self._cached_component_size = None
        self._cached_available_tables = None
        self.reset(initial_depth=initial_depth)

    def reset(self, *, initial_depth: int = 2) -> ExpansionDelta:
        """Reset to `root` and load elements up to `initial_depth` degrees."""
        self._initial_depth = initial_depth
        self._expanded_anchors.clear()
        self._all_loaded_mode = False
        return self._reset_loaded_state(initial_depth=initial_depth)

    def _reset_loaded_state(self, *, initial_depth: int) -> ExpansionDelta:
        self._loaded_degrees.clear()
        self._loaded_parents.clear()
        self._loaded_edges.clear()
        self._loaded_degrees[self._root] = 0
        self._loaded_parents[self._root] = None
        added_nodes: list[EntityKey] = [self._root]
        added_edges: list[GraphEdge] = []
        if initial_depth > 0:
            delta = self._expand_from_frontier([self._root], max_steps=initial_depth)
            added_nodes.extend(delta.added_nodes)
            added_edges.extend(delta.added_edges)
        return ExpansionDelta(
            added_nodes=tuple(added_nodes),
            added_edges=tuple(added_edges),
        )

    def _rebuild_preserving_expansion(self) -> None:
        self._reset_loaded_state(initial_depth=self._initial_depth)
        if self._all_loaded_mode:
            self._expand_from_frontier(list(self._loaded_degrees.keys()), max_steps=None)
            return
        for anchor_key, depth in self._expanded_anchors:
            if anchor_key in self._loaded_degrees:
                self._expand_from_frontier([anchor_key], max_steps=depth)

    def _allowed_sentinels(self) -> frozenset[EntityKey]:
        return frozenset({self._root})

    def unloaded_neighbor_count(self, key: EntityKey) -> int:
        """Return how many direct neighbors of `key` are not yet loaded in the map."""
        if key not in self._loaded_degrees:
            return 0
        neighbors = self._index.neighbors(
            key,
            include_sentinels=self._include_sentinels,
            allowed_sentinels=self._allowed_sentinels(),
            disabled_tables=frozenset(self._disabled_tables),
        )
        return sum(1 for nbr in neighbors if nbr not in self._loaded_degrees)

    def has_unloaded_neighbors(self, key: EntityKey) -> bool:
        """Return True if clicking `key` can load additional elements."""
        return self.unloaded_neighbor_count(key) > 0

    def total_component_node_count(self) -> int:
        """Return total unique nodes reachable in the active filtered component of `root`."""
        if self._cached_component_size is not None:
            return self._cached_component_size
        visited: set[EntityKey] = {self._root}
        queue: deque[EntityKey] = deque([self._root])
        allowed = self._allowed_sentinels()
        disabled = frozenset(self._disabled_tables)
        while queue:
            current = queue.popleft()
            for nbr in self._index.neighbors(
                current,
                include_sentinels=self._include_sentinels,
                allowed_sentinels=allowed,
                disabled_tables=disabled,
            ):
                if nbr not in visited:
                    visited.add(nbr)
                    queue.append(nbr)
        self._cached_component_size = len(visited)
        return self._cached_component_size

    def is_fully_loaded(self) -> bool:
        """Return True when every node in `root`'s active connected component is loaded."""
        return len(self._loaded_degrees) >= self.total_component_node_count()

    def expand_node(self, key: EntityKey, *, depth: int = 1) -> ExpansionDelta:
        """Load `depth` additional degree(s) of neighbors starting from `key`."""
        if key not in self._loaded_degrees or depth <= 0:
            return ExpansionDelta(added_nodes=(), added_edges=())
        self._expanded_anchors.append((key, depth))
        return self._expand_from_frontier([key], max_steps=depth)

    def expand_all(self) -> ExpansionDelta:
        """Load all remaining degrees of relationship in the entire connected component."""
        self._all_loaded_mode = True
        return self._expand_from_frontier(list(self._loaded_degrees.keys()), max_steps=None)

    def _expand_from_frontier(
        self,
        seeds: Iterable[EntityKey],
        *,
        max_steps: int | None,
    ) -> ExpansionDelta:
        allowed = self._allowed_sentinels()
        disabled = frozenset(self._disabled_tables)
        queue: deque[tuple[EntityKey, int]] = deque()
        queued: set[EntityKey] = set()
        for seed in seeds:
            if seed in self._loaded_degrees and seed not in queued:
                queue.append((seed, 0))
                queued.add(seed)

        added_nodes: list[EntityKey] = []
        added_edges: list[GraphEdge] = []

        while queue:
            current, step = queue.popleft()
            if max_steps is not None and step >= max_steps:
                continue
            current_deg = self._loaded_degrees[current]
            for edge in self._index.incident_edges(
                current,
                include_sentinels=self._include_sentinels,
                allowed_sentinels=allowed,
                disabled_tables=disabled,
            ):
                other = edge.source if edge.target == current else edge.target
                if other not in self._loaded_degrees:
                    self._loaded_degrees[other] = current_deg + 1
                    self._loaded_parents[other] = current
                    added_nodes.append(other)
                    if other not in queued:
                        queue.append((other, step + 1))
                        queued.add(other)
                pair = (edge.source, edge.target)
                if pair not in self._loaded_edges:
                    self._loaded_edges[pair] = edge
                    added_edges.append(edge)

        # Also materialize any cross-edges between newly added nodes and already-loaded nodes
        for node in added_nodes:
            for edge in self._index.incident_edges(
                node,
                include_sentinels=self._include_sentinels,
                allowed_sentinels=allowed,
                disabled_tables=disabled,
            ):
                if edge.source in self._loaded_degrees and edge.target in self._loaded_degrees:
                    pair = (edge.source, edge.target)
                    if pair not in self._loaded_edges:
                        self._loaded_edges[pair] = edge
                        added_edges.append(edge)

        return ExpansionDelta(
            added_nodes=tuple(added_nodes),
            added_edges=tuple(added_edges),
        )
