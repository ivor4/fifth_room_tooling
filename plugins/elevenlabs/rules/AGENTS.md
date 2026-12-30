# Reglas del plugin ElevenLabs

Estas reglas aplican siempre que el plugin `elevenlabs` esté activo.

## Descubrimiento dinámico de herramientas MCP

- El servidor MCP alojado de ElevenLabs (`https://api.elevenlabs.io/v1/mcp`) actualiza y amplía sus herramientas dinámicamente según los permisos OAuth otorgados al workspace.
- Nunca inventes ni asumas nombres fijos de herramientas MCP: inspecciona primero las herramientas disponibles expuestas por el servidor `elevenlabs` en la sesión actual y usa sus esquemas reales.
- Si una llamada falla por autenticación, token expirado o falta de permisos/scopes OAuth, indica al usuario que reconecte su cuenta de ElevenLabs en la configuración de MCP / Plugins de Antigravity (sin pedirle que pegue claves API en texto plano).

## Control de créditos y generaciones costosas

- Todas las operaciones creativas (TTS, diseño/clonación de voz, SFX, música, imagen y vídeo) consumen créditos del workspace de ElevenLabs autorizado por OAuth.
- Antes de ejecutar generaciones en lote (más de 3 piezas), vídeos, música larga o pruebas repetitivas de agentes, informa al usuario del alcance estimado y pide confirmación explícita.
- Reutiliza `voice_id`, diccionarios de pronunciación e historial existente antes de regenerar contenido duplicado.

## Seguridad en cambios sobre ElevenAgents y Workspace

- Las modificaciones realizadas vía MCP sobre agentes conversacionales (**ElevenAgents**), sus prompts, bases de conocimiento, herramientas, webhooks o miembros del workspace pueden publicarse o aplicarse de inmediato en producción.
- Realiza siempre primero una lectura/inspección del estado actual, muestra un resumen claro de los cambios propuestos y solicita confirmación del usuario antes de aplicar escrituras destructivas o cambios en agentes activos, webhooks o permisos de miembros.

## Consentimiento y privacidad en voces

- Antes de iniciar flujos de clonación de voz, confirma que el usuario cuenta con los derechos y el consentimiento explícito del titular de la voz.
- Nunca solicites, guardes ni imprimas claves API (`ELEVENLABS_API_KEY` / `xi-api-key`) ni tokens OAuth en archivos del proyecto ni en las respuestas.
