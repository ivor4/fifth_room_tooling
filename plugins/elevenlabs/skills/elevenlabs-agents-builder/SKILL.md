---
name: elevenlabs-agents-builder
description: >-
  Use this skill when the user wants to create, inspect, configure, test, or
  iterate on ElevenLabs conversational AI agents (ElevenAgents), including
  system prompts, knowledge bases, tools, branches, tests, transcripts, and
  telephony or batch-call workflows via the ElevenLabs MCP server.
---

# ElevenLabs Agents Builder (ElevenAgents)

Procedimiento estructurado y seguro para diseñar, auditar, modificar y probar agentes conversacionales en **ElevenAgents** mediante el servidor MCP `elevenlabs`.

## Cuándo usar esta skill

- Crear un nuevo agente conversacional (voz o chat) en ElevenLabs.
- Inspeccionar o editar el `system prompt`, primer mensaje, voz, modelo LLM o ramas/versiones de un agente.
- Añadir o actualizar documentos de base de conocimiento (Knowledge Base) y herramientas vinculadas al agente.
- Revisar transcripciones, métricas, temas de conversación y costes estimados.
- Ejecutar suites de pruebas o revisar integraciones telefónicas/llamadas en lote.

## Flujo de trabajo

### 1. Inspeccionar estado actual (solo lectura primero)

1. Comprueba qué herramientas de ElevenAgents están disponibles en el servidor MCP `elevenlabs` (scopes `convai_read` y `convai_write`).
2. Lista los agentes existentes y lee la configuración actual del agente objetivo (prompt, primer mensaje, voz, idioma, base de conocimiento, herramientas y ramas si existen) antes de proponer cambios.

### 2. Diseñar o auditar los cambios

Aplica la lista de verificación de [agents-checklist.md](./references/agents-checklist.md):

- Define rol, objetivo, tono, idioma, límites claros y criterio de escalado a humano.
- Mantén el `first message` breve y natural para voz (evita párrafos largos leídos de golpe).
- Verifica que la Knowledge Base no contenga información contradictoria o desactualizada.
- Si el agente llama a herramientas externas o webhooks, valida qué acciones son de solo lectura y cuáles requieren confirmación verbal del usuario final.

### 3. Confirmar antes de publicar o modificar agentes

> **Atención:** Las escrituras sobre ElevenAgents vía MCP pueden publicarse directamente y afectar conversaciones reales.

Antes de crear/actualizar un agente, modificar su Knowledge Base, configurar webhooks o lanzar llamadas salientes/en lote:

1. Presenta un resumen conciso con el **antes y después** (o configuración inicial si es un agente nuevo).
2. Indica si el cambio afecta a una rama de borrador/pruebas o directamente al agente publicado.
3. Pide confirmación explícita al usuario antes de ejecutar la mutación.

### 4. Probar y verificar con transcripciones

1. Tras aplicar cambios aprobados, vuelve a leer la configuración del agente para confirmar que se guardó correctamente.
2. Si existen herramientas de evaluación/tests en el servidor MCP, propón ejecutar casos de prueba cubriendo el camino feliz, casos límite y consultas fuera de alcance.
3. Al auditar agentes en producción, revisa transcripciones recientes para detectar fallos de pronunciación, interrupciones, alucinaciones o latencia percibida, y traduce los hallazgos en cambios concretos y medibles.
