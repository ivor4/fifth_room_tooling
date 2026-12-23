"""Pure service helpers for copying, validating, and pasting full table rows."""

import csv
import io
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from fifth_room_tooling.domain.models import GameDatabase
from fifth_room_tooling.services.reference_service import get_column_options

CLIPBOARD_MIME_TYPE: str = "application/x-fifthroom-rows+json"


class RowClipboardError(ValueError):
    """Raised when pasted row data cannot be parsed or violates table/catalog constraints."""


@dataclass(frozen=True)
class ColumnBinding:
    """Lightweight UI-independent description of a table column for clipboard round-trips."""

    header: str
    getter: Callable[[GameDatabase, Any], str]
    setter: Callable[[Any, str], None] | None = None

    @property
    def editable(self) -> bool:
        """Return True when the column accepts values on paste."""
        return self.setter is not None


@dataclass(frozen=True)
class SerializedRows:
    """Dual representation (human-readable TSV + structured JSON) for copied rows."""

    table_key: str
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    tsv_text: str
    json_payload: str


def serialize_rows(
    db: GameDatabase,
    table_key: str,
    columns: Sequence[ColumnBinding],
    row_objects: Sequence[Any],
) -> SerializedRows:
    """Serialize one or more domain rows into TSV text and structured JSON."""
    headers = tuple(col.header for col in columns)
    matrix: list[tuple[str, ...]] = [
        tuple(col.getter(db, row_obj) for col in columns) for row_obj in row_objects
    ]

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\n")
    for row_vals in matrix:
        writer.writerow(row_vals)
    tsv_text = buffer.getvalue().rstrip("\n")

    payload = json.dumps(
        {
            "table_key": table_key,
            "headers": list(headers),
            "rows": [list(r) for r in matrix],
        },
        ensure_ascii=False,
    )
    return SerializedRows(
        table_key=table_key,
        headers=headers,
        rows=tuple(matrix),
        tsv_text=tsv_text,
        json_payload=payload,
    )


def _extract_matrix_from_json(
    json_payload: str,
    expected_table_key: str,
) -> tuple[list[str], list[list[str]]]:
    try:
        parsed = json.loads(json_payload)
    except json.JSONDecodeError as exc:
        raise RowClipboardError("El contenido del portapapeles JSON no es válido.") from exc

    if not isinstance(parsed, dict):
        raise RowClipboardError("Formato de portapapeles no reconocido.")

    src_table = parsed.get("table_key")
    if src_table != expected_table_key:
        raise RowClipboardError(
            f"Las filas copiadas pertenecen a '{src_table}' y no se pueden pegar en "
            f"'{expected_table_key}'."
        )

    headers = parsed.get("headers")
    rows = parsed.get("rows")
    if not isinstance(headers, list) or not isinstance(rows, list) or not rows:
        raise RowClipboardError("No hay filas válidas en el portapapeles.")

    clean_headers = [str(h) for h in headers]
    clean_rows = [[str(cell) for cell in r] for r in rows if isinstance(r, list)]
    if not clean_rows:
        raise RowClipboardError("No hay filas válidas en el portapapeles.")
    return clean_headers, clean_rows


def _extract_matrix_from_tsv(
    tsv_text: str,
    columns: Sequence[ColumnBinding],
) -> tuple[list[str], list[list[str]]]:
    cleaned = tsv_text.strip("\r\n")
    if not cleaned:
        raise RowClipboardError("El portapapeles está vacío.")

    reader = csv.reader(io.StringIO(cleaned), delimiter="\t")
    raw_rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not raw_rows:
        raise RowClipboardError("No se encontraron filas con datos en el portapapeles.")

    all_headers = [col.header for col in columns]
    editable_headers = [col.header for col in columns if col.editable]

    # Skip optional header row if the first pasted line matches the table headers
    if raw_rows[0] == all_headers:
        raw_rows = raw_rows[1:]
        if not raw_rows:
            raise RowClipboardError("Solo se pegaron cabeceras sin filas de datos.")
        return all_headers, raw_rows
    if raw_rows[0] == editable_headers:
        raw_rows = raw_rows[1:]
        if not raw_rows:
            raise RowClipboardError("Solo se pegaron cabeceras sin filas de datos.")
        return editable_headers, raw_rows

    width = len(raw_rows[0])
    if any(len(r) != width for r in raw_rows):
        raise RowClipboardError("Todas las filas pegadas deben tener el mismo número de columnas.")

    if width == len(all_headers):
        return all_headers, raw_rows
    if width == len(editable_headers):
        return editable_headers, raw_rows

    raise RowClipboardError(
        f"Número de columnas incompatible al pegar: se recibieron {width}, "
        f"se esperaban {len(all_headers)} (tabla completa) o {len(editable_headers)} (editables)."
    )


def build_rows_from_clipboard(
    db: GameDatabase,
    table_key: str,
    columns: Sequence[ColumnBinding],
    default_row_factory: Callable[[GameDatabase], Any],
    *,
    json_payload: str | None = None,
    tsv_text: str | None = None,
) -> list[Any]:
    """Parse and strictly validate copied row data into fresh domain row objects."""
    if json_payload:
        headers, matrix = _extract_matrix_from_json(json_payload, table_key)
    elif tsv_text is not None:
        headers, matrix = _extract_matrix_from_tsv(tsv_text, columns)
    else:
        raise RowClipboardError("No hay datos de filas en el portapapeles.")

    col_by_header = {col.header: col for col in columns}
    unknown_headers = [h for h in headers if h not in col_by_header]
    if unknown_headers:
        raise RowClipboardError(
            f"Columnas desconocidas para '{table_key}': {', '.join(unknown_headers)}."
        )

    built_rows: list[Any] = []
    for row_num, raw_cells in enumerate(matrix, start=1):
        if len(raw_cells) != len(headers):
            raise RowClipboardError(
                f"Fila pegada #{row_num}: se esperaban {len(headers)} columnas y llegaron "
                f"{len(raw_cells)}."
            )
        row_obj = default_row_factory(db)
        for header, raw_val in zip(headers, raw_cells, strict=True):
            col = col_by_header[header]
            if col.setter is None:
                continue

            allowed_options = get_column_options(db, table_key, header)
            if allowed_options is not None and raw_val.strip() not in allowed_options:
                raise RowClipboardError(
                    f"Fila pegada #{row_num}, columna '{header}': valor {raw_val!r} no está "
                    f"permitido en el catálogo."
                )

            try:
                col.setter(row_obj, raw_val)
            except ValueError as exc:
                raise RowClipboardError(
                    f"Fila pegada #{row_num}, columna '{header}': {exc}"
                ) from exc

        built_rows.append(row_obj)

    return built_rows

