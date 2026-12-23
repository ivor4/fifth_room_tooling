"""Base application configuration independent of Excel and UI layers."""

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
DEFAULT_SAMPLES_DIR: Path = PROJECT_ROOT / "data" / "samples"


@dataclass(frozen=True)
class AppConfig:
    """Runtime paths and settings for Fifth Room Tooling."""

    app_name: str = "Fifth Room Tooling"
    samples_dir: Path = DEFAULT_SAMPLES_DIR
    default_export_encoding: str = "utf-8"


def get_default_config() -> AppConfig:
    """Return the default application configuration."""
    return AppConfig()
