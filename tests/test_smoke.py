"""Architectural and smoke tests verifying package structure and layer boundaries."""

import ast
import importlib
from pathlib import Path

import fifth_room_tooling
from fifth_room_tooling.config import AppConfig, get_default_config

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


def test_default_config_points_to_samples_directory() -> None:
    cfg = get_default_config()
    assert isinstance(cfg, AppConfig)
    assert cfg.samples_dir.name == "samples"
    assert cfg.samples_dir.parent.name == "data"


def test_layer_packages_are_importable() -> None:
    for module_name in (
        "fifth_room_tooling.domain",
        "fifth_room_tooling.io",
        "fifth_room_tooling.services",
        "fifth_room_tooling.ui",
    ):
        module = importlib.import_module(module_name)
        assert module is not None


def test_domain_layer_has_no_forbidden_imports() -> None:
    forbidden = {"PySide6", "openpyxl", "pandas", "pathlib"}
    for filename, root in _imported_root_modules(SRC_PKG_DIR / "domain"):
        assert root not in forbidden, f"Forbidden import '{root}' in domain/{filename}"


def test_non_ui_layers_do_not_import_pyside6() -> None:
    for layer in ("domain", "io", "services"):
        for filename, root in _imported_root_modules(SRC_PKG_DIR / layer):
            assert root != "PySide6", f"Forbidden PySide6 import in {layer}/{filename}"


def test_ui_layer_does_not_parse_excel_directly() -> None:
    forbidden = {"openpyxl", "pandas"}
    for filename, root in _imported_root_modules(SRC_PKG_DIR / "ui"):
        assert root not in forbidden, f"Forbidden Excel library '{root}' in ui/{filename}"
