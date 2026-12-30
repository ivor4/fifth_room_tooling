# Guía de prompting creativo para ElevenLabs (SFX, Música, Imagen y Vídeo)

## 1. Efectos de sonido (SFX)

Estructura recomendada: **`[Acción principal] + [Material/Objeto] + [Entorno acústico] + [Dinámica/Duración]`**.

- **Bueno:** `"Heavy rusted iron door creaking open slowly in a damp stone dungeon, resonant metallic groan followed by a dull thud, subtle echo, cinematic foley, clean recording."`
- **Evitar:** `"Sonido de puerta"` (demasiado genérico; produce resultados impredecibles).
- **Consejos:**
  - Especifica `"dry studio foley"` si el sonido se mezclará luego en un motor de juego (Unity, Unreal) con reverberación propia.
  - Especifica `"seamless ambient loop"` o `"steady continuous background"` para ambientes que deban repetirse sin picos bruscos.

## 2. Música y bandas sonoras

Estructura recomendada: **`[Género/Estilo] + [Instrumentación] + [Tempo/Emoción] + [Estructura] + [Restricciones]`**.

- **Bueno:** `"Atmospheric dark mystery soundtrack, solo felt piano and subtle low cello drones, slow 72 BPM, melancholic and tense mood, sparse arrangement, instrumental only, no vocals, no percussion."`
- **Consejos:**
  - Indica explícitamente `"instrumental only, no vocals"` si no quieres canto.
  - Para música interactiva o de fondo de vídeo/podcast, pide arreglos limpios en frecuencias medias para no competir con la voz humana.

## 3. Imagen y vídeo (cuando esté disponible en el MCP)

- **Imagen:** sujeto principal, composición/encuadre, estilo artístico o fotográfico, paleta/iluminación, relación de aspecto y elementos a evitar.
- **Vídeo:** define un solo movimiento de cámara claro (p. ej. `"slow dolly in"`, `"static tripod shot"`), acción concreta y continuidad de iluminación; evita acumular demasiadas escenas en un único clip corto.

## 4. Iteración eficiente

- Conserva el prompt base exacto y cambia **una sola variable por iteración** (tempo, reverberación, intensidad o duración) para converger rápido sin malgastar créditos.
