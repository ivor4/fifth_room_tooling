# Referencia de Tablas de Fifth Room (30 tablas)

Todas las claves de tabla son en **MAYÚSCULAS**. Hay **29 tablas editables** y **1 tabla derivada de solo lectura** (`EVENT_COMBIS`).

## Grupos y tablas

### Mundo e Ítems
- **`ITEMS`** (ID: `ITEM_ID`): ítems, personajes, objetos interactuables y coleccionables. Referencia a `NAMES`, `ITEM_FAMILY_TYPES`, `SPRITES`, `PREFABS`, `ACTION_CONDITIONS`.
- **`ROOMS`** (ID: `ROOM_ID`): escenas/habitaciones. **Nota**: su índice `N` empieza en `-1` (`ROOM_NONE`). Referencia a `SPRITES`, `SOUNDS`, `ITEMS`, `PREFABS`, `UNCHAIN_CONDITIONS`.

### Lógica y Acciones
- **`ACTION_CONDITIONS`** (ID: `ACTION_COND_ID`): condiciones de interacción del jugador sobre un ítem. Referencia a `EVENTS` (admite `(NOT)`), `MOMENT_TYPES`, `CHARACTER_TYPES`, `ITEMS`, `INTERACTIONS`, `ACTIONS`.
- **`UNCHAIN_CONDITIONS`** (ID: `UNCHAIN_ID`): condiciones automáticas (entrada/salida de sala o polling cada 6 s). Referencia a `EVENT_COMBIS` (`IgnoreIfEvent`), `EVENTS` (`NeededEvents`), `MOMENT_TYPES`, `ACTIONS`.
- **`ACTIONS`** (ID: `ACTION_ID`): acciones ejecutables (25 columnas; `Delay (ms)` debe ser `>= 0`). Referencia a `ACTION_TYPES`, `ITEMS`, `SPRITES`, `CHARACTER_TYPES`, `MEMENTOS`, `EVENTS`, `DECISIONS`, `MOMENT_TYPES`, `DIALOGS`, `DIALOG_OPTIONS`, `PHRASES`, `ANIMATION_TRIGGERS`, `ANIMATIONS`, `SOUNDS`, `ROOMS`, `CUSTOM_FUNCTIONS`, `CARD_GAMES`.

### Diálogos y Textos
- **`DIALOGS`** (ID: `DIALOG_ID`): conversaciones (`Talkers` → `ITEMS`, `Options` → `DIALOG_OPTIONS`).
- **`DIALOG_OPTIONS`** (ID: `DIALOG_OPTION_ID`): ramas de diálogo (`NeededEvents` → `EVENTS`, `ActionsTriggered` → `ACTIONS`, `DialogTriggered` → `DIALOGS`, `Phrases` → `PHRASES`).
- **`DECISIONS`** (ID: `DECISION_ID`): decisiones del jugador (`OPTIONS` → `DECISION_OPTIONS`).
- **`DECISION_OPTIONS`** (ID: `DECISION_OPTION_ID`): opciones de decisión (`Phrase` → `PHRASES`, `ActionsTriggered` → `ACTIONS`).
- **`NAMES`** (ID: `NAME_ID`): textos localizados de nombres (`Name_English`, `Name_Spanish`).
- **`PHRASES`** (ID: `PHRASE_ID`): líneas de texto localizado (`Text_English`, `Text_Spanish`). **Importante**: usa `%` en lugar de comas `,` dentro de los textos. `TalkerIndex` es 0-based respecto a `DIALOGS.Talkers`. Referencia a `SOUNDS` y `ANIMATION_TRIGGERS`.

### Eventos y Mementos
- **`EVENTS`** (ID: `EVENT_ID`): flags booleanos de historia/progreso.
- **`MEMENTO_PARENTS`** (ID: `MEMENTO_PARENT_ID`): grupos de mementos. La columna `Children` es **solo lectura** (derivada automáticamente de `MEMENTOS.Parent` con separador `|`).
- **`MEMENTOS`** (ID: `MEMENTO_ID`): entradas de memento (`Parent` → `MEMENTO_PARENTS`, `Phrase` → `PHRASES`).
- **`EVENT_COMBIS`** *(Solo lectura)*: derivada automáticamente desde `EVENTS` (positivos + `(NOT)`).

### Recursos
- **`SPRITES`** (ID: `SPRITE_ID`): sprites (`PATH`, `ATLAS`).
- **`SOUNDS`** (ID: `SOUND_ID`): sonidos y música (`Effect`, `PATH`).
- **`PREFABS`** (ID: `DETAIL_ID`): prefabs addressables (`PREFAB_ADDRESSABLE`).
- **`ANIMATIONS`** (ID: `ANIMATION_ID`): animaciones (`CAUSES_GAME_ANIM_MODE`).
- **`CARD_GAMES`** (ID: `CARD_GAME_ID`): minijuegos de cartas (`Useless_`).

### Arquitectura
- **`VARMAP`** (ID: `ENUM_ID`): variables globales compartidas entre módulos. Las columnas de módulos solo admiten `-`, `R`, `W`, `R E`, `W E` (como máximo 1 escritor por variable). Los tamaños `ARRAY` derivados (`EVENTS_OCCURRED`, `UNLOCKED_MEMENTO`, `UNWATCHED_PARENT_MEMENTO`, `PICKABLE_ITEM_OWNER`, `PLAYER_ACTUAL_WAYPOINT`) se recalculan solos.
- **`SERVICES`** (ID: `SERVICE_ID`): delegados de servicios entre módulos (`W` propietario, `X` invocador, `-` sin acceso).

### Tipos y Catálogos
- **`CHARACTER_TYPES`** (`CHARACTER_TYPE_ID`)
- **`ITEM_USE_ANIMATIONS`** (`ANIMATION_ID`)
- **`INTERACTIONS`** (`INTERACTION_ID`)
- **`ACTION_TYPES`** (`ACTION_TYPE_ID`)
- **`ANIMATION_TRIGGERS`** (`ANIMATION_TRIGGER_ID`, `Comment`)
- **`ITEM_FAMILY_TYPES`** (`ITEM_FAMILY_TYPE_ID`)
- **`MOMENT_TYPES`** (`MOMENT_TYPE_ID`)
- **`CUSTOM_FUNCTIONS`** (`CUSTOM_FUNCTION_ID`)

## Orden recomendado de creación de dependencias

1. Catálogos (`TYPES`), `NAMES`, `SPRITES`, `SOUNDS`, `PREFABS`, `ANIMATIONS`, `EVENTS`
2. `PHRASES` (apuntan a `SOUNDS` y `ANIMATION_TRIGGERS`)
3. `MEMENTO_PARENTS` → `MEMENTOS`
4. `ACTIONS` (o usar `quick_create_action` tras crear eventos/ítems/sonidos)
5. `DIALOG_OPTIONS` → `DIALOGS`, `DECISION_OPTIONS` → `DECISIONS`
6. `ACTION_CONDITIONS` y `UNCHAIN_CONDITIONS`
7. `ITEMS` y `ROOMS`

