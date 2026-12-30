"""Structural validation tests for the bundled Google Antigravity plugin."""

import json
from pathlib import Path

from fifth_room_tooling.config import (
    DEFAULT_MCP_HOST,
    DEFAULT_MCP_PATH,
    DEFAULT_MCP_PORT,
    DEFAULT_MCP_WEBSITE_URL,
)

PLUGIN_DIR = Path(__file__).resolve().parents[1] / "plugins" / "fifth-room-tooling"


def _parse_frontmatter(markdown_text: str) -> dict[str, str]:
    lines = markdown_text.splitlines()
    assert lines and lines[0].strip() == "---", "Missing YAML frontmatter opening delimiter"
    end_idx = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    fm_lines = lines[1:end_idx]
    parsed: dict[str, str] = {}
    current_key: str | None = None
    for line in fm_lines:
        if ":" in line and not line.startswith(" "):
            key, val = line.split(":", 1)
            current_key = key.strip()
            parsed[current_key] = val.strip()
        elif current_key is not None:
            parsed[current_key] = f"{parsed[current_key]} {line.strip()}".strip()
    return parsed


def test_antigravity_plugin_manifest_and_mcp_config_match_runtime_config() -> None:
    manifest_path = PLUGIN_DIR / "plugin.json"
    mcp_path = PLUGIN_DIR / "mcp_config.json"
    assert manifest_path.exists()
    assert mcp_path.exists()
    assert not (PLUGIN_DIR / "mcp.json").exists()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["name"] == "fifth-room-tooling"
    assert manifest["displayName"] == "Fifth Room Tooling"
    assert manifest["version"]
    assert manifest["description"]
    assert manifest["homepage"] == DEFAULT_MCP_WEBSITE_URL
    assert manifest["author"]["name"]
    assert manifest["author"]["url"].startswith("https://")
    assert manifest["repository"]["url"].startswith("https://")
    assert manifest["license"]
    assert len(manifest.get("keywords", [])) >= 3
    assert len(manifest.get("suggestedPrompts", [])) == 3

    logo_rel = manifest["logo"]
    assert logo_rel == "assets/logo.png"
    assert (PLUGIN_DIR / logo_rel).is_file()

    mcp_ref = manifest["mcpServers"]
    assert mcp_ref == "./mcp_config.json"
    assert (PLUGIN_DIR / mcp_ref).resolve() == mcp_path.resolve()

    mcp_cfg = json.loads(mcp_path.read_text(encoding="utf-8"))
    expected_url = f"http://{DEFAULT_MCP_HOST}:{DEFAULT_MCP_PORT}{DEFAULT_MCP_PATH}"
    assert mcp_cfg["mcpServers"]["fifth-room-tooling"]["url"] == expected_url


def test_antigravity_plugin_skills_rules_and_docs_are_valid() -> None:
    assert (PLUGIN_DIR / "README.md").exists()
    assert not (PLUGIN_DIR / "AGENTS.md").exists()
    assert not (PLUGIN_DIR / "rules" / "fifth-room-data-integrity.md").exists()

    rules_file = PLUGIN_DIR / "rules" / "AGENTS.md"
    assert rules_file.exists()
    rules_text = rules_file.read_text(encoding="utf-8")
    assert not rules_text.lstrip().startswith("---"), "rules/AGENTS.md should be plain markdown"
    assert "get_app_status" in rules_text
    assert "validate_database" in rules_text

    expected_skills = ("fifth-room-data-editor", "fifth-room-narrative-builder")
    for skill_name in expected_skills:
        skill_md = PLUGIN_DIR / "skills" / skill_name / "SKILL.md"
        assert skill_md.exists(), f"Missing skill file: {skill_md}"
        fm = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        assert fm.get("name") == skill_name
        assert len(fm.get("description", "")) >= 30

    assert (
        PLUGIN_DIR / "skills" / "fifth-room-data-editor" / "references" / "table-schemas.md"
    ).exists()
