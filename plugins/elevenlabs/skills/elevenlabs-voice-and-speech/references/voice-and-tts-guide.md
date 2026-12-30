# Guía de referencia: Voces, TTS y Pronunciación en ElevenLabs

## 1. Preparación del guion para mejor naturalidad

- **Puntuación expresiva:** usa comas, puntos y puntos suspensivos para controlar el ritmo natural; evita bloques largos sin pausas.
- **Números y fechas:** escribe cómo deben leerse cuando el contexto sea ambiguo (p. ej. `"veinticuatro de marzo"` o `"mil novecientos noventa y ocho"` en vez de formatos compactos ambiguos).
- **Acrónimos:** sepáralos si deben deletrearse (`"M-C-P"` o regla de alias en diccionario) o escríbelos como palabra si se pronuncian leídos (`"NASA"`).
- **Guiones multilingües:** selecciona un modelo multilingüe cuando el texto mezcle español con términos en inglés u otros idiomas.

## 2. Ajuste de parámetros de voz (cuando la herramienta los exponga)

| Parámetro | Valor bajo | Valor alto | Recomendación práctica |
| :--- | :--- | :--- | :--- |
| **Stability** | Más expresivo y variable, pero menos predecible | Más consistente y monótono | Empieza en rango medio (~0.45–0.65); baja un poco para actuación/narrativa dramática y súbelo para locución informativa. |
| **Similarity Boost** | Más flexible pero puede alejarse del timbre original | Muy fiel a la voz original (puede amplificar artefactos si la muestra es ruidosa) | Suele rendir bien en rango medio-alto (~0.70–0.85). |
| **Style** | Neutro y más rápido | Exagera el estilo del locutor (más latencia/inestabilidad) | Mantén en `0` o bajo salvo que necesites énfasis estilístico marcado. |
| **Speed** | Habla más pausada | Habla más ágil | Mantén cerca de `1.0` y haz ajustes pequeños (±0.05 a ±0.15). |

## 3. Diccionarios de pronunciación

Usa diccionarios de pronunciación cuando un término aparezca repetidamente en múltiples locuciones o agentes:

- **Alias simples:** reemplazan la grafía por una aproximación fonética legible (rápido y portátil entre idiomas).
- **Fonemas (IPA / CMU):** ideales para precisión estricta en nombres propios, terminología médica/técnica o vocabulario ficticio.
- **Verificación:** tras crear o actualizar una regla, genera una frase corta de prueba que contenga el término en contexto antes de lanzar el lote completo.

## 4. Auditoría mediante historial de voz

- Antes de volver a generar una locución ya pedida en la sesión o en días recientes, revisa el historial de voz si el usuario quiere recuperar una toma previa o comparar versiones sin gastar créditos extra.
