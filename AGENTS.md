# AGENTS.md

## Contexto del proyecto
Aplicación de escritorio en Python con layout `src/` y empaquetado en `pyproject.toml`.
El flujo de desarrollo es estrictamente por fases:
1. Estructura base (`pyproject.toml`, `src/`, `tests/`).
2. Modelos de estructuras y lectura/validación desde `.xlsx` (sin UI).
3. Interfaz gráfica con PySide6 sobre `services/` y `domain/`.

## Entorno y comandos base
- Usa siempre el entorno virtual del proyecto (no instales paquetes globalmente sin confirmarlo).
- Instalación en editable: `pip install -e ".[dev]"` (o el equivalente con tu gestor).
- Tests: `pytest`
- Lint / formato: `ruff check .` y `ruff format --check .`
- Tipado (si aplica): `mypy src`

## Arquitectura y límites de capas
- `src/<paquete>/domain/`: modelos de estructuras y reglas de dominio. **Prohibido** importar `PySide6`, `openpyxl`/`pandas` o acceder a disco.
- `src/<paquete>/io/`: lectura, normalización y validación de `.xlsx`. Devuelve modelos de `domain/` o errores de validación tipados.
- `src/<paquete>/services/`: casos de uso y cálculos que orquestan `io/` y `domain/`.
- `src/<paquete>/ui/`: componentes PySide6 (`QMainWindow`, modelos Qt, diálogos). **Prohibido** parsear celdas de Excel directamente ni ejecutar lecturas pesadas en el hilo principal (GUI).
- `tests/`: pruebas unitarias con fixtures en `data/samples/` (nunca depender de rutas absolutas ni archivos externos sensibles).

## Convenciones de código
- Python 3.11+ con type hints explícitos en funciones públicas.
- Documenta unidades físicas en nombres, docstrings o tipos (ej. longitudes, cargas, inercias).
- Al modificar contratos de lectura `.xlsx`, actualiza o añade pruebas de regresión en `tests/`.

## Reglas de trabajo para el agente
- Respeta la fase activa: no crees widgets ni lógica PySide6 mientras se esté cerrando el modelo o el lector `.xlsx`.
- No inventes nombres de hojas, columnas ni fórmulas si no están en el código, en `data/samples/` o en las indicaciones del usuario; pregunta o deja un `TODO` explícito.
- Propón un plan breve antes de tocar múltiples archivos o añadir dependencias.
- Tras editar código, resume los cambios y ejecuta el subconjunto relevante de `pytest`.