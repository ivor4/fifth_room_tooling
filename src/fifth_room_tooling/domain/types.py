"""Core domain value types, enums, and validation issue structures."""

from dataclasses import dataclass
from enum import StrEnum

NOT_PREFIX: str = "(NOT)"

DEFAULT_MODULE_NAMES: tuple[str, ...] = (
    "GameMaster",
    "InputMaster",
    "LevelMaster",
    "GraphicsMaster",
    "SoundMaster",
    "GameMenu",
    "DialogMaster",
    "PlayerMaster",
    "ItemMaster",
    "CardMaster",
    "GameEventMaster",
)

VARMAP_MODULE_ACCESS_VALUES: tuple[str, ...] = ("-", "R", "W", "R E", "W E")


def is_valid_varmap_access(value: str) -> bool:
    """Return True if a VARMAP module permission value belongs to the allowed enum."""
    return value.strip() in VARMAP_MODULE_ACCESS_VALUES


class NullableBool(StrEnum):
    """Three-state boolean used by Action option fields (TRUE, FALSE, NONE)."""

    TRUE = "TRUE"
    FALSE = "FALSE"
    NONE = "NONE"

    @classmethod
    def parse(cls, raw: str) -> "NullableBool":
        """Parse a raw string representation into a NullableBool."""
        normalized = raw.strip().upper()
        if normalized in ("TRUE", "FALSE", "NONE"):
            return cls(normalized)
        raise ValueError(f"Invalid NullableBool value: {raw!r}")


@dataclass
class EventRef:
    """Reference to an Event ID with an optional '(NOT)' negation prefix."""

    event_id: str
    negated: bool = False

    @classmethod
    def parse(cls, raw: str) -> "EventRef":
        """Parse an event token such as 'EVENT_FIRST' or '(NOT)EVENT_FIRST'."""
        token = raw.strip()
        if token.startswith(NOT_PREFIX):
            return cls(event_id=token[len(NOT_PREFIX) :].strip(), negated=True)
        return cls(event_id=token, negated=False)

    def format(self) -> str:
        """Render back to workbook/CSV representation."""
        if self.negated:
            return f"{NOT_PREFIX}{self.event_id}"
        return self.event_id


class ValidationSeverity(StrEnum):
    """Severity level for domain and import validation issues."""

    ERROR = "ERROR"
    WARNING = "WARNING"


@dataclass(frozen=True)
class ValidationIssue:
    """Typed diagnostic produced during workbook parsing or referential validation."""

    severity: ValidationSeverity
    code: str
    sheet: str
    table: str
    row_index: int | None
    column: str | None
    message: str

    def format_location(self) -> str:
        """Return a human-readable location string for logs and UI panels."""
        parts = [f"{self.sheet}.{self.table}"]
        if self.row_index is not None:
            parts.append(f"row={self.row_index}")
        if self.column:
            parts.append(f"col={self.column}")
        return " ".join(parts)
