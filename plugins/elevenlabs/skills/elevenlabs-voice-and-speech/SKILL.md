---
name: elevenlabs-voice-and-speech
description: >-
  Use this skill when the user wants to generate speech or voiceovers (TTS) in
  ElevenLabs, browse or select voices, design or clone custom voices, manage
  pronunciation dictionaries, or review past speech history via the ElevenLabs
  MCP server.
---

# ElevenLabs Voice & Speech

Guía operativa para producir locuciones, seleccionar o diseñar voces, gestionar diccionarios de pronunciación y revisar el historial de generaciones mediante el servidor MCP `elevenlabs`.

## Cuándo usar esta skill

- Generar locuciones o diálogos con Text-to-Speech (TTS).
- Buscar voces disponibles en el workspace o en la biblioteca de ElevenLabs.
- Diseñar una voz nueva a partir de una descripción o clonar una voz con consentimiento explícito.
- Crear, consultar o actualizar diccionarios de pronunciación para términos técnicos, marcas o nombres propios.
- Revisar o recuperar generaciones anteriores del historial de voz.

## Flujo de trabajo

### 1. Inspeccionar herramientas MCP disponibles

Antes de ejecutar cualquier acción, revisa las herramientas activas expuestas por el servidor MCP `elevenlabs` relacionadas con voces, TTS, historial y diccionarios de pronunciación.

- Si faltan herramientas o aparece un error de autenticación/permisos, verifica los scopes OAuth (`text_to_speech`, `voice_generation`, `speech_history_read`, `pronunciation_dictionaries_read`, `pronunciation_dictionaries_write`) y pide al usuario reconectar OAuth si es necesario.

### 2. Resolver la voz objetivo

- **Voz existente:** lista o busca voces en el workspace/biblioteca y confirma `voice_id`, idioma, tono y estilo con el usuario si no dio un ID exacto.
- **Diseño de voz (Voice Design):** recopila edad percibida, género/timbre, acento/idioma, ritmo y emoción; genera previsualizaciones antes de guardar la voz definitiva.
- **Clonación de voz:** exige confirmación explícita de que el usuario tiene los derechos y consentimiento del titular de la voz antes de proceder.

### 3. Preparar texto y pronunciación

- Revisa siglas, números, términos extranjeros o nombres propios que puedan pronunciarse mal.
- Si hay varios términos recurrentes (por ejemplo, nombres de personajes, productos o siglas), consulta primero si ya existe un diccionario de pronunciación en el workspace o propón crear/actualizar uno antes de generar audio en serie.
- Para pautas de ajuste de parámetros, pausas, puntuación y modelos multilingües, consulta [voice-and-tts-guide.md](./references/voice-and-tts-guide.md).

### 4. Generar y validar el resultado

1. Si se van a generar más de 3 locuciones en lote, resume la lista (texto, voz, idioma) y confirma con el usuario el consumo de créditos antes de lanzar el lote.
2. Ejecuta la generación TTS usando el `voice_id` y parámetros acordados.
3. Verifica la respuesta (ID de generación, enlace/recurso o entrada en historial de voz) y compártelo claramente con el usuario.
4. Si el usuario pide ajustes (más expresividad, ritmo distinto, corregir una palabra), itera ajustando texto/puntuación, diccionario de pronunciación o parámetros de voz sin cambiar de voz innecesariamente.
