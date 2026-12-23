# Plan de evolución UI (PySide6) — Edición, navegación y exportación

Ejecuta estos pasos **en orden estrictamente secuencial**. No avances al siguiente paso sin que el anterior tenga criterios de aceptación cumplidos. Si falta el mapa exacto de columnas/modelos que referencian otras tablas o el esquema real de `VARMAP`, detente y pregúntame antes de asumir.

## Paso 1: Comboboxes tipados en celdas y enumeración en `VARMAP`
- **Objetivo:** Acotar la edición de celdas a valores válidos del modelo referenciado y de `VARMAP`.
- **Entregables:**
  - Delegados/editores de celda (`QStyledItemDelegate`) en `ui/` que muestren un `QComboBox` para columnas/campos cuyo tipo apunte a un modelo conocido (con autocompletado o búsqueda si la lista es larga, y preservando valores heredados/inválidos marcados visualmente si existieran al cargar).
  - En `VARMAP`, selector `QComboBox` restringido exactamente a `R`, `W`, `R E`, `W E`.
  - Sincronización con el modelo subyacente (`domain/` / `services/`) y validación inmediata al confirmar el cambio.
  - Pruebas unitarias/de modelo para validación de opciones permitidas y rechazo/marcado de valores fuera de catálogo.
- **Criterio de cierre:** Editar una celda tipada o de `VARMAP` abre su combobox correspondiente, actualiza el modelo sin romper `services/` y `pytest` pasa.

## Paso 3: Copiar/pegar filas y menú contextual "Ir a..."
- **Objetivo:** Acelerar la edición tabular y la navegación cruzada entre referencias tipadas.
- **Entregables:**
  - Copiar y pegar filas completas (atajos `Ctrl+C` / `Ctrl+V` y acciones en menú contextual), respetando tipos, validación de comboboxes y deshacer/rehacer si ya existe o registrando cambios de forma atómica.
  - Menú contextual en celdas con acción **"Ir a <Modelo>: <valor>"** (habilitada solo cuando el valor apunta a un elemento tipado y existe en su tabla/registro correspondiente, p. ej. `SPRITE_BLANK`).
  - Resolución centralizada de referencias en `services/` o un índice de tablas (evitando búsquedas acopladas dentro de widgets).
- **Criterio de cierre:** Copiar/pegar filas funciona entre selecciones válidas; el menú contextual navega al registro exacto cuando existe y se deshabilita/informa si no está presente.

## Paso 4: Historial de navegación (Back / Forward estilo Visual Studio)
- **Objetivo:** Permitir retroceder y avanzar por el historial de objetos/tablas inspeccionados.
- **Entregables:**
  - Servicio/controlador de historial en `services/` o `ui/navigation.py` con pilas `back` y `forward`, deduplicación de entradas consecutivas idénticas y truncado de `forward` al navegar a un destino nuevo desde mitad del historial.
  - Botones de toolbar **Atrás** / **Adelante** con estado habilitado/deshabilitado y tooltips con el destino, más atajos de teclado habituales (`Alt+Left` / `Alt+Right` o equivalentes no conflictivos en Qt).
  - Integración tanto con el salto desde menú contextual (Paso 3) como con cambios manuales de selección/pestaña relevantes.
- **Criterio de cierre:** Viajar a `SPRITE_BLANK`, pulsar Atrás devuelve al origen y Adelante reabre `SPRITE_BLANK`, manteniendo consistencia tras recargar o cambiar de proyecto.

## Paso 5: Exportación masiva de CSV a carpeta elegida
- **Objetivo:** Exportar todas las tablas/modelos a CSV en un único lote.
- **Entregables:**
  - Botón (y acción de menú) **"Exportar todos los CSV..."** que abra `QFileDialog.getExistingDirectory`.
  - Función de exportación por lotes en `io/` o `services/` (UTF-8, delimitador/comportamiento consistente con el proyecto, nombres de archivo deterministas por tabla/modelo, sin tocar `ui/` para el formateo).
  - Ejecución en segundo plano si el volumen es grande, barra/estado de progreso y resumen final (archivos escritos, filas exportadas y errores si los hubiera).
  - Pruebas con carpeta temporal verificando todos los `.csv` generados y su contenido.
- **Criterio de cierre:** Un clic exporta todos los CSV a la carpeta elegida, informa del resultado y `pytest` valida la exportación.

## Reglas de ejecución durante este plan
- Propón primero el listado exacto de archivos a crear/modificar en el paso activo.
- Mantén la separación de capas (`domain/` e `io/` libres de `PySide6`; lógica de resolución de referencias e historial testeable sin levantar ventana).
- Tras cada paso, resume los cambios y ejecuta el subconjunto relevante de `pytest`.