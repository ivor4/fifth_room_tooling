"""Base application configuration independent of I/O and UI layers."""

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
DEFAULT_SAMPLES_DIR: Path = PROJECT_ROOT / "data" / "samples"
DEFAULT_MCP_HOST: str = "127.0.0.1"
DEFAULT_MCP_PORT: int = 17577
DEFAULT_MCP_PATH: str = "/mcp"
DEFAULT_MCP_WEBSITE_URL: str = "https://fifthroom.dev/tooling/mcp"
MCP_PORT_ENV_VAR: str = "FIFTH_ROOM_MCP_PORT"


def _resolve_mcp_port() -> int:
    raw = os.environ.get(MCP_PORT_ENV_VAR, "").strip()
    if not raw:
        return DEFAULT_MCP_PORT
    try:
        parsed = int(raw)
    except ValueError:
        return DEFAULT_MCP_PORT
    if 0 <= parsed <= 65535:
        return parsed
    return DEFAULT_MCP_PORT


@dataclass(frozen=True)
class AppConfig:
    """Runtime paths and settings for Fifth Room Tooling."""

    app_name: str = "Fifth Room Tooling"
    samples_dir: Path = DEFAULT_SAMPLES_DIR
    default_export_encoding: str = "utf-8"
    mcp_enabled: bool = True
    mcp_host: str = DEFAULT_MCP_HOST
    mcp_port: int = DEFAULT_MCP_PORT
    mcp_path: str = DEFAULT_MCP_PATH


def get_default_config() -> AppConfig:
    """Return the default application configuration (honoring FIFTH_ROOM_MCP_PORT)."""
    return AppConfig(mcp_port=_resolve_mcp_port())
