# Contrato de entrada (`.xlsx`) y exportación (`.csv`) — Fifth Room

Este documento fija el contrato entre el libro Excel original del juego **Fifth Room**, los modelos de dominio en `src/fifth_room_tooling/domain/` y los archivos `.csv` generados por `src/fifth_room_tooling/io/csv_exporter.py`.

## 1. Hojas incluidas y excluidas

### Hojas excluidas del modelo de dominio
- `FN`: formularios auxiliares de creación rápida (`NewItem`, `NewRoom`, `NewDialog`, `NewMementoParent`).
- `_TODO`: registro interno de tareas del proyecto.

### Hojas de datos maestros (15 hojas, 30 tablas de dominio + 1 tabla derivada)

| Hoja Excel | Tabla(s) dentro de la hoja | Cabecera clave (`Col B`) | Archivo `.csv` exportado |
|---|---|---|---|
| `VARMAP` | Varmap | `ENUM_ID` | `VARMAP.csv` |
| `SERVICES` | Services | `SERVICE_ID` | `SERVICES.csv` |
| `ITEMS` | `Table_Items` | `ITEM_ID` | `ITEMS.csv` |
| `ACTION_CONDS` | 1) `Table_Action_Conditions` | `ACTION_COND_ID` | `ACTION_CONDITIONS.csv` |
| `ACTION_CONDS` | 2) `Table_Unchain_Conditions` | `UNCHAIN_ID` | `UNCHAIN_CONDITIONS.csv` |
| `ACTION_CONDS` | 3) `Table_Actions` | `ACTION_ID` | `ACTIONS.csv` |
| `SPRITES` | `Table_sprites` | `SPRITE_ID` | `SPRITES.csv` |
| `SOUNDS` | `Table_sounds` | `SOUND_ID` | `SOUNDS.csv` |
| `DIALOGS` | 1) `Table_Dialogs` | `DIALOG_ID` | `DIALOGS.csv` |
| `DIALOGS` | 2) `Table_Dialog_Options` | `DIALOG_OPTION_ID` | `DIALOG_OPTIONS.csv` |
| `DECISIONS` | 1) `Table_Decisions` | `DECISION_ID` | `DECISIONS.csv` |
| `DECISIONS` | 2) `Table_Decision_Options` | `DECISION_OPTION_ID` | `DECISION_OPTIONS.csv` |
| `NAMES` | `Table_Name` | `NAME_ID` | `NAMES.csv` |
| `PHRASES` | `Table_Phrases` | `PHRASE_ID` | `PHRASES.csv` |
| `ROOMS` | Rooms | `ROOM_ID` | `ROOMS.csv` |
| `TYPES` | 1) `Table_Characters` | `CHARACTER_TYPE_ID` | `CHARACTER_TYPES.csv` |
| `TYPES` | 2) Item use animations | `ANIMATION_ID` | `ITEM_USE_ANIMATIONS.csv` |
| `TYPES` | 3) `Table_Interaction` | `INTERACTION_ID` | `INTERACTIONS.csv` |
| `TYPES` | 4) `Table_Action_Type` | `ACTION_TYPE_ID` | `ACTION_TYPES.csv` |
| `TYPES` | 5) `Table_Animation_Trigger` | `ANIMATION_TRIGGER_ID` | `ANIMATION_TRIGGERS.csv` |
| `TYPES` | 6) `Table_Item_Family_Type` | `ITEM_FAMILY_TYPE_ID` | `ITEM_FAMILY_TYPES.csv` |
| `TYPES` | 7) `Table_Moment_Day` | `MOMENT_TYPE_ID` | `MOMENT_TYPES.csv` |
| `TYPES` | 8) `Table_Custom_Function` | `CUSTOM_FUNCTION_ID` | `CUSTOM_FUNCTIONS.csv` |
| `EVENTS` | 1) `Table_Events` | `EVENT_ID` | `EVENTS.csv` |
| `EVENTS` | 2) `Table_Memento_Parent` | `MEMENTO_PARENT_ID` | `MEMENTO_PARENTS.csv` |
| `EVENTS` | 3) `Table_Memento` | `MEMENTO_ID` | `MEMENTOS.csv` |
| `EVENTS` | 4) `Table_EventsCombi` *(derivada)* | `EVENT_COMBI_ID` | `EVENT_COMBIS.csv` |
| `PREFABS` | Prefabs | `DETAIL_ID` | `PREFABS.csv` |
| `ANIMATIONS` | 1) `Table_Animations` | `ANIMATION_ID` | `ANIMATIONS.csv` |
| `ANIMATIONS` | 2) `Table_CardGames` | `CARD_GAME_ID` | `CARD_GAMES.csv` |

*(Nota: la tabla auxiliar de 3 filas `TRUE / FALSE / NONE` en `TYPES!D1:E4` corresponde al enum interno `NullableBool` y no se exporta como `.csv` independiente; si el motor necesitase un `.csv` para ella, se puede añadir fácilmente — `TODO` si aplica.)*

## 2. Reglas de localización de tablas y filas

- **Tablas apiladas verticalmente:** En `ACTION_CONDS`, `DIALOGS`, `DECISIONS`, `TYPES`, `EVENTS` y `ANIMATIONS`, el lector localiza cada subtabla escaneando filas cuya columna `A` sea `"N"` y cuya columna `B` coincida con la cabecera clave esperada. La lectura de la subtabla continúa hasta encontrar una fila vacía (o el inicio de la siguiente cabecera).
- **Celdas fusionadas:** No se esperan celdas fusionadas en las 15 hojas de datos; si aparecen dentro de una tabla de datos, se emite un error de lectura.
- **Filas centinela:** Se conservan intactas (`*_NONE`, `*_LAST`, incluyendo `ROOM_NONE` con `N = -1`).
- **Recálculo de índices `N`:**
  - `ROOMS`: secuencial desde `-1` (`-1, 0, 1, ..., len - 2`).
  - Resto de tablas: secuencial desde `0` (`0, 1, ..., len - 1`).

## 3. Tipos, unidades y campos derivados

- **Unidades físicas explícitas:**
  - `Action.delay_ms` (`Delay (ms)` en `Table_Actions`): tiempo en **milisegundos** (`int >= 0`).
  - `Room.background_action_conditions_6s` (`BackgroundActionConditions (6s)` en `ROOMS`): condiciones evaluadas con un periodo de **6 segundos**.
- **Booleanos:** `TRUE` / `FALSE` (insensible a mayúsculas al leer; se exporta como `TRUE` / `FALSE`). En `VARMAP.SAVE`, se usa `Y` / `N`.
- **Booleanos nulables (`OptionBoolNullable1`, `OptionBoolNullable2`):** `TRUE`, `FALSE`, `NONE`.
- **Referencias a eventos con negación:** prefijo `(NOT)` delante del `EVENT_ID` (ej. `(NOT)EVENT_HIVE1_CHEST_OPENED`), modelado como `EventRef(event_id, negated)`.
- **Separadores de listas:**
  - Columnas de lista estándar (`Sprites`, `ActionConditions`, `NeededEvents`, `TriggeredActions`, `Talkers`, `Options`, `Phrases`, etc.): separadas por `, `.
  - `MEMENTO_PARENTS.Children`: derivado dinámicamente desde `MEMENTOS.Parent` y unido por `|` (ej. `MEMENTO_JOB_FIND_1_1|MEMENTO_JOB_FIND_1_2`). Se ignora el `Err:509` cacheado en Excel por `ArrayFormula` de Google Sheets.
- **Escape de coma en textos (`PHRASES`):** el carácter `%` en `Text_English` y `Text_Spanish` se conserva literal tanto al importar como al exportar.
- **`EVENT_COMBIS` (`Table_EventsCombi`):** no se lee del bloque `Err:509` de Excel; se deriva automáticamente en Python como `[EVENT_ID ...] + [(NOT)EVENT_ID ...]`.
- **Tamaños derivados de `VARMAP.ARRAY`:**
  - `EVENTS_OCCURRED`: `max(16, ceil(max(len(events) - 1, 0) / 64))`
  - `UNLOCKED_MEMENTO`: `max(16, ceil(max(len(mementos) - 1, 0) / 64))`
  - `UNWATCHED_PARENT_MEMENTO`: `max(16, ceil(max(len(memento_parents) - 1, 0) / 64))`
  - `PICKABLE_ITEM_OWNER`: `max(512, count(item.pickable == True))`
  - `PLAYER_ACTUAL_WAYPOINT`: `max(len(character_types) - 1, 0)`

## 4. Contrato de exportación `.csv`

- **Separador:** coma estándar (`,`) siguiendo RFC 4180 (`csv.writer` con comillas automáticas cuando un campo contiene `,`, comillas o saltos de línea).
- **Codificación:** `UTF-8` sin BOM, fin de línea `\n`.
- **Nombres de archivo:** 1 archivo `.csv` por tabla, siempre en **MAYÚSCULAS** (ver tabla de la sección 1).
- **Orden y cabeceras:** se preservan las cabeceras del Excel original, las filas centinela y los separadores internos de listas (`, ` y `|`).

