"""Layer rules from docs/ARCHITECTURE.md and CLAUDE.md, checked on the import graph."""

import ast
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[2] / "cityfix"
THIRD_PARTY_BANNED_INNER = {
    "fastapi",
    "pydantic",
    "psycopg",
    "psycopg_pool",
    "starlette",
    "jwt",
    "argon2",
    "httpx",
    "opentelemetry",
    "logging",
    "uvicorn",
}
FORBIDDEN = {
    "domain": {"cityfix.application", "cityfix.infrastructure", "cityfix.interface"},
    "application": {"cityfix.infrastructure", "cityfix.interface"},
    "infrastructure": {"cityfix.interface"},
    "interface": set(),
}


def imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def files(layer: str):
    return sorted((PKG / layer).rglob("*.py"))


@pytest.mark.parametrize("layer", list(FORBIDDEN))
def test_inner_layers_never_import_outer_layers(layer):
    for path in files(layer):
        for name in imports(path):
            for banned in FORBIDDEN[layer]:
                assert not name.startswith(banned), f"{path.name} imports {name}"


@pytest.mark.parametrize("layer", ["domain", "application"])
def test_domain_and_application_import_no_framework_driver_jwt_or_telemetry_library(layer):
    for path in files(layer):
        for name in imports(path):
            assert name.split(".")[0] not in THIRD_PARTY_BANNED_INNER, f"{path.name} imports {name}"


def test_interface_reaches_infrastructure_only_from_the_composition_root():
    for path in files("interface"):
        uses = any(n.startswith("cityfix.infrastructure") for n in imports(path))
        assert not uses or path.name in {"main.py", "jobs.py"}, path.name


def test_the_mapbox_key_and_jwt_key_are_read_in_one_module_only():
    for path in PKG.rglob("*.py"):
        text = path.read_text()
        if path.name != "settings.py":
            assert "MAPBOX_API_KEY" not in text.replace("`", ""), path.name
            assert "JWT_SIGNING_KEY" not in text, path.name


def test_the_standard_reset_value_is_defined_in_one_place():
    hits = [p.name for p in PKG.rglob("*.py") if '"123"' in p.read_text()]
    assert hits == ["user.py"]


def test_base_scores_and_weights_are_defined_once():
    for path in PKG.rglob("*.py"):
        text = path.read_text()
        if path.name != "issue_type.py":
            assert "IssueType.POTHOLE: 5" not in text
        if path.name != "priority.py":
            assert "ESCALATION_THRESHOLD =" not in text and "AGE_DECAY_CAP =" not in text
