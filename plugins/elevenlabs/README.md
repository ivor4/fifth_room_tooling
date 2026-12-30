# Plugin ElevenLabs para Google Antigravity

Plugin empaquetado para conectar **Google Antigravity** con el servidor MCP oficial alojado de **ElevenLabs** (`https://api.elevenlabs.io/v1/mcp`) mediante **OAuth**, sin necesidad de instalar ejecutables locales ni guardar claves API en texto plano.

Documentación oficial de ElevenLabs MCP: <https://elevenlabs.io/app/developers/mcp>

## Contenido del paquete

```text
plugin_elevenlabs/
├── plugin.json                                     # Manifiesto del plugin
├── mcp_config.json                                 # Servidor MCP remoto (Streamable HTTP + OAuth)
├── assets/
│   └── logo.svg                                    # Icono cuadrado (128x128) compatible con tema claro/oscuro
├── rules/
│   └── AGENTS.md                                   # Reglas activas de seguridad, créditos y OAuth
├── skills/
│   ├── elevenlabs-voice-and-speech/                # TTS, voces, diseño/clonación, historial y pronunciación
│   │   ├── SKILL.md
│   │   └── references/voice-and-tts-guide.md
│   ├── elevenlabs-creative-studio/                 # SFX, música, imagen/vídeo y ElevenCreative Flows
│   │   ├── SKILL.md
│   │   └── references/creative-prompting-guide.md
│   ├── elevenlabs-agents-builder/                  # ElevenAgents: creación, prompts, KB, tests y transcripciones
│   │   ├── SKILL.md
│   │   └── references/agents-checklist.md
│   └── elevenlabs-workspace-ops/                   # Cuenta, créditos, webhooks, miembros y diagnóstico MCP
│       └── SKILL.md
└── README.md
```

## Instalación en Google Antigravity

1. Copia o mueve esta carpeta al directorio global de plugins de Google Antigravity:
   - **Windows**: `%USERPROFILE%\.gemini\config\plugins\elevenlabs\`
   - **macOS / Linux**: `~/.gemini/config/plugins/elevenlabs/`
   *(También puedes dejar el nombre de carpeta `plugin_elevenlabs`, pero se recomienda renombrarla a `elevenlabs` para que coincida con `name` en `plugin.json`.)*
2. Abre o reinicia Google Antigravity y ve a **Customizations / Plugins** (o **Additional Options (...) > MCP Servers**).
3. Asegúrate de que el plugin **ElevenLabs** esté habilitado.
4. Completa el inicio de sesión **OAuth** en el navegador cuando Antigravity se conecte a `https://api.elevenlabs.io/v1/mcp` y selecciona el workspace de ElevenLabs que deseas autorizar.

## Variantes de endpoint (opcional)

Por defecto `mcp_config.json` apunta al servidor MCP completo global:

```json
{
  "mcpServers": {
    "elevenlabs": {
      "url": "https://api.elevenlabs.io/v1/mcp"
    }
  }
}
```

Si tu workspace requiere otra variante oficial, cambia únicamente el campo `url` en `mcp_config.json`:

| Variante | URL | Uso |
| :--- | :--- | :--- |
| Global completo (por defecto) | `https://api.elevenlabs.io/v1/mcp` | Herramientas creativas + ElevenAgents + workspace |
| Solo creativo (ElevenCreative) | `https://api.elevenlabs.io/v1/mcp-creative` | Solo generación creativa (voz, SFX, música, imagen/vídeo, Flows) |
| Data Residency UE (completo) | `https://api.eu.residency.elevenlabs.io/v1/mcp` | Workspaces con residencia de datos en la UE |
| Data Residency UE (creativo) | `https://api.eu.residency.elevenlabs.io/v1/mcp-creative` | Solo creativo en región UE |
| Data Residency India | `https://api.in.residency.elevenlabs.io/v1/mcp` | Workspaces con residencia de datos en India |
| Data Residency Singapur | `https://api.sg.residency.elevenlabs.io/v1/mcp` | Workspaces con residencia de datos en Singapur |

> **Nota sobre el paquete local antiguo (`elevenlabs-mcp`):** ElevenLabs depreca el servidor local `uvx elevenlabs-mcp` con `ELEVENLABS_API_KEY` en favor del servidor remoto alojado con OAuth. Usa el endpoint remoto siempre que sea posible.

## Ejemplos de uso

- *"Busca una voz masculina cálida en español en ElevenLabs y genera una locución para esta intro."*
- *"Crea un diccionario de pronunciación para los nombres propios de mi proyecto y aplícalo al generar el diálogo."*
- *"Genera 3 variaciones de efecto de sonido de puerta metálica oxidada en ElevenCreative."*
- *"Revisa las últimas transcripciones de mi agente de soporte en ElevenAgents y propón mejoras al system prompt."*
- *"Comprueba qué herramientas y permisos tiene activos mi conexión MCP de ElevenLabs."*
