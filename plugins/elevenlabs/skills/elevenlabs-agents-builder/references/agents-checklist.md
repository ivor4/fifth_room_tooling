# Checklist de diseño y auditoría para ElevenAgents

## 1. System Prompt para agentes de voz

- **Identidad y alcance:** quién es el agente, qué puede resolver y qué está estrictamente fuera de su alcance.
- **Brevedad hablada:** instruye respuestas cortas (1–3 frases por turno), sin formato Markdown, tablas ni URLs largas difíciles de escuchar.
- **Confirmación de datos críticos:** deletrear o repetir correos, teléfonos, fechas y códigos antes de guardar o ejecutar acciones irreversibles.
- **Manejo de incertidumbre:** indicar explícitamente cómo responder cuando la información no está en la Knowledge Base (no inventar políticas ni precios).
- **Escalado y cierre:** definir cuándo transferir a un humano o cerrar la conversación cortésmente.

## 2. Primer mensaje (First Message)

- Máximo 1–2 frases claras que identifiquen al asistente e inviten al usuario a hablar.
- Coherente en idioma y registro (tú/usted) con el resto del system prompt.

## 3. Base de conocimiento (Knowledge Base)

- Fragmentos limpios, actualizados y sin contradicciones entre documentos.
- Evita volcar textos legales enormes si solo se necesitan reglas operativas resumidas.
- Si hay nombres propios o acrónimos difíciles de pronunciar, acompáñalo de un diccionario de pronunciación.

## 4. Auditoría de transcripciones y pruebas

Al revisar conversaciones reales o ejecutar pruebas, evalúa:

1. **Comprensión (ASR):** palabras mal transcritas que confunden al agente.
2. **Adherencia al prompt:** si respetó restricciones, tono e idioma.
3. **Uso de herramientas:** si invocó la herramienta correcta con los parámetros adecuados y manejó errores sin exponer detalles técnicos al usuario final.
4. **Calidad de cierre:** si resolvió la petición o escaló correctamente sin bucles repetitivos.
