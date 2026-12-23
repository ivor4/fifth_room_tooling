"""Visual Studio-style Back/Forward navigation history service (UI-independent)."""

from dataclasses import dataclass

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.services.reference_service import find_row_index_by_id, get_table_ids


@dataclass(frozen=True)
class NavigationLocation:
    """Point-in-time table/record location stored in navigation history."""

    table_key: str
    row_id: str | None = None
    row_index: int | None = None

    def format_label(self) -> str:
        """Return a concise human-readable label for tooltips and status messages."""
        if self.row_id:
            return f"{self.table_key} — {self.row_id}"
        if self.row_index is not None:
            return f"{self.table_key} [fila {self.row_index + 1}]"
        return self.table_key


def _locations_equivalent(a: NavigationLocation, b: NavigationLocation) -> bool:
    if a.table_key != b.table_key:
        return False
    if a.row_id is not None and b.row_id is not None:
        return a.row_id == b.row_id
    return a.row_id == b.row_id and a.row_index == b.row_index


class NavigationHistory:
    """Back/Forward navigation stacks with deduplication and forward truncation."""

    def __init__(self, *, max_entries: int = 200) -> None:
        self._max_entries = max(1, max_entries)
        self._back_stack: list[NavigationLocation] = []
        self._current: NavigationLocation | None = None
        self._forward_stack: list[NavigationLocation] = []

    @property
    def current(self) -> NavigationLocation | None:
        """Return the active navigation location, if any."""
        return self._current

    @property
    def can_go_back(self) -> bool:
        """Return True when at least one previous location is available."""
        return bool(self._back_stack)

    @property
    def can_go_forward(self) -> bool:
        """Return True when at least one forward location is available."""
        return bool(self._forward_stack)

    @property
    def back_entries(self) -> tuple[NavigationLocation, ...]:
        """Return an immutable snapshot of the back stack (oldest -> newest)."""
        return tuple(self._back_stack)

    @property
    def forward_entries(self) -> tuple[NavigationLocation, ...]:
        """Return an immutable snapshot of the forward stack (oldest -> next)."""
        return tuple(self._forward_stack)

    def peek_back(self) -> NavigationLocation | None:
        """Inspect the location that `go_back()` would navigate to without mutating state."""
        return self._back_stack[-1] if self._back_stack else None

    def peek_forward(self) -> NavigationLocation | None:
        """Inspect the location that `go_forward()` would navigate to without mutating state."""
        return self._forward_stack[-1] if self._forward_stack else None

    def visit(self, location: NavigationLocation, *, refine_table_stub: bool = False) -> bool:
        """Record a new navigation destination.

        - Deduplicates consecutive identical locations.
        - When `refine_table_stub=True` and the current entry is the same table without a
          specific row, refines `_current` in place instead of creating a redundant stub entry.
        - Truncates `forward_stack` whenever navigating to a new destination.
        """
        if self._current is None:
            self._current = location
            return True

        if _locations_equivalent(self._current, location):
            self._current = location
            return False

        if (
            refine_table_stub
            and self._current.table_key == location.table_key
            and self._current.row_id is None
            and self._current.row_index is None
        ):
            self._current = location
            return False

        self._back_stack.append(self._current)
        if len(self._back_stack) > self._max_entries:
            del self._back_stack[0 : len(self._back_stack) - self._max_entries]
        self._current = location
        self._forward_stack.clear()
        return True

    def go_back(self) -> NavigationLocation | None:
        """Step backward one entry, pushing the current location onto the forward stack."""
        if not self._back_stack:
            return None
        if self._current is not None:
            self._forward_stack.append(self._current)
        self._current = self._back_stack.pop()
        return self._current

    def go_forward(self) -> NavigationLocation | None:
        """Step forward one entry, pushing the current location onto the back stack."""
        if not self._forward_stack:
            return None
        if self._current is not None:
            self._back_stack.append(self._current)
        self._current = self._forward_stack.pop()
        return self._current

    def clear(self) -> None:
        """Reset all history stacks and the current location."""
        self._back_stack.clear()
        self._forward_stack.clear()
        self._current = None


def resolve_location_row(db: GameDatabase, location: NavigationLocation) -> int | None:
    """Resolve a NavigationLocation to a live 0-based row index, preferring `row_id`."""
    if location.row_id:
        found = find_row_index_by_id(db, location.table_key, location.row_id)
        if found is not None:
            return found

    if location.row_index is not None:
        total = len(get_table_ids(db, location.table_key))
        if 0 <= location.row_index < total:
            return location.row_index

    return None

