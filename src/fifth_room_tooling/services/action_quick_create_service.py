"""Quick-create Action builders and existence checks for Event and Item context menus."""

from fifth_room_tooling.domain.models import Action, GameDatabase
from fifth_room_tooling.domain.types import EventRef, NullableBool

ACTION_TYPE_EVENT: str = "ACTION_TYPE_EVENT"
ACTION_TYPE_SPAWN: str = "ACTION_TYPE_SPAWN"
ACTION_TYPE_DESPAWN: str = "ACTION_TYPE_DESPAWN"
ACTION_TYPE_EARN_ITEM: str = "ACTION_TYPE_EARN_ITEM"
ACTION_TYPE_TRIGGER_ITEM_ANIMATION: str = "ACTION_TYPE_TRIGGER_ITEM_ANIMATION"
ACTION_TYPE_SOUND: str = "ACTION_TYPE_SOUND"


def _strip_prefix(identifier: str, prefix: str) -> str:
    cleaned = identifier.strip()
    if cleaned.upper().startswith(prefix.upper()) and len(cleaned) > len(prefix):
        return cleaned[len(prefix) :]
    return cleaned


def make_unique_action_id(db: GameDatabase, base_id: str) -> str:
    """Return `base_id` if unused in `db.actions`, else append `_2`, `_3`, ... until unique."""
    existing = {row.action_id.strip() for row in db.actions}
    candidate = base_id.strip()
    if candidate not in existing:
        return candidate
    suffix = 2
    while f"{candidate}_{suffix}" in existing:
        suffix += 1
    return f"{candidate}_{suffix}"


def _build_default_action(
    *,
    action_id: str,
    action_type: str,
    target_item: str = "ITEM_NONE",
    target_events: list[EventRef] | None = None,
    trigger_animation: str = "ANIMATION_TRIGGER_ZERO",
    target_sound: str = "SOUND_NONE",
) -> Action:
    """Construct an Action row with all unaffected columns set to their NONE/default sentinels."""
    return Action(
        index=0,
        action_id=action_id,
        wait_for_end=False,
        action_type=action_type,
        target_item=target_item,
        target_sprite="SPRITE_NONE",
        target_character="CHARACTER_NONE",
        target_memento="MEMENTO_NONE",
        target_events=list(target_events)
        if target_events is not None
        else [EventRef("EVENT_NONE")],
        target_decision="DECISION_NONE",
        target_moment_of_day="MOMENT_ANY",
        target_dialogue="DIALOG_NONE",
        target_dialogue_option="DIALOG_OPTION_NONE",
        target_phrase="PHRASE_NONE",
        trigger_animation=trigger_animation,
        target_animation="ANIMATION_NONE",
        target_sound=target_sound,
        target_scene="ROOM_NONE",
        target_waypoint_tag="",
        option_bool_nullable_1=NullableBool.NONE,
        option_bool_nullable_2=NullableBool.NONE,
        option_int=0,
        delay_ms=0,
        custom_function="CUSTOM_FUNCTION_NONE",
        target_card_game="CARD_GAME_NONE",
    )


def has_event_action(db: GameDatabase, event_id: str, *, negated: bool) -> bool:
    """Return True if an ACTION_TYPE_EVENT row already sets (`negated=False`) or resets it."""
    canonical_event = EventRef.parse(event_id).event_id
    for action in db.actions:
        if action.action_type.strip() != ACTION_TYPE_EVENT:
            continue
        for ref in action.target_events:
            if ref.event_id.strip() == canonical_event and ref.negated is negated:
                return True
    return False


def has_item_action(db: GameDatabase, item_id: str, action_type: str) -> bool:
    """Return True if an action with `action_type` and `TargetItem == item_id` already exists."""
    cleaned_item = item_id.strip()
    cleaned_type = action_type.strip()
    for action in db.actions:
        if (
            action.action_type.strip() == cleaned_type
            and action.target_item.strip() == cleaned_item
        ):
            return True
    return False


def is_item_pickable(db: GameDatabase, item_id: str) -> bool:
    """Return True if `item_id` exists in `db.items` and has `pickable=True`."""
    cleaned = item_id.strip()
    for item in db.items:
        if item.item_id.strip() == cleaned:
            return bool(item.pickable)
    return False


def get_animation_trigger_ids(db: GameDatabase) -> list[str]:
    """Return ordered unique ANIMATION_TRIGGER_ID entries from `db.animation_triggers`."""
    seen: set[str] = set()
    triggers: list[str] = []
    for entry in db.animation_triggers:
        tid = entry.entry_id.strip()
        if tid and tid not in seen:
            seen.add(tid)
            triggers.append(tid)
    return triggers


def build_event_action(db: GameDatabase, event_id: str, *, negated: bool) -> Action:
    """Build a new SET (`negated=False`) or RESET (`negated=True`) Action for `event_id`."""
    canonical_event = EventRef.parse(event_id).event_id
    stem = _strip_prefix(canonical_event, "EVENT_")
    verb = "RESET" if negated else "SET"
    action_id = make_unique_action_id(db, f"ACTION_{stem}_{verb}")
    return _build_default_action(
        action_id=action_id,
        action_type=ACTION_TYPE_EVENT,
        target_events=[EventRef(canonical_event, negated=negated)],
    )


def build_item_spawn_action(db: GameDatabase, item_id: str) -> Action:
    """Build a new ACTION_TYPE_SPAWN Action targeting `item_id`."""
    stem = _strip_prefix(item_id, "ITEM_")
    action_id = make_unique_action_id(db, f"ACTION_{stem}_SPAWN")
    return _build_default_action(
        action_id=action_id,
        action_type=ACTION_TYPE_SPAWN,
        target_item=item_id.strip(),
    )


def build_item_despawn_action(db: GameDatabase, item_id: str) -> Action:
    """Build a new ACTION_TYPE_DESPAWN Action targeting `item_id`."""
    stem = _strip_prefix(item_id, "ITEM_")
    action_id = make_unique_action_id(db, f"ACTION_{stem}_DESPAWN")
    return _build_default_action(
        action_id=action_id,
        action_type=ACTION_TYPE_DESPAWN,
        target_item=item_id.strip(),
    )


def build_item_obtain_action(db: GameDatabase, item_id: str) -> Action:
    """Build a new ACTION_TYPE_EARN_ITEM Action targeting a pickable `item_id`."""
    stem = _strip_prefix(item_id, "ITEM_")
    action_id = make_unique_action_id(db, f"ACTION_{stem}_OBTAIN")
    return _build_default_action(
        action_id=action_id,
        action_type=ACTION_TYPE_EARN_ITEM,
        target_item=item_id.strip(),
    )


def build_item_trigger_animation_action(
    db: GameDatabase,
    item_id: str,
    trigger_id: str,
) -> Action:
    """Build a new ACTION_TYPE_TRIGGER_ITEM_ANIMATION Action for `item_id` and `trigger_id`."""
    item_stem = _strip_prefix(item_id, "ITEM_")
    trig_stem = _strip_prefix(trigger_id, "ANIMATION_TRIGGER_")
    base_id = (
        f"ACTION_{item_stem}_ANIMATE_{trig_stem}" if trig_stem else f"ACTION_{item_stem}_ANIMATE"
    )
    action_id = make_unique_action_id(db, base_id)
    return _build_default_action(
        action_id=action_id,
        action_type=ACTION_TYPE_TRIGGER_ITEM_ANIMATION,
        target_item=item_id.strip(),
        trigger_animation=trigger_id.strip(),
    )


def build_sound_action(db: GameDatabase, sound_id: str) -> Action:
    """Build a new ACTION_TYPE_SOUND Action targeting `sound_id` (always unique via suffix)."""
    stem = _strip_prefix(sound_id, "SOUND_")
    action_id = make_unique_action_id(db, f"ACTION_{stem}_SOUND")
    return _build_default_action(
        action_id=action_id,
        action_type=ACTION_TYPE_SOUND,
        target_sound=sound_id.strip(),
    )
