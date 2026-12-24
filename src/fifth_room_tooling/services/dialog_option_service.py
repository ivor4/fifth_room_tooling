"""Pure-Python services for editing DialogOptions, Phrases, and associated Sounds."""

import re
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass, field

from fifth_room_tooling.domain.models import GameDatabase, Phrase, Sound
from fifth_room_tooling.services.database_service import compute_insert_position

_TRAILING_NUMBER_RE = re.compile(r"^(.*?)(\d+)$")


def derive_associated_sound_id(phrase_id: str) -> str:
    """Derive the associated SOUND_ID from a PHRASE_ID (e.g. PHRASE_X_1 -> SOUND_X_1)."""
    cleaned = phrase_id.strip()
    if not cleaned:
        return ""
    if cleaned.upper().startswith("PHRASE_") and len(cleaned) > len("PHRASE_"):
        return f"SOUND_{cleaned[len('PHRASE_') :]}"
    if cleaned.upper().startswith("SOUND_"):
        return cleaned
    return f"SOUND_{cleaned}"


def sound_exists(
    db: GameDatabase,
    sound_id: str,
    *,
    extra_sound_ids: Iterable[str] = (),
) -> bool:
    """Return True if `sound_id` already exists in `db.sounds` or `extra_sound_ids`."""
    cleaned = sound_id.strip()
    if not cleaned:
        return False
    if any(s.sound_id.strip() == cleaned for s in db.sounds):
        return True
    return any(sid.strip() == cleaned for sid in extra_sound_ids)


def build_associated_sound(phrase_id: str) -> Sound:
    """Build a default Sound row associated with `phrase_id` (Effect=EFFECT_NONE, PATH=SOUND_ID)."""
    sound_id = derive_associated_sound_id(phrase_id)
    if not sound_id:
        raise ValueError("No se puede derivar un SOUND_ID a partir de un PHRASE_ID vacío.")
    return Sound(
        index=0,
        sound_id=sound_id,
        effect="EFFECT_NONE",
        path=sound_id,
    )


def suggest_next_phrase_id(
    base_phrase_id: str,
    existing_phrase_ids: Iterable[str],
) -> str:
    """Suggest the next available numbered PHRASE_ID after `base_phrase_id`.

    Examples:
        - `PHRASE_HELLO_1` -> `PHRASE_HELLO_2` (or `_3` if `_2` is taken)
        - `PHRASE_INTRO_01` -> `PHRASE_INTRO_02` (preserves zero-padding width)
        - `PHRASE_STAY` -> `PHRASE_STAY_2` (or `_3` if `_2` is taken)
    """
    existing = {pid.strip() for pid in existing_phrase_ids if pid.strip()}
    cleaned = base_phrase_id.strip() or "PHRASE_NEW_1"

    match = _TRAILING_NUMBER_RE.match(cleaned)
    if match is not None:
        prefix, num_str = match.group(1), match.group(2)
        width = len(num_str)
        next_num = int(num_str) + 1
        while True:
            candidate = f"{prefix}{next_num:0{width}d}"
            if candidate not in existing:
                return candidate
            next_num += 1

    suffix = 2
    while f"{cleaned}_{suffix}" in existing:
        suffix += 1
    return f"{cleaned}_{suffix}"


def suggest_initial_phrase_id(
    option_id: str,
    existing_phrase_ids: Iterable[str],
) -> str:
    """Suggest an initial numbered PHRASE_ID derived from a DIALOG_OPTION_ID."""
    existing = {pid.strip() for pid in existing_phrase_ids if pid.strip()}
    cleaned = option_id.strip()
    upper = cleaned.upper()
    if upper.startswith("DIALOG_OPTION_") and len(cleaned) > len("DIALOG_OPTION_"):
        stem = cleaned[len("DIALOG_OPTION_") :]
    elif upper.startswith("OPTION_") and len(cleaned) > len("OPTION_"):
        stem = cleaned[len("OPTION_") :]
    elif cleaned:
        stem = cleaned
    else:
        stem = "NEW"

    base = f"PHRASE_{stem}_1"
    if base not in existing:
        return base
    return suggest_next_phrase_id(base, existing)


def build_default_phrase(phrase_id: str, *, talker_index: int = 0) -> Phrase:
    """Construct a clean default Phrase with valid sentinel references."""
    return Phrase(
        index=0,
        phrase_id=phrase_id.strip(),
        talker_index=max(0, talker_index),
        sound_id="SOUND_NONE",
        animation_trigger_talker_1="ANIMATION_TRIGGER_ZERO",
        animation_trigger_talker_2="ANIMATION_TRIGGER_ZERO",
        animation_trigger_talker_3="ANIMATION_TRIGGER_ZERO",
        text_english="",
        text_spanish="",
    )


def clone_phrase_with_next_index(
    source: Phrase,
    existing_phrase_ids: Iterable[str],
    *,
    reset_sound_to_none: bool = True,
) -> Phrase:
    """Duplicate `source` with its numeric PHRASE_ID index incremented to the next free value."""
    cloned = deepcopy(source)
    cloned.index = 0
    cloned.phrase_id = suggest_next_phrase_id(source.phrase_id, existing_phrase_ids)
    if reset_sound_to_none:
        cloned.sound_id = "SOUND_NONE"
    return cloned


def find_parent_dialog_talkers(db: GameDatabase, option_id: str) -> tuple[str | None, list[str]]:
    """Return `(dialog_id, talker_item_ids)` for the first Dialog referencing `option_id`."""
    cleaned = option_id.strip()
    if not cleaned:
        return None, []
    for dialog in db.dialogs:
        if any(opt.strip() == cleaned for opt in dialog.option_ids):
            return dialog.dialog_id, list(dialog.talker_item_ids)
    return None, []


@dataclass
class DialogOptionEditPayload:
    """Describes an atomic DialogOption edit produced by the Dialog Option Editor."""

    option_row_index: int
    new_phrase_ids: list[str]
    new_phrases: list[Phrase] = field(default_factory=list)
    updated_phrases: dict[str, Phrase] = field(default_factory=dict)
    new_sounds: list[Sound] = field(default_factory=list)


@dataclass
class DialogOptionUndoSnapshot:
    """Snapshot required to cleanly revert an applied DialogOptionEditPayload."""

    option_row_index: int
    old_phrase_ids: list[str]
    inserted_sound_start: int
    inserted_sound_count: int
    inserted_phrase_start: int
    inserted_phrase_count: int
    previous_phrases: dict[int, Phrase]


def apply_dialog_option_edit(
    db: GameDatabase,
    payload: DialogOptionEditPayload,
) -> DialogOptionUndoSnapshot:
    """Atomically apply new sounds, new/updated phrases, and option phrase ordering to `db`."""
    if not (0 <= payload.option_row_index < len(db.dialog_options)):
        raise IndexError(f"DialogOption index out of range: {payload.option_row_index}")

    option = db.dialog_options[payload.option_row_index]
    old_phrase_ids = list(option.phrase_ids)

    # 1. Insert newly created sounds before SOUND_LAST
    existing_sound_ids = {s.sound_id.strip() for s in db.sounds}
    sounds_to_insert = [
        deepcopy(s) for s in payload.new_sounds if s.sound_id.strip() not in existing_sound_ids
    ]
    sound_pos = compute_insert_position(db, "sounds", None, before_last_sentinel=True)
    for offset, snd in enumerate(sounds_to_insert):
        db.sounds.insert(sound_pos + offset, snd)

    # 2. Update modified existing phrases in place (capturing deep copies for undo)
    previous_phrases: dict[int, Phrase] = {}
    phrase_pos_by_id = {p.phrase_id.strip(): idx for idx, p in enumerate(db.phrases)}
    for orig_id, updated in payload.updated_phrases.items():
        pos = phrase_pos_by_id.get(orig_id.strip())
        if pos is None:
            continue
        previous_phrases[pos] = deepcopy(db.phrases[pos])
        db.phrases[pos] = deepcopy(updated)

    # 3. Insert newly created phrases before PHRASE_*_LAST
    existing_phrase_ids = {p.phrase_id.strip() for p in db.phrases}
    phrases_to_insert = [
        deepcopy(p) for p in payload.new_phrases if p.phrase_id.strip() not in existing_phrase_ids
    ]
    phrase_pos = compute_insert_position(db, "phrases", None, before_last_sentinel=True)
    for offset, phr in enumerate(phrases_to_insert):
        db.phrases.insert(phrase_pos + offset, phr)

    # 4. Update DialogOption.phrase_ids (fallback to ["PHRASE_NONE"] if emptied)
    cleaned_ids = [pid.strip() for pid in payload.new_phrase_ids if pid.strip()]
    option.phrase_ids = cleaned_ids if cleaned_ids else ["PHRASE_NONE"]

    db.recalculate_derived_values()

    return DialogOptionUndoSnapshot(
        option_row_index=payload.option_row_index,
        old_phrase_ids=old_phrase_ids,
        inserted_sound_start=sound_pos,
        inserted_sound_count=len(sounds_to_insert),
        inserted_phrase_start=phrase_pos,
        inserted_phrase_count=len(phrases_to_insert),
        previous_phrases=previous_phrases,
    )


def revert_dialog_option_edit(
    db: GameDatabase,
    snapshot: DialogOptionUndoSnapshot,
) -> None:
    """Revert a previously applied DialogOptionEditPayload using its undo snapshot."""
    if 0 <= snapshot.option_row_index < len(db.dialog_options):
        db.dialog_options[snapshot.option_row_index].phrase_ids = list(snapshot.old_phrase_ids)

    if snapshot.inserted_phrase_count > 0:
        del db.phrases[
            snapshot.inserted_phrase_start : snapshot.inserted_phrase_start
            + snapshot.inserted_phrase_count
        ]

    for pos, prev_phrase in snapshot.previous_phrases.items():
        if 0 <= pos < len(db.phrases):
            db.phrases[pos] = deepcopy(prev_phrase)

    if snapshot.inserted_sound_count > 0:
        del db.sounds[
            snapshot.inserted_sound_start : snapshot.inserted_sound_start
            + snapshot.inserted_sound_count
        ]

    db.recalculate_derived_values()
