"""Architectural and smoke tests verifying package structure and layer boundaries."""

import ast
import importlib
from pathlib import Path

import fifth_room_tooling
from fifth_room_tooling.config import (
    DEFAULT_MCP_HOST,
    DEFAULT_MCP_PATH,
    DEFAULT_MCP_PORT,
    AppConfig,
    get_default_config,
)

SRC_PKG_DIR = Path(__file__).resolve().parents[1] / "src" / "fifth_room_tooling"


def _imported_root_modules(directory: Path) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for py_file in directory.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    found.add((py_file.name, alias.name.split(".")[0]))
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add((py_file.name, node.module.split(".")[0]))
    return found


def test_package_version_is_defined() -> None:
    assert fifth_room_tooling.__version__ == "0.1.0"


def test_default_config_points_to_samples_and_mcp_17577() -> None:
    cfg = get_default_config()
    assert isinstance(cfg, AppConfig)
    assert cfg.samples_dir.name == "samples"
    assert cfg.samples_dir.parent.name == "data"
    assert cfg.mcp_host == DEFAULT_MCP_HOST == "127.0.0.1"
    assert cfg.mcp_port == DEFAULT_MCP_PORT == 17577
    assert cfg.mcp_path == DEFAULT_MCP_PATH == "/mcp"


def test_layer_packages_are_importable() -> None:
    for module_name in (
        "fifth_room_tooling.domain",
        "fifth_room_tooling.io",
        "fifth_room_tooling.services",
        "fifth_room_tooling.mcp_server",
        "fifth_room_tooling.ui",
    ):
        module = importlib.import_module(module_name)
        assert module is not None


def test_domain_layer_has_no_forbidden_imports() -> None:
    forbidden = {"PySide6", "openpyxl", "pandas", "pathlib", "mcp", "uvicorn"}
    for filename, root in _imported_root_modules(SRC_PKG_DIR / "domain"):
        assert root not in forbidden, f"Forbidden import '{root}' in domain/{filename}"


def test_non_ui_layers_do_not_import_pyside6() -> None:
    for layer in ("domain", "io", "services", "mcp_server"):
        for filename, root in _imported_root_modules(SRC_PKG_DIR / layer):
            assert root != "PySide6", f"Forbidden PySide6 import in {layer}/{filename}"


def test_excel_libraries_are_completely_removed_from_src() -> None:
    forbidden = {"openpyxl", "pandas"}
    for layer in ("domain", "io", "services", "mcp_server", "ui"):
        for filename, root in _imported_root_modules(SRC_PKG_DIR / layer):
            assert root not in forbidden, f"Deprecated Excel import '{root}' in {layer}/{filename}"
