# Plan de desarrollo — Aplicación de estructuras en Python

Construye esta aplicación en **3 fases estrictas**. No avances a la siguiente fase sin que la anterior tenga criterios de aceptación cumplidos. Si falta información del `.xlsx` o de requisitos, detente y pregúntame antes de asumir.

## Fase 1: Esqueleto de aplicación (`pyproject.toml` + `src/`)
- **Objetivo:** Dejar el proyecto instalable en editable y verificable con `pytest` y linter, sin lógica de Excel ni UI.
- **Entregables:**
  - `pyproject.toml` con `[project]` (nombre del paquete, versión, Python 3.11+), `[build-system]` y grupos opcionales/dev (`excel`, `ui`, `dev`).
  - Árbol bajo `src/<paquete>/`: `config.py`, `domain/`, `io/`, `services/`, `ui/` (con `__init__.py` mínimos).
  - Estructura `tests/` y `data/samples/` (con un `README.md` breve).
- **Criterio de cierre:** Instalación editable funcional y `pytest` ejecutándose sin errores.

## Fase 2: Modelos de estructuras y lectura/validación de `.xlsx`
- **Objetivo:** Reproducir y validar la entrada de datos del Excel antiguo como modelos tipados de dominio.
- **Entregables:**
  - Contratos de entrada documentados (hojas, filas de cabecera, columnas, unidades, celdas fusionadas, filas de totales/vacías, valores nulos).
  - Modelos en `domain/` (independientes de Qt y de librerías de Excel).
  - Lector y validador en `io/` con errores tipados (nunca silenciosos).
  - Casos de uso/pipeline base en `services/`.
  - Fixtures anonimizadas en `data/samples/` y pruebas unitarias en `tests/` (casos válidos, faltantes, tipos inválidos y regresión).
- **Criterio de cierre:** `pytest` cubriendo lectura, validación y modelos sin importar `PySide6`.

## Fase 3: Interfaz gráfica con PySide6
- **Objetivo:** Construir la app de escritorio sobre `services/` y `domain/`.
- **Entregables:**
  - `QMainWindow` con flujo de carga de `.xlsx`, vista de estado/errores de validación y visualización de estructuras (tablas con `QAbstractTableModel` y/o vistas de detalle).
  - Carga en segundo plano (`QThreadPool` / `QRunnable` o worker) para no bloquear el hilo principal.
  - Punto de entrada de escritorio configurado en `pyproject.toml` (`[project.scripts]` o `python -m <paquete>`).
- **Criterio de cierre:** La app arranca, importa un `.xlsx` de muestra, muestra errores legibles si falla la validación y smoke tests básicos pasan.

## Reglas de ejecución durante el plan
- Propón primero el listado exacto de archivos a crear/modificar en la fase activa.
- No crees widgets ni lógica `PySide6` en las Fases 1 o 2.
- Tras cada lote de cambios, resume lo tocado y ejecuta el subconjunto relevante de `pytest`.