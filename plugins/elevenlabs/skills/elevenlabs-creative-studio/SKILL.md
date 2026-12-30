---
name: elevenlabs-creative-studio
description: >-
  Use this skill when the user wants to generate sound effects (SFX), music,
  images, or videos, or orchestrate multi-step creative pipelines using
  ElevenCreative and Flows through the ElevenLabs MCP server.
---

# ElevenLabs Creative Studio & Flows

Flujo de trabajo para idear, generar e iterar piezas creativas —efectos de sonido (SFX), música, imágenes, vídeos y **ElevenCreative Flows**— a través del servidor MCP `elevenlabs`.

## Cuándo usar esta skill

- Generar efectos de sonido (SFX), ambientes o paisajes sonoros desde texto.
- Componer pistas musicales, jingles o música de fondo.
- Generar activos visuales (imágenes o vídeos) compatibles con el workspace de ElevenLabs.
- Encadenar varias generaciones creativas (por ejemplo, locución + SFX + música + visual) dentro de un **Flow** editable en ElevenCreative.

## Flujo de trabajo

### 1. Verificar herramientas creativas activas

Inspecciona las herramientas disponibles del servidor MCP `elevenlabs` para comprobar qué capacidades están expuestas en el workspace actual (SFX, música, imagen/vídeo, Flows, procesamiento de audio).

- Verifica que el workspace cuente con los scopes OAuth adecuados (`flows`, `image_video_generation`, `text_to_speech`, `voice_generation`).
- Nota: las piezas generadas vía MCP creativo se guardan en el workspace / Flows de ElevenLabs para que el usuario pueda revisarlas y editarlas de forma no destructiva.

### 2. Definir un brief creativo claro antes de generar

Si la petición del usuario es muy ambigua, concreta lo esencial en 1–2 preguntas breves (sin bloquear si el usuario pide "improvisa algo rápido"):

- **Para SFX:** fuente física del sonido, entorno acústico (seco, reverberante, interior/exterior), duración aproximada y si necesita ser loopeable.
- **Para música:** género, tempo/energía, instrumentación, atmósfera, duración y si es puramente instrumental o con voz.
- **Para imagen/vídeo:** estilo visual, encuadre/relación de aspecto, iluminación, movimiento de cámara (en vídeo) y duración.

Consulta [creative-prompting-guide.md](./references/creative-prompting-guide.md) para fórmulas de prompt efectivas.

### 3. Confirmar impacto en créditos

- Para **una sola pieza de audio/SFX o una imagen**, puedes proceder directamente si el brief es claro.
- Para **vídeo**, **pistas musicales largas**, **variaciones múltiples (>3)** o **Flows multi-paso**, presenta primero el plan resumido (número de generaciones y prompts) y pide confirmación antes de ejecutarlo.

### 4. Ejecutar, organizar en Flow y verificar

1. Lanza la generación usando los parámetros soportados por la herramienta MCP descubierta.
2. En producciones multi-activo (p. ej. escena con voz + ambiente + música), agrupa las generaciones en un **Flow** cuando la herramienta lo soporte para mantener todo editable y trazable.
3. Devuelve al usuario los identificadores, nombres de Flow/activos y un resumen de los prompts usados para facilitar iteraciones precisas (por ejemplo, "haz la versión 2 más grave y 3 segundos más corta").
