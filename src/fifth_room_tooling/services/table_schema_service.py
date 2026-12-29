"""Declarative table specifications mapping GameDatabase tables to columns, types, and editors.

Pure-Python service layer module (zero PySide6 dependencies) shared by both the Qt UI
and the embedded MCP server.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from fifth_room_tooling.domain.models import (
    Action,
    ActionCondition,
    Animation,
    CardGame,
    CatalogEntry,
    Decision,
    DecisionOption,
    Dialog,
    DialogOption,
    Event,
    GameDatabase,
    Item,
    LocalizedName,
    Memento,
    MementoParent,
    Phrase,
    Prefab,
    Room,
    ServiceEntry,
    Sound,
    Sprite,
    UnchainCondition,
    VarMapEntry,
)
from fifth_room_tooling.domain.types import EventRef, NullableBool

ColumnValueKind = Literal[
    "readonly",
    "string",
    "int",
    "non_negative_int",
    "bool",
    "yn_bool",
    "nullable_bool",
    "list",
    "event_ref",
    "event_ref_list",
]


@dataclass(frozen=True)
class ColumnSpec:
    """Definition of a single table column backed by a domain row."""

    header: str
    getter: Callable[[GameDatabase, Any], str]
    setter: Callable[[Any, str], None] | None = None
    tooltip: str = ""
    is_numeric: bool = False
    value_kind: ColumnValueKind = "string"

    @property
    def editable(self) -> bool:
        """Return True if cells in this column can be modified."""
        return self.setter is not None


@dataclass(frozen=True)
class TableSpec:
    """Declarative specification for displaying, inspecting, and editing one GameDatabase table."""

    key: str
    group: str
    table_attr: str | None
    columns_factory: Callable[[GameDatabase], list[ColumnSpec]]
    default_row_factory: Callable[[GameDatabase], Any] | None = None
    description: str = ""

    @property
    def editable(self) -> bool:
        """Return True when rows can be added, edited, and deleted."""
        return self.table_attr is not None


def _fmt_bool(val: bool) -> str:
    return "TRUE" if val else "FALSE"


def _parse_bool_input(raw: str) -> bool:
    upper = raw.strip().upper()
    if upper in ("TRUE", "1", "YES", "Y"):
        return True
    if upper in ("FALSE", "0", "NO", "N"):
        return False
    raise ValueError(f"Se esperaba TRUE o FALSE, recibido: {raw!r}")


def _parse_yn_input(raw: str) -> bool:
    upper = raw.strip().upper()
    if upper in ("Y", "TRUE", "YES", "1"):
        return True
    if upper in ("N", "FALSE", "NO", "0"):
        return False
    raise ValueError(f"Se esperaba Y o N, recibido: {raw!r}")


def _parse_int_input(raw: str, *, allow_negative: bool = True) -> int:
    text = raw.strip()
    try:
        value = int(text)
    except ValueError as exc:
        raise ValueError(f"Se esperaba un número entero, recibido: {raw!r}") from exc
    if not allow_negative and value < 0:
        raise ValueError(f"El valor no puede ser negativo: {value}")
    return value


def _parse_csv_list(raw: str) -> list[str]:
    return [tok.strip() for tok in raw.split(",") if tok.strip()]


def _parse_event_list(raw: str) -> list[EventRef]:
    return [EventRef.parse(tok) for tok in _parse_csv_list(raw)]


def _str_col(header: str, attr: str, *, strip: bool = True) -> ColumnSpec:
    def _get(_db: GameDatabase, row: Any) -> str:
        return str(getattr(row, attr))

    def _set(row: Any, val: str) -> None:
        setattr(row, attr, val.strip() if strip else val)

    return ColumnSpec(header=header, getter=_get, setter=_set, value_kind="string")


def _int_col(
    header: str, attr: str, *, allow_negative: bool = True, tooltip: str = ""
) -> ColumnSpec:
    def _get(_db: GameDatabase, row: Any) -> str:
        return str(getattr(row, attr))

    def _set(row: Any, val: str) -> None:
        setattr(row, attr, _parse_int_input(val, allow_negative=allow_negative))

    return ColumnSpec(
        header=header,
        getter=_get,
        setter=_set,
        tooltip=tooltip,
        is_numeric=True,
        value_kind="int" if allow_negative else "non_negative_int",
    )


def _bool_col(header: str, attr: str) -> ColumnSpec:
    def _get(_db: GameDatabase, row: Any) -> str:
        return _fmt_bool(bool(getattr(row, attr)))

    def _set(row: Any, val: str) -> None:
        setattr(row, attr, _parse_bool_input(val))

    return ColumnSpec(
        header=header,
        getter=_get,
        setter=_set,
        tooltip="TRUE o FALSE",
        value_kind="bool",
    )


def _list_col(header: str, attr: str, *, tooltip: str = "") -> ColumnSpec:
    def _get(_db: GameDatabase, row: Any) -> str:
        vals: list[str] = getattr(row, attr)
        return ", ".join(vals)

    def _set(row: Any, val: str) -> None:
        setattr(row, attr, _parse_csv_list(val))

    return ColumnSpec(
        header=header,
        getter=_get,
        setter=_set,
        tooltip=tooltip or "Lista separada por ', '",
        value_kind="list",
    )


def _events_col(header: str, attr: str) -> ColumnSpec:
    def _get(_db: GameDatabase, row: Any) -> str:
        vals: list[EventRef] = getattr(row, attr)
        return ", ".join(ref.format() for ref in vals)

    def _set(row: Any, val: str) -> None:
        setattr(row, attr, _parse_event_list(val))

    return ColumnSpec(
        header=header,
        getter=_get,
        setter=_set,
        tooltip="Eventos separados por ', ' (admite prefijo (NOT))",
        value_kind="event_ref_list",
    )


def _nullable_bool_col(header: str, attr: str) -> ColumnSpec:
    def _get(_db: GameDatabase, row: Any) -> str:
        val: NullableBool = getattr(row, attr)
        return val.value

    def _set(row: Any, val: str) -> None:
        setattr(row, attr, NullableBool.parse(val))

    return ColumnSpec(
        header=header,
        getter=_get,
        setter=_set,
        tooltip="TRUE, FALSE o NONE",
        value_kind="nullable_bool",
    )


def _index_col() -> ColumnSpec:
    return ColumnSpec(
        header="N",
        getter=lambda _db, row: str(row.index),
        setter=None,
        tooltip="Índice N calculado automáticamente",
        is_numeric=True,
        value_kind="readonly",
    )


def _module_col(module_name: str) -> ColumnSpec:
    def _get(_db: GameDatabase, row: Any) -> str:
        access: dict[str, str] = row.module_access
        return access.get(module_name, "-")

    def _set(row: Any, val: str) -> None:
        row.module_access[module_name] = val.strip()

    return ColumnSpec(header=module_name, getter=_get, setter=_set, value_kind="string")


def _varmap_columns(db: GameDatabase) -> list[ColumnSpec]:
    def _get_save(_db: GameDatabase, row: VarMapEntry) -> str:
        return "Y" if row.save else "N"

    def _set_save(row: VarMapEntry, val: str) -> None:
        row.save = _parse_yn_input(val)

    return [
        _index_col(),
        _str_col("ENUM_ID", "enum_id"),
        _str_col("TYPE", "var_type"),
        _int_col("SAFE", "safe", allow_negative=False),
        _int_col("ARRAY", "array_size", allow_negative=False),
        _str_col("DEFVALUE", "default_value"),
        ColumnSpec("SAVE", _get_save, _set_save, tooltip="Y o N", value_kind="yn_bool"),
        *(_module_col(mod) for mod in db.varmap_modules),
    ]


def _services_columns(db: GameDatabase) -> list[ColumnSpec]:
    return [
        _index_col(),
        _str_col("SERVICE_ID", "service_id"),
        _str_col("SPECIAL_DELEGATE", "special_delegate"),
        _str_col("SERVICE_ROUTE", "service_route"),
        _str_col("Description", "description", strip=False),
        *(_module_col(mod) for mod in db.service_modules),
    ]


def _catalog_columns(
    id_header: str, *, include_comment: bool = False
) -> Callable[[GameDatabase], list[ColumnSpec]]:
    def _factory(_db: GameDatabase) -> list[ColumnSpec]:
        cols = [_index_col(), _str_col(id_header, "entry_id")]
        if include_comment:
            cols.append(_str_col("Comment", "comment", strip=False))
        return cols

    return _factory


def _default_catalog_factory(prefix: str) -> Callable[[GameDatabase], CatalogEntry]:
    def _factory(_db: GameDatabase) -> CatalogEntry:
        return CatalogEntry(index=0, entry_id=f"{prefix}_NEW")

    return _factory


def _set_ignore_if_event(row: UnchainCondition, val: str) -> None:
    row.ignore_if_event = EventRef.parse(val or "EVENT_NONE")


TABLE_SPECS: tuple[TableSpec, ...] = (
    # World & Items
    TableSpec(
        key="ITEMS",
        group="Mundo e Ítems",
        table_attr="items",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("ITEM_ID", "item_id"),
            _str_col("Name", "name_id"),
            _str_col("FamilyType", "family_type"),
            _list_col("Sprites", "sprite_ids"),
            _str_col("DefaultSprite", "default_sprite_id"),
            _bool_col("PICKABLE", "pickable"),
            _bool_col("IDEA", "idea"),
            _bool_col("EXTUSABLE", "ext_usable"),
            _str_col("SpritePickable", "sprite_pickable_id"),
            _str_col("PrefabID", "prefab_id"),
            _bool_col("IsPrefabDetail", "is_prefab_detail"),
            _list_col("ActionConditions", "action_condition_ids"),
        ],
        default_row_factory=lambda _db: Item(
            index=0,
            item_id="ITEM_NEW",
            name_id="NAME_NONE",
            family_type="ITEM_FAMILY_TYPE_OBJECT",
            sprite_ids=["SPRITE_NONE"],
            default_sprite_id="SPRITE_NONE",
            pickable=False,
            idea=False,
            ext_usable=False,
            sprite_pickable_id="SPRITE_NONE",
            prefab_id="PREFAB_NONE",
            is_prefab_detail=False,
            action_condition_ids=["COND_OK"],
        ),
    ),
    TableSpec(
        key="ROOMS",
        group="Mundo e Ítems",
        table_attr="rooms",
        description="Índice N comienza en -1 (ROOM_NONE). Condiciones de fondo evaluadas cada 6 s.",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("ROOM_ID", "room_id"),
            _list_col("BackgroundSprite", "background_sprites"),
            _list_col("BackgroundMusic", "background_music"),
            _list_col("NeededBackgrounds_Sprites", "needed_background_sprites"),
            _list_col("NeededItems", "needed_items"),
            _list_col("NeededPrefabs", "needed_prefabs"),
            _list_col("NeededSounds", "needed_sounds"),
            _list_col(
                "BackgroundActionConditions (6s)",
                "background_action_conditions_6s",
                tooltip="Unchainers evaluados cada 6 segundos",
            ),
            _list_col("OnEntryConditions", "on_entry_conditions"),
            _list_col("OnExitConditions", "on_exit_conditions"),
        ],
        default_row_factory=lambda _db: Room(
            index=0,
            room_id="ROOM_NEW",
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
    ),
    # Logic & Actions
    TableSpec(
        key="ACTION_CONDITIONS",
        group="Lógica y Acciones",
        table_attr="action_conditions",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("ACTION_COND_ID", "cond_id"),
            _events_col("NeededEvents", "needed_events"),
            _str_col("NeededMomentDay", "needed_moment_day"),
            _str_col("srcChar", "src_char"),
            _str_col("srcItem", "src_item"),
            _str_col("Action_OK", "action_ok"),
            _str_col("ActionWaypointTag", "action_waypoint_tag"),
            _list_col("TriggeredActions", "triggered_actions"),
        ],
        default_row_factory=lambda _db: ActionCondition(
            index=0,
            cond_id="COND_NEW",
            needed_events=[EventRef("EVENT_NONE")],
            needed_moment_day="MOMENT_ANY",
            src_char="CHARACTER_MAIN",
            src_item="ITEM_NONE",
            action_ok="INTERACTION_OBSERVE",
            action_waypoint_tag="",
            triggered_actions=["ACTION_NONE"],
        ),
    ),
    TableSpec(
        key="UNCHAIN_CONDITIONS",
        group="Lógica y Acciones",
        table_attr="unchain_conditions",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("UNCHAIN_ID", "unchain_id"),
            _bool_col("OnlyByRequest", "only_by_request"),
            _bool_col("Repeat (reloaded several times in same Scene)", "repeat"),
            _bool_col("IsOneShot (not linked to scene items)", "is_one_shot"),
            ColumnSpec(
                "IgnoreIfEvent",
                lambda _db, row: row.ignore_if_event.format(),
                _set_ignore_if_event,
                tooltip="Evento individual (admite prefijo (NOT))",
                value_kind="event_ref",
            ),
            _events_col("NeededEvents", "needed_events"),
            _str_col("NeededMomentDay", "needed_moment_day"),
            _list_col("TriggeredActions", "triggered_actions"),
        ],
        default_row_factory=lambda _db: UnchainCondition(
            index=0,
            unchain_id="UNCHAIN_NEW",
            only_by_request=False,
            repeat=False,
            is_one_shot=False,
            ignore_if_event=EventRef("EVENT_NONE"),
            needed_events=[EventRef("EVENT_NONE")],
            needed_moment_day="MOMENT_ANY",
            triggered_actions=["ACTION_NONE"],
        ),
    ),
    TableSpec(
        key="ACTIONS",
        group="Lógica y Acciones",
        table_attr="actions",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("ACTION_ID", "action_id"),
            _bool_col("WaitForEnd", "wait_for_end"),
            _str_col("Type", "action_type"),
            _str_col("TargetItem", "target_item"),
            _str_col("TargetSprite", "target_sprite"),
            _str_col("TargetCharacter", "target_character"),
            _str_col("TargetMemento", "target_memento"),
            _events_col("TargetEvents", "target_events"),
            _str_col("TargetDecision", "target_decision"),
            _str_col("TargetMomentOfDay", "target_moment_of_day"),
            _str_col("TargetDialogue", "target_dialogue"),
            _str_col("TargetDialogueOption", "target_dialogue_option"),
            _str_col("TargetPhrase", "target_phrase"),
            _str_col("TriggerAnimation", "trigger_animation"),
            _str_col("TargetAnimation", "target_animation"),
            _str_col("TargetSound", "target_sound"),
            _str_col("TargetScene", "target_scene"),
            _str_col("TargetWaypointTag", "target_waypoint_tag"),
            _nullable_bool_col("OptionBoolNullable1", "option_bool_nullable_1"),
            _nullable_bool_col("OptionBoolNullable2", "option_bool_nullable_2"),
            _int_col("OptionInt", "option_int"),
            _int_col(
                "Delay (ms)",
                "delay_ms",
                allow_negative=False,
                tooltip="Retardo en milisegundos (>= 0)",
            ),
            _str_col("CustomFunction", "custom_function"),
            _str_col("TargetCardGame", "target_card_game"),
        ],
        default_row_factory=lambda _db: Action(
            index=0,
            action_id="ACTION_NEW",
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
            target_phrase="PHRASE_NONE",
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
        ),
    ),
    # Dialogs, Decisions & Text
    TableSpec(
        key="DIALOGS",
        group="Diálogos y Textos",
        table_attr="dialogs",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("DIALOG_ID", "dialog_id"),
            _list_col("Talkers", "talker_item_ids"),
            _list_col("Options", "option_ids"),
        ],
        default_row_factory=lambda _db: Dialog(
            index=0,
            dialog_id="DIALOG_NEW",
            talker_item_ids=["ITEM_NONE"],
            option_ids=["DIALOG_OPTION_NONE"],
        ),
    ),
    TableSpec(
        key="DIALOG_OPTIONS",
        group="Diálogos y Textos",
        table_attr="dialog_options",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("DIALOG_OPTION_ID", "option_id"),
            _events_col("NeededEvents", "needed_events"),
            _str_col("NeededMomentOfDay", "needed_moment_of_day"),
            _list_col("ActionsTriggered", "actions_triggered"),
            _str_col("DialogTriggered", "dialog_triggered"),
            _bool_col("IsRandomized", "is_randomized"),
            _list_col("Phrases", "phrase_ids"),
        ],
        default_row_factory=lambda _db: DialogOption(
            index=0,
            option_id="DIALOG_OPTION_NEW",
            needed_events=[EventRef("EVENT_NONE")],
            needed_moment_of_day="MOMENT_ANY",
            actions_triggered=["ACTION_NONE"],
            dialog_triggered="DIALOG_NONE",
            is_randomized=False,
            phrase_ids=["PHRASE_NONE"],
        ),
    ),
    TableSpec(
        key="DECISIONS",
        group="Diálogos y Textos",
        table_attr="decisions",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("DECISION_ID", "decision_id"),
            _list_col("OPTIONS", "option_ids"),
        ],
        default_row_factory=lambda _db: Decision(
            index=0,
            decision_id="DECISION_NEW",
            option_ids=["DECISION_OPTION_NONE"],
        ),
    ),
    TableSpec(
        key="DECISION_OPTIONS",
        group="Diálogos y Textos",
        table_attr="decision_options",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("DECISION_OPTION_ID", "option_id"),
            _str_col("Phrase", "phrase_id"),
            _list_col("ActionsTriggered", "actions_triggered"),
        ],
        default_row_factory=lambda _db: DecisionOption(
            index=0,
            option_id="DECISION_OPTION_NEW",
            phrase_id="PHRASE_NONE",
            actions_triggered=["ACTION_NONE"],
        ),
    ),
    TableSpec(
        key="NAMES",
        group="Diálogos y Textos",
        table_attr="names",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("NAME_ID", "name_id"),
            _str_col("Name_English", "name_english", strip=False),
            _str_col("Name_Spanish", "name_spanish", strip=False),
        ],
        default_row_factory=lambda _db: LocalizedName(
            index=0,
            name_id="NAME_NEW",
            name_english="",
            name_spanish="",
        ),
    ),
    TableSpec(
        key="PHRASES",
        group="Diálogos y Textos",
        table_attr="phrases",
        description="Usa '%' como escape de coma dentro de Text_English y Text_Spanish.",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("PHRASE_ID", "phrase_id"),
            _int_col("TalkerIndex", "talker_index", allow_negative=False),
            _str_col("Sound", "sound_id"),
            _str_col("AnimationTriggerTalker1", "animation_trigger_talker_1"),
            _str_col("AnimationTriggerTalker2", "animation_trigger_talker_2"),
            _str_col("AnimationTriggerTalker3", "animation_trigger_talker_3"),
            _str_col("Text_English", "text_english", strip=False),
            _str_col("Text_Spanish", "text_spanish", strip=False),
        ],
        default_row_factory=lambda _db: Phrase(
            index=0,
            phrase_id="PHRASE_NEW",
            talker_index=0,
            sound_id="SOUND_NONE",
            animation_trigger_talker_1="ANIMATION_TRIGGER_ZERO",
            animation_trigger_talker_2="ANIMATION_TRIGGER_ZERO",
            animation_trigger_talker_3="ANIMATION_TRIGGER_ZERO",
            text_english="",
            text_spanish="",
        ),
    ),
    # Events & Mementos
    TableSpec(
        key="EVENTS",
        group="Eventos y Mementos",
        table_attr="events",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("EVENT_ID", "event_id"),
        ],
        default_row_factory=lambda _db: Event(index=0, event_id="EVENT_NEW"),
    ),
    TableSpec(
        key="MEMENTO_PARENTS",
        group="Eventos y Mementos",
        table_attr="memento_parents",
        description=(
            "La columna Children se deriva automáticamente desde MEMENTOS.Parent (separador '|')."
        ),
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("MEMENTO_PARENT_ID", "parent_id"),
            _str_col("Name", "name_id"),
            _str_col("Sprite", "sprite_id"),
            _str_col("AssocItem", "assoc_item_id"),
            _str_col("AssocChar", "assoc_char_id"),
            ColumnSpec(
                header="Children",
                getter=lambda db, row: db.get_memento_children_joined(row.parent_id),
                setter=None,
                tooltip="Derivado automáticamente de MEMENTOS (solo lectura)",
                value_kind="readonly",
            ),
        ],
        default_row_factory=lambda _db: MementoParent(
            index=0,
            parent_id="MEMENTO_PARENT_NEW",
            name_id="NAME_NONE",
            sprite_id="SPRITE_NONE",
            assoc_item_id="ITEM_NONE",
            assoc_char_id="CHARACTER_NONE",
        ),
    ),
    TableSpec(
        key="MEMENTOS",
        group="Eventos y Mementos",
        table_attr="mementos",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("MEMENTO_ID", "memento_id"),
            _str_col("Parent", "parent_id"),
            _str_col("Phrase", "phrase_id"),
            _bool_col("Final", "final"),
        ],
        default_row_factory=lambda _db: Memento(
            index=0,
            memento_id="MEMENTO_NEW",
            parent_id="MEMENTO_PARENT_NONE",
            phrase_id="PHRASE_NONE",
            final=False,
        ),
    ),
    TableSpec(
        key="EVENT_COMBIS",
        group="Eventos y Mementos",
        table_attr=None,
        description=(
            "Tabla derivada automáticamente desde EVENTS "
            "(positivos + prefijo '(NOT)', solo lectura)."
        ),
        columns_factory=lambda _db: [
            ColumnSpec(
                "N",
                lambda _db, row: str(row[0]),
                None,
                is_numeric=True,
                value_kind="readonly",
            ),
            ColumnSpec(
                "EVENT_COMBI_ID",
                lambda _db, row: str(row[1]),
                None,
                value_kind="readonly",
            ),
        ],
        default_row_factory=None,
    ),
    # Assets
    TableSpec(
        key="SPRITES",
        group="Recursos",
        table_attr="sprites",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("SPRITE_ID", "sprite_id"),
            _str_col("PATH", "path"),
            _str_col("ATLAS", "atlas"),
        ],
        default_row_factory=lambda _db: Sprite(index=0, sprite_id="SPRITE_NEW", path="", atlas=""),
    ),
    TableSpec(
        key="SOUNDS",
        group="Recursos",
        table_attr="sounds",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("SOUND_ID", "sound_id"),
            _str_col("Effect", "effect"),
            _str_col("PATH", "path"),
        ],
        default_row_factory=lambda _db: Sound(
            index=0, sound_id="SOUND_NEW", effect="EFFECT_NONE", path=""
        ),
    ),
    TableSpec(
        key="PREFABS",
        group="Recursos",
        table_attr="prefabs",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("DETAIL_ID", "detail_id"),
            _str_col("PREFAB_ADDRESSABLE", "prefab_addressable"),
        ],
        default_row_factory=lambda _db: Prefab(
            index=0, detail_id="PREFAB_NEW", prefab_addressable="PrefabEnum.PREFAB_NONE"
        ),
    ),
    TableSpec(
        key="ANIMATIONS",
        group="Recursos",
        table_attr="animations",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("ANIMATION_ID", "animation_id"),
            _bool_col("CAUSES_GAME_ANIM_MODE", "causes_game_anim_mode"),
        ],
        default_row_factory=lambda _db: Animation(
            index=0, animation_id="ANIMATION_NEW", causes_game_anim_mode=False
        ),
    ),
    TableSpec(
        key="CARD_GAMES",
        group="Recursos",
        table_attr="card_games",
        columns_factory=lambda _db: [
            _index_col(),
            _str_col("CARD_GAME_ID", "card_game_id"),
            _bool_col("Useless_", "useless"),
        ],
        default_row_factory=lambda _db: CardGame(
            index=0, card_game_id="CARD_GAME_NEW", useless=False
        ),
    ),
    # Core Architecture (VARMAP & SERVICES)
    TableSpec(
        key="VARMAP",
        group="Arquitectura",
        table_attr="varmap",
        description=(
            "Los tamaños ARRAY derivados (EVENTS_OCCURRED, etc.) se recalculan automáticamente."
        ),
        columns_factory=_varmap_columns,
        default_row_factory=lambda db: VarMapEntry(
            index=0,
            enum_id="VAR_NEW",
            var_type="bool",
            safe=0,
            array_size=0,
            default_value="false",
            save=False,
            module_access={mod: "-" for mod in db.varmap_modules},
        ),
    ),
    TableSpec(
        key="SERVICES",
        group="Arquitectura",
        table_attr="services",
        columns_factory=_services_columns,
        default_row_factory=lambda db: ServiceEntry(
            index=0,
            service_id="SERVICE_NEW",
            special_delegate="SERVICE_NEW_DELEGATE",
            service_route="",
            description="",
            module_access={mod: "-" for mod in db.service_modules},
        ),
    ),
    # Types / Catalogs
    TableSpec(
        key="CHARACTER_TYPES",
        group="Tipos y Catálogos",
        table_attr="character_types",
        columns_factory=_catalog_columns("CHARACTER_TYPE_ID"),
        default_row_factory=_default_catalog_factory("CHARACTER"),
    ),
    TableSpec(
        key="ITEM_USE_ANIMATIONS",
        group="Tipos y Catálogos",
        table_attr="item_use_animations",
        columns_factory=_catalog_columns("ANIMATION_ID"),
        default_row_factory=_default_catalog_factory("ITEM_USE_ANIMATION"),
    ),
    TableSpec(
        key="INTERACTIONS",
        group="Tipos y Catálogos",
        table_attr="interactions",
        columns_factory=_catalog_columns("INTERACTION_ID"),
        default_row_factory=_default_catalog_factory("INTERACTION"),
    ),
    TableSpec(
        key="ACTION_TYPES",
        group="Tipos y Catálogos",
        table_attr="action_types",
        columns_factory=_catalog_columns("ACTION_TYPE_ID"),
        default_row_factory=_default_catalog_factory("ACTION_TYPE"),
    ),
    TableSpec(
        key="ANIMATION_TRIGGERS",
        group="Tipos y Catálogos",
        table_attr="animation_triggers",
        columns_factory=_catalog_columns("ANIMATION_TRIGGER_ID", include_comment=True),
        default_row_factory=_default_catalog_factory("ANIMATION_TRIGGER"),
    ),
    TableSpec(
        key="ITEM_FAMILY_TYPES",
        group="Tipos y Catálogos",
        table_attr="item_family_types",
        columns_factory=_catalog_columns("ITEM_FAMILY_TYPE_ID"),
        default_row_factory=_default_catalog_factory("ITEM_FAMILY_TYPE"),
    ),
    TableSpec(
        key="MOMENT_TYPES",
        group="Tipos y Catálogos",
        table_attr="moment_types",
        columns_factory=_catalog_columns("MOMENT_TYPE_ID"),
        default_row_factory=_default_catalog_factory("MOMENT"),
    ),
    TableSpec(
        key="CUSTOM_FUNCTIONS",
        group="Tipos y Catálogos",
        table_attr="custom_functions",
        columns_factory=_catalog_columns("CUSTOM_FUNCTION_ID"),
        default_row_factory=_default_catalog_factory("CUSTOM_FUNCTION"),
    ),
)

TABLE_SPECS_BY_KEY: dict[str, TableSpec] = {spec.key: spec for spec in TABLE_SPECS}
ALL_TABLE_KEYS: tuple[str, ...] = tuple(spec.key for spec in TABLE_SPECS)
EDITABLE_TABLE_KEYS: tuple[str, ...] = tuple(spec.key for spec in TABLE_SPECS if spec.editable)


def get_table_rows(db: GameDatabase, spec: TableSpec) -> list[Any]:
    """Return the live row list for a TableSpec (or derived rows for EVENT_COMBIS)."""
    if spec.table_attr is None:
        if spec.key == "EVENT_COMBIS":
            return list(enumerate(db.get_event_combinations()))
        return []
    rows: list[Any] = getattr(db, spec.table_attr)
    return rows

