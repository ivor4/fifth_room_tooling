---
description: Reglas de integridad de datos al editar tablas de Fifth Room a través del servidor MCP de Fifth Room Tooling.
---

# Reglas de Integridad de Datos — Fifth Room Tooling

Cuando utilices las tools MCP de `fifth-room-tooling`:

1. **Nunca asumas nombres de columnas ni IDs de catálogo**: consulta siempre `get_table_schema(table)` y `get_column_allowed_values(table, column, query=...)` antes de invocar `add_row` o `update_row`.
2. **Escape de comas en `PHRASES`**: dentro de `Text_English` y `Text_Spanish`, sustituye cualquier coma `,` por `%` (por ejemplo: `"¡Hola% amigo!"`).
3. **Sentinels intocables**: nunca elimines filas cuyo ID acabe en `_NONE`, `_LAST`, ni `LAST_VARMAP_VAL` / `LAST_SERVICE`.
4. **Orden de creación FK**: crea primero dependencias (`NAMES`, `SPRITES`, `SOUNDS`, `EVENTS`, `PHRASES`) y luego las filas dependientes (`ITEMS`, `ACTIONS`, `ACTION_CONDITIONS`, `UNCHAIN_CONDITIONS`, `DIALOG_OPTIONS`, `DIALOGS`, `ROOMS`).
5. **Borrado seguro**: antes de llamar a `delete_rows`, ejecuta `find_references(table, entity_id)` y limpia las referencias entrantes en lugar de usar `force=True` salvo que el usuario lo pida explícitamente.
6. **Verificación obligatoria**: al cerrar cualquier lote de ediciones, ejecuta `validate_database` y reporta si existen errores o advertencias antes de exportar o autogenerar C#.

