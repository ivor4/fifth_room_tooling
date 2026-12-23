"""Centralized catalog options, validation, and cross-table reference rules."""

from collections.abc import Sequence
from dataclasses import dataclass

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.domain.types import VARMAP_MODULE_ACCESS_VALUES, EventRef

BOOL_ENUM_VALUES: tuple[str, ...] = ("TRUE", "FALSE")
NULLABLE_BOOL_ENUM_VALUES: tuple[str, ...] = ("TRUE", "FALSE", "NONE")
YN_ENUM_VALUES: tuple[str, ...] = ("Y", "N")


@dataclass(frozen=True)
class ColumnReferenceRule:
    """Metadata describing allowed values and target table references for a column."""

    target_table: str | None = None
    enum_options: tuple[str, ...] | None = None
    is_list: bool = False
    list_separator: str = ","
    is_event_ref: bool = False
    searchable: bool = True

    @property
    def supports_single_combobox(self) -> bool:
        """Return True when the column should be edited via a single-select QComboBox."""
        if self.is_list:
            return False
        return self.target_table is not None or self.enum_options is not None


def _fk(target_table: str, *, is_event_ref: bool = False) -> ColumnReferenceRule:
    return ColumnReferenceRule(
        target_table=target_table,
        is_list=False,
        is_event_ref=is_event_ref,
        searchable=True,
    )


def _fk_list(
    target_table: str,
    *,
    sep: str = ",",
    is_event_ref: bool = False,
) -> ColumnReferenceRule:
    return ColumnReferenceRule(
        target_table=target_table,
        is_list=True,
        list_separator=sep,
        is_event_ref=is_event_ref,
        searchable=False,
    )


def _enum(values: tuple[str, ...]) -> ColumnReferenceRule:
    return ColumnReferenceRule(
        enum_options=values,
        is_list=False,
        searchable=False,
    )


COLUMN_REFERENCE_RULES: dict[tuple[str, str], ColumnReferenceRule] = {
    # ITEMS
    ("ITEMS", "Name"): _fk("NAMES"),
    ("ITEMS", "FamilyType"): _fk("ITEM_FAMILY_TYPES"),
    ("ITEMS", "Sprites"): _fk_list("SPRITES"),
    ("ITEMS", "DefaultSprite"): _fk("SPRITES"),
    ("ITEMS", "PICKABLE"): _enum(BOOL_ENUM_VALUES),
    ("ITEMS", "IDEA"): _enum(BOOL_ENUM_VALUES),
    ("ITEMS", "EXTUSABLE"): _enum(BOOL_ENUM_VALUES),
    ("ITEMS", "SpritePickable"): _fk("SPRITES"),
    ("ITEMS", "PrefabID"): _fk("PREFABS"),
    ("ITEMS", "IsPrefabDetail"): _enum(BOOL_ENUM_VALUES),
    ("ITEMS", "ActionConditions"): _fk_list("ACTION_CONDITIONS"),
    # ROOMS
    ("ROOMS", "BackgroundSprite"): _fk_list("SPRITES"),
    ("ROOMS", "BackgroundMusic"): _fk_list("SOUNDS"),
    ("ROOMS", "NeededBackgrounds_Sprites"): _fk_list("SPRITES"),
    ("ROOMS", "NeededItems"): _fk_list("ITEMS"),
    ("ROOMS", "NeededPrefabs"): _fk_list("PREFABS"),
    ("ROOMS", "NeededSounds"): _fk_list("SOUNDS"),
    ("ROOMS", "BackgroundActionConditions (6s)"): _fk_list("UNCHAIN_CONDITIONS"),
    ("ROOMS", "OnEntryConditions"): _fk_list("UNCHAIN_CONDITIONS"),
    ("ROOMS", "OnExitConditions"): _fk_list("UNCHAIN_CONDITIONS"),
    # ACTION_CONDITIONS
    ("ACTION_CONDITIONS", "NeededEvents"): _fk_list("EVENTS", is_event_ref=True),
    ("ACTION_CONDITIONS", "NeededMomentDay"): _fk("MOMENT_TYPES"),
    ("ACTION_CONDITIONS", "srcChar"): _fk("CHARACTER_TYPES"),
    ("ACTION_CONDITIONS", "srcItem"): _fk("ITEMS"),
    ("ACTION_CONDITIONS", "Action_OK"): _fk("INTERACTIONS"),
    ("ACTION_CONDITIONS", "TriggeredActions"): _fk_list("ACTIONS"),
    # UNCHAIN_CONDITIONS
    ("UNCHAIN_CONDITIONS", "OnlyByRequest"): _enum(BOOL_ENUM_VALUES),
    ("UNCHAIN_CONDITIONS", "Repeat (reloaded several times in same Scene)"): _enum(
        BOOL_ENUM_VALUES
    ),
    ("UNCHAIN_CONDITIONS", "IsOneShot (not linked to scene items)"): _enum(BOOL_ENUM_VALUES),
    ("UNCHAIN_CONDITIONS", "IgnoreIfEvent"): _fk("EVENT_COMBIS", is_event_ref=True),
    ("UNCHAIN_CONDITIONS", "NeededEvents"): _fk_list("EVENTS", is_event_ref=True),
    ("UNCHAIN_CONDITIONS", "NeededMomentDay"): _fk("MOMENT_TYPES"),
    ("UNCHAIN_CONDITIONS", "TriggeredActions"): _fk_list("ACTIONS"),
    # ACTIONS
    ("ACTIONS", "WaitForEnd"): _enum(BOOL_ENUM_VALUES),
    ("ACTIONS", "Type"): _fk("ACTION_TYPES"),
    ("ACTIONS", "TargetItem"): _fk("ITEMS"),
    ("ACTIONS", "TargetSprite"): _fk("SPRITES"),
    ("ACTIONS", "TargetCharacter"): _fk("CHARACTER_TYPES"),
    ("ACTIONS", "TargetMemento"): _fk("MEMENTOS"),
    ("ACTIONS", "TargetEvents"): _fk_list("EVENTS", is_event_ref=True),
    ("ACTIONS", "TargetDecision"): _fk("DECISIONS"),
    ("ACTIONS", "TargetMomentOfDay"): _fk("MOMENT_TYPES"),
    ("ACTIONS", "TargetDialogue"): _fk("DIALOGS"),
    ("ACTIONS", "TargetDialogueOption"): _fk("DIALOG_OPTIONS"),
    ("ACTIONS", "TargetPhrase"): _fk("PHRASES"),
    ("ACTIONS", "TriggerAnimation"): _fk("ANIMATION_TRIGGERS"),
    ("ACTIONS", "TargetAnimation"): _fk("ANIMATIONS"),
    ("ACTIONS", "TargetSound"): _fk("SOUNDS"),
    ("ACTIONS", "TargetScene"): _fk("ROOMS"),
    ("ACTIONS", "OptionBoolNullable1"): _enum(NULLABLE_BOOL_ENUM_VALUES),
    ("ACTIONS", "OptionBoolNullable2"): _enum(NULLABLE_BOOL_ENUM_VALUES),
    ("ACTIONS", "CustomFunction"): _fk("CUSTOM_FUNCTIONS"),
    ("ACTIONS", "TargetCardGame"): _fk("CARD_GAMES"),
    # DIALOGS
    ("DIALOGS", "Talkers"): _fk_list("ITEMS"),
    ("DIALOGS", "Options"): _fk_list("DIALOG_OPTIONS"),
    # DIALOG_OPTIONS
    ("DIALOG_OPTIONS", "NeededEvents"): _fk_list("EVENTS", is_event_ref=True),
    ("DIALOG_OPTIONS", "NeededMomentOfDay"): _fk("MOMENT_TYPES"),
    ("DIALOG_OPTIONS", "ActionsTriggered"): _fk_list("ACTIONS"),
    ("DIALOG_OPTIONS", "DialogTriggered"): _fk("DIALOGS"),
    ("DIALOG_OPTIONS", "IsRandomized"): _enum(BOOL_ENUM_VALUES),
    ("DIALOG_OPTIONS", "Phrases"): _fk_list("PHRASES"),
    # DECISIONS
    ("DECISIONS", "OPTIONS"): _fk_list("DECISION_OPTIONS"),
    # DECISION_OPTIONS
    ("DECISION_OPTIONS", "Phrase"): _fk("PHRASES"),
    ("DECISION_OPTIONS", "ActionsTriggered"): _fk_list("ACTIONS"),
    # PHRASES
    ("PHRASES", "Sound"): _fk("SOUNDS"),
    ("PHRASES", "AnimationTriggerTalker1"): _fk("ANIMATION_TRIGGERS"),
    ("PHRASES", "AnimationTriggerTalker2"): _fk("ANIMATION_TRIGGERS"),
    ("PHRASES", "AnimationTriggerTalker3"): _fk("ANIMATION_TRIGGERS"),
    # MEMENTO_PARENTS
    ("MEMENTO_PARENTS", "Name"): _fk("NAMES"),
    ("MEMENTO_PARENTS", "Sprite"): _fk("SPRITES"),
    ("MEMENTO_PARENTS", "AssocItem"): _fk("ITEMS"),
    ("MEMENTO_PARENTS", "AssocChar"): _fk("CHARACTER_TYPES"),
    ("MEMENTO_PARENTS", "Children"): _fk_list("MEMENTOS", sep="|"),
    # MEMENTOS
    ("MEMENTOS", "Parent"): _fk("MEMENTO_PARENTS"),
    ("MEMENTOS", "Phrase"): _fk("PHRASES"),
    ("MEMENTOS", "Final"): _enum(BOOL_ENUM_VALUES),
    # ANIMATIONS & CARD_GAMES
    ("ANIMATIONS", "CAUSES_GAME_ANIM_MODE"): _enum(BOOL_ENUM_VALUES),
    ("CARD_GAMES", "Useless_"): _enum(BOOL_ENUM_VALUES),
    # VARMAP static columns
    ("VARMAP", "SAVE"): _enum(YN_ENUM_VALUES),
}

_TABLE_KEY_TO_ATTR_AND_ID: dict[str, tuple[str, str]] = {
    "VARMAP": ("varmap", "enum_id"),
    "SERVICES": ("services", "service_id"),
    "ITEMS": ("items", "item_id"),
    "ACTION_CONDITIONS": ("action_conditions", "cond_id"),
    "UNCHAIN_CONDITIONS": ("unchain_conditions", "unchain_id"),
    "ACTIONS": ("actions", "action_id"),
    "SPRITES": ("sprites", "sprite_id"),
    "SOUNDS": ("sounds", "sound_id"),
    "DIALOGS": ("dialogs", "dialog_id"),
    "DIALOG_OPTIONS": ("dialog_options", "option_id"),
    "DECISIONS": ("decisions", "decision_id"),
    "DECISION_OPTIONS": ("decision_options", "option_id"),
    "NAMES": ("names", "name_id"),
    "PHRASES": ("phrases", "phrase_id"),
    "ROOMS": ("rooms", "room_id"),
    "CHARACTER_TYPES": ("character_types", "entry_id"),
    "ITEM_USE_ANIMATIONS": ("item_use_animations", "entry_id"),
    "INTERACTIONS": ("interactions", "entry_id"),
    "ACTION_TYPES": ("action_types", "entry_id"),
    "ANIMATION_TRIGGERS": ("animation_triggers", "entry_id"),
    "ITEM_FAMILY_TYPES": ("item_family_types", "entry_id"),
    "MOMENT_TYPES": ("moment_types", "entry_id"),
    "CUSTOM_FUNCTIONS": ("custom_functions", "entry_id"),
    "EVENTS": ("events", "event_id"),
    "MEMENTO_PARENTS": ("memento_parents", "parent_id"),
    "MEMENTOS": ("mementos", "memento_id"),
    "PREFABS": ("prefabs", "detail_id"),
    "ANIMATIONS": ("animations", "animation_id"),
    "CARD_GAMES": ("card_games", "card_game_id"),
}

_VARMAP_MODULE_RULE = _enum(VARMAP_MODULE_ACCESS_VALUES)

_DERIVED_STRUCTURAL_DEPENDENTS: dict[str, frozenset[str]] = {
    "EVENTS": frozenset({"EVENT_COMBIS", "VARMAP"}),
    "MEMENTOS": frozenset({"MEMENTO_PARENTS", "VARMAP"}),
    "MEMENTO_PARENTS": frozenset({"VARMAP"}),
    "ITEMS": frozenset({"VARMAP"}),
    "CHARACTER_TYPES": frozenset({"VARMAP"}),
}


def _build_reference_dependents_map() -> dict[str, frozenset[str]]:
    deps: dict[str, set[str]] = {}
    for (source_table, _col_header), rule in COLUMN_REFERENCE_RULES.items():
        if rule.target_table is None:
            continue
        target = rule.target_table
        deps.setdefault(target, set()).add(source_table)
        if target == "EVENT_COMBIS":
            deps.setdefault("EVENTS", set()).add(source_table)
    for target, derived in _DERIVED_STRUCTURAL_DEPENDENTS.items():
        deps.setdefault(target, set()).update(derived)
    return {key: frozenset(values) for key, values in deps.items()}


_DEPENDENTS_BY_TABLE: dict[str, frozenset[str]] = _build_reference_dependents_map()


def get_derived_dependent_table_keys(source_table_key: str) -> frozenset[str]:
    """Return tables whose rows or derived columns depend structurally on `source_table_key`."""
    return _DERIVED_STRUCTURAL_DEPENDENTS.get(source_table_key, frozenset())


def get_affected_table_keys(source_table_key: str) -> frozenset[str]:
    """Return `source_table_key` plus all tables that reference or derive from it."""
    return frozenset({source_table_key}) | _DEPENDENTS_BY_TABLE.get(source_table_key, frozenset())


def get_table_row_count(db: GameDatabase, table_key: str) -> int:
    """Return the current row count of `table_key` in O(1) without allocating lists."""
    if table_key == "EVENT_COMBIS":
        return len(db.events) * 2
    mapping = _TABLE_KEY_TO_ATTR_AND_ID.get(table_key)
    if mapping is None:
        return 0
    attr_name, _id_field = mapping
    rows: Sequence[object] = getattr(db, attr_name)
    return len(rows)


def is_value_valid_for_rule(
    rule: ColumnReferenceRule | None,
    valid_ids: frozenset[str] | None,
    raw_value: str,
) -> bool:
    """Fast O(1)/O(k) validation of a cell value using a precomputed `valid_ids` set."""
    if rule is None:
        return True

    text = raw_value.strip()
    if rule.enum_options is not None:
        return text in rule.enum_options

    if rule.target_table is None or valid_ids is None:
        return True

    if rule.is_list:
        tokens = [tok.strip() for tok in text.split(rule.list_separator) if tok.strip()]
        if not tokens:
            return True
        for tok in tokens:
            lookup_id = EventRef.parse(tok).event_id if rule.is_event_ref else tok
            if lookup_id not in valid_ids:
                return False
        return True

    if not text:
        return False
    return text in valid_ids


def get_column_rule(
    db: GameDatabase,
    table_key: str,
    column_header: str,
) -> ColumnReferenceRule | None:
    """Return the ColumnReferenceRule for (table_key, column_header), if any."""
    if table_key == "VARMAP" and column_header in db.varmap_modules:
        return _VARMAP_MODULE_RULE
    return COLUMN_REFERENCE_RULES.get((table_key, column_header))


def get_table_ids(db: GameDatabase, table_key: str) -> list[str]:
    """Return ordered unique identifier strings currently present in `table_key`."""
    if table_key == "EVENT_COMBIS":
        return db.get_event_combinations()
    mapping = _TABLE_KEY_TO_ATTR_AND_ID.get(table_key)
    if mapping is None:
        return []
    attr_name, id_field = mapping
    rows = getattr(db, attr_name)
    seen: set[str] = set()
    ids: list[str] = []
    for row in rows:
        value = str(getattr(row, id_field, "")).strip()
        if value and value not in seen:
            seen.add(value)
            ids.append(value)
    return ids


def get_column_options(
    db: GameDatabase,
    table_key: str,
    column_header: str,
) -> list[str] | None:
    """Return valid dropdown choices for single-select columns, or None if free-text/list."""
    rule = get_column_rule(db, table_key, column_header)
    if rule is None or not rule.supports_single_combobox:
        return None
    if rule.enum_options is not None:
        return list(rule.enum_options)
    if rule.target_table is not None:
        return get_table_ids(db, rule.target_table)
    return None


def get_list_column_options(
    db: GameDatabase,
    table_key: str,
    column_header: str,
) -> list[str] | None:
    """Return selectable catalog choices for multi-value list reference columns."""
    rule = get_column_rule(db, table_key, column_header)
    if rule is None or not rule.is_list or rule.target_table is None:
        return None
    if rule.is_event_ref:
        return get_table_ids(db, "EVENT_COMBIS")
    return get_table_ids(db, rule.target_table)


def get_list_column_target_table(
    db: GameDatabase,
    table_key: str,
    column_header: str,
) -> str | None:
    """Return the target table key for a multi-value list reference column, or None."""
    rule = get_column_rule(db, table_key, column_header)
    if rule is None or not rule.is_list or rule.target_table is None:
        return None
    return rule.target_table


def filter_catalog_options(options: Sequence[str], query: str) -> list[str]:
    """Filter catalog IDs by case-insensitive partial substring (supports multiple terms).

    Every whitespace-separated token in `query` must appear anywhere inside the option.
    """
    tokens = [tok for tok in query.strip().casefold().split() if tok]
    if not tokens:
        return list(options)
    return [opt for opt in options if all(tok in opt.casefold() for tok in tokens)]


def is_column_searchable(
    db: GameDatabase,
    table_key: str,
    column_header: str,
) -> bool:
    """Return True when the column combobox should enable typing/autocomplete."""
    rule = get_column_rule(db, table_key, column_header)
    return bool(rule is not None and rule.supports_single_combobox and rule.searchable)


def is_cell_value_valid(
    db: GameDatabase,
    table_key: str,
    column_header: str,
    raw_value: str,
) -> bool:
    """Validate a cell string against catalog/enum rules (both single and list columns)."""
    rule = get_column_rule(db, table_key, column_header)
    if rule is None:
        return True

    text = raw_value.strip()
    if rule.enum_options is not None:
        return text in rule.enum_options

    if rule.target_table is None:
        return True

    if rule.is_list:
        tokens = [tok.strip() for tok in text.split(rule.list_separator) if tok.strip()]
        if not tokens:
            return True
        valid_ids = set(get_table_ids(db, rule.target_table))
        for tok in tokens:
            lookup_id = EventRef.parse(tok).event_id if rule.is_event_ref else tok
            if lookup_id not in valid_ids:
                return False
        return True

    if not text:
        return False
    valid_ids = set(get_table_ids(db, rule.target_table))
    return text in valid_ids


@dataclass(frozen=True)
class ReferenceTarget:
    """Resolved cross-table navigation target for a typed cell reference."""

    target_table: str
    lookup_id: str
    display_value: str
    row_index: int | None

    @property
    def exists(self) -> bool:
        """Return True when the target record exists in `target_table`."""
        return self.row_index is not None


def build_table_id_index(db: GameDatabase, table_key: str) -> dict[str, int]:
    """Build a mapping from row identifier to 0-based row index for `table_key`."""
    if table_key == "EVENT_COMBIS":
        return {val: idx for idx, val in enumerate(db.get_event_combinations())}
    mapping = _TABLE_KEY_TO_ATTR_AND_ID.get(table_key)
    if mapping is None:
        return {}
    attr_name, id_field = mapping
    rows = getattr(db, attr_name)
    index: dict[str, int] = {}
    for pos, row in enumerate(rows):
        row_id = str(getattr(row, id_field, "")).strip()
        if row_id and row_id not in index:
            index[row_id] = pos
    return index


def get_row_id(db: GameDatabase, table_key: str, row_index: int) -> str | None:
    """Return the primary identifier string of the row at `row_index`, or None."""
    if row_index < 0:
        return None
    if table_key == "EVENT_COMBIS":
        combis = db.get_event_combinations()
        return combis[row_index] if row_index < len(combis) else None
    mapping = _TABLE_KEY_TO_ATTR_AND_ID.get(table_key)
    if mapping is None:
        return None
    attr_name, id_field = mapping
    rows = getattr(db, attr_name)
    if row_index >= len(rows):
        return None
    value = str(getattr(rows[row_index], id_field, "")).strip()
    return value or None


def find_row_index_by_id(db: GameDatabase, table_key: str, row_id: str) -> int | None:
    """Locate the 0-based row index matching `row_id` in `table_key`, or None."""
    return build_table_id_index(db, table_key).get(row_id.strip())


def resolve_cell_references(
    db: GameDatabase,
    table_key: str,
    column_header: str,
    raw_value: str,
) -> list[ReferenceTarget]:
    """Resolve one or more typed cross-table references contained in a cell."""
    rule = get_column_rule(db, table_key, column_header)
    if rule is None or rule.target_table is None:
        return []

    nav_table = (
        "EVENTS"
        if (rule.target_table == "EVENT_COMBIS" or rule.is_event_ref)
        else rule.target_table
    )
    text = raw_value.strip()
    if not text:
        return []

    if rule.is_list:
        tokens = [tok.strip() for tok in text.split(rule.list_separator) if tok.strip()]
    else:
        tokens = [text]

    target_index = build_table_id_index(db, nav_table)
    targets: list[ReferenceTarget] = []
    seen_tokens: set[str] = set()
    for token in tokens:
        if token in seen_tokens:
            continue
        seen_tokens.add(token)
        lookup_id = EventRef.parse(token).event_id if rule.is_event_ref else token
        row_idx = target_index.get(lookup_id)
        targets.append(
            ReferenceTarget(
                target_table=nav_table,
                lookup_id=lookup_id,
                display_value=token,
                row_index=row_idx,
            )
        )
    return targets
