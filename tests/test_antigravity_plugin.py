"""Structural validation tests for the bundled Google Antigravity plugin."""

import json
from pathlib import Path

from fifth_room_tooling.config import DEFAULT_MCP_HOST, DEFAULT_MCP_PATH, DEFAULT_MCP_PORT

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


def test_antigravity_plugin_manifest_and_mcp_json_match_runtime_config() -> None:
    manifest_path = PLUGIN_DIR / "plugin.json"
    mcp_path = PLUGIN_DIR / "mcp.json"
    assert manifest_path.exists()
    assert mcp_path.exists()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["name"] == "fifth-room-tooling"
    assert manifest["displayName"]
    assert manifest["version"]
    assert manifest["description"]
    assert len(manifest.get("suggestedPrompts", [])) >= 2

    mcp_cfg = json.loads(mcp_path.read_text(encoding="utf-8"))
    expected_url = f"http://{DEFAULT_MCP_HOST}:{DEFAULT_MCP_PORT}{DEFAULT_MCP_PATH}"
    assert mcp_cfg["mcpServers"]["fifth-room-tooling"]["serverUrl"] == expected_url


def test_antigravity_plugin_skills_rules_and_docs_are_valid() -> None:
    assert (PLUGIN_DIR / "README.md").exists()
    assert (PLUGIN_DIR / "AGENTS.md").exists()

    rules_file = PLUGIN_DIR / "rules" / "fifth-room-data-integrity.md"
    assert rules_file.exists()
    rules_fm = _parse_frontmatter(rules_file.read_text(encoding="utf-8"))
    assert rules_fm.get("description")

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

