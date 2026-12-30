# AGENTS.md

## Contexto del proyecto
Aplicación de escritorio en Python (PySide6) con layout `src/` y empaquetado en `pyproject.toml`, orientada al flujo **CSV-first** (30 tablas `.csv` en MAYÚSCULAS + generación de archivos `.cs` ATG para Unity) e integrada con un **servidor MCP embebido en localhost (`127.0.0.1:17577/mcp`)** para Google Antigravity.

> **Nota histórica**: El soporte `.xlsx` (`openpyxl`) fue eliminado por completo tras migrar el modelo de datos a carpetas CSV.

## Entorno y comandos base
- Usa siempre el entorno virtual del proyecto (`.venv`); no instales paquetes globalmente sin confirmarlo.
- Instalación en editable: `pip install -e ".[ui,mcp,dev]"`
- Tests: `pytest`
- Lint / formato: `ruff check .` y `ruff format --check .`
- Tipado estricto: `mypy src`

## Arquitectura y límites de capas
- `src/fifth_room_tooling/domain/`: modelos de estructuras y reglas de dominio. **Prohibido** importar `PySide6`, `mcp`, `uvicorn`, `openpyxl`/`pandas` o acceder a disco.
- `src/fifth_room_tooling/io/`: lectura/exportación de `.csv` y generación de código C# ATG. Devuelve modelos de `domain/` o errores tipados. **Prohibido** importar `PySide6`.
- `src/fifth_room_tooling/services/`: casos de uso, esquemas declarativos de tablas (`table_schema_service.py`), CRUD tipado (`table_crud_service.py`) y cálculos que orquestan `io/` y `domain/`. **Prohibido** importar `PySide6`.
- `src/fifth_room_tooling/mcp_server/`: servidor MCP (Streamable HTTP con `mcp` + `uvicorn`) y protocolo `McpBackend`. **Prohibido** importar `PySide6`.
- `src/fifth_room_tooling/ui/`: componentes PySide6 (`MainWindow`, modelos Qt, diálogos, `QUndoStack`) y puente thread-safe `ui/mcp_bridge.py`. **Prohibido** ejecutar lecturas/escrituras pesadas en el hilo principal (GUI).
- `plugins/fifth-room-tooling/`: plugin completo de Google Antigravity (`plugin.json`, `mcp_config.json`, `assets/logo.png`, `rules/AGENTS.md`, `skills/`, `README.md`).
- `tests/`: pruebas unitarias y de integración con fixtures sintéticos CSV en `data/samples/minimal_valid_csv/` y `tests/conftest.py`.

## Convenciones de código
- Python 3.11+ con type hints explícitos (`mypy --strict`).
- Documenta unidades físicas en nombres, docstrings o tipos (ej. `delay_ms` en ms, polling de sala cada 6 s).
- Al modificar contratos CSV, esquemas de tabla o tools MCP, actualiza o añade pruebas de regresión en `tests/` y mantén sincronizada la documentación en `plugins/fifth-room-tooling/`.

## Reglas de trabajo para el agente
- No inventes nombres de hojas, tablas, columnas ni fórmulas que no estén en el código, en `data/samples/` o en las indicaciones del usuario.
- Propón un plan breve antes de tocar múltiples archivos o añadir dependencias.
- Tras editar código, resume los cambios y ejecuta el subconjunto relevante de `pytest`, `ruff` y `mypy`.