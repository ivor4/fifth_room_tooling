---
name: elevenlabs-workspace-ops
description: >-
  Use this skill when the user wants to inspect their ElevenLabs account or
  workspace details, audit credits or usage, manage webhooks, inspect or manage
  workspace members and groups, or diagnose ElevenLabs MCP connection and OAuth
  issues.
---

# ElevenLabs Workspace Ops & Diagnostics

Procedimiento para tareas administrativas del workspace de ElevenLabs y diagnóstico de la conexión MCP alojada (`https://api.elevenlabs.io/v1/mcp`).

## Cuándo usar esta skill

- Consultar información del usuario, suscripción o estado del workspace.
- Inspeccionar miembros del workspace, invitaciones o grupos.
- Configurar o revisar webhooks del workspace.
- Diagnosticar por qué no aparecen herramientas del servidor MCP `elevenlabs` o por qué falla la autorización OAuth.

## Flujo de trabajo

### 1. Diagnóstico de conexión MCP y OAuth

Si el usuario reporta errores de conexión o herramientas ausentes:

1. Comprueba si el servidor `elevenlabs` aparece conectado y qué herramientas expone actualmente.
2. Recuerda los puntos clave de la arquitectura oficial de ElevenLabs MCP:
   - **Endpoint global por defecto:** `https://api.elevenlabs.io/v1/mcp` (transporte Streamable HTTP).
   - **Autenticación:** OAuth en navegador (sin clave API en `mcp_config.json`).
   - **Endpoints alternativos oficiales:**
     - Solo creativo: `https://api.elevenlabs.io/v1/mcp-creative`
     - Residencia de datos UE: `https://api.eu.residency.elevenlabs.io/v1/mcp`
     - Residencia de datos India: `https://api.in.residency.elevenlabs.io/v1/mcp`
     - Residencia de datos Singapur: `https://api.sg.residency.elevenlabs.io/v1/mcp`
3. Si falta una familia concreta de herramientas (por ejemplo, agentes o gestión de miembros), verifica que:
   - No se esté usando `/v1/mcp-creative` cuando se necesitan herramientas de ElevenAgents/workspace.
   - El usuario autorizó el workspace correcto y los scopes OAuth necesarios durante el inicio de sesión (`user_read`, `convai_read`/`write`, `webhooks_write`, `workspace_members_*`, `group_members_manage`).
   - El usuario tiene permisos de rol suficientes dentro del workspace de ElevenLabs.

### 2. Operaciones de solo lectura

Para consultas sobre cuenta, historial, miembros o configuración actual:

- Invoca únicamente herramientas de lectura y devuelve un resumen estructurado (tabla o viñetas) sin exponer tokens ni datos sensibles innecesarios.

### 3. Operaciones administrativas con impacto (confirmación obligatoria)

Antes de ejecutar cualquier mutación administrativa:

- Invitar usuarios o modificar roles/permisos de miembros (`workspace_members_invite`, `workspace_members_update`).
- Añadir o quitar miembros en grupos (`group_members_manage`).
- Crear, modificar o eliminar webhooks (`webhooks_write`).

Presenta siempre el detalle exacto de la operación (usuario/correo, rol/grupo o URL/eventos del webhook) y solicita confirmación explícita antes de ejecutarla. Al finalizar, realiza una lectura posterior para confirmar el estado resultante.
