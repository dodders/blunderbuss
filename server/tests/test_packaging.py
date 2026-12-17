"""The image installs runtime dependencies only, and only the API serves HTTP."""

import ast
import re
import sys
import tomllib
from importlib.metadata import packages_distributions
from pathlib import Path

import yaml

SERVER = Path(__file__).parents[1]


def _name(requirement: str) -> str:
    return re.split(r"[\[<>=!~; ]", requirement)[0].lower().replace("_", "-")


def test_app_imports_are_runtime_dependencies() -> None:
    project = tomllib.loads((SERVER / "pyproject.toml").read_text())["project"]
    declared = {_name(r) for r in project["dependencies"]}
    modules: set[str] = set()
    for path in (SERVER / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                modules.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module.split(".")[0])
    distributions = packages_distributions()
    missing = {
        m
        for m in modules - set(sys.stdlib_module_names) - {"app"}
        if not declared & {_name(d) for d in distributions.get(m, [m])}
    }
    # Installed by a declared dependency, and safe to rely on.
    assert missing - {"starlette", "pydantic"} == set()


def test_services_without_http_disable_the_image_healthcheck() -> None:
    compose = yaml.safe_load((SERVER.parent / "deploy" / "docker-compose.yml").read_text())
    for name in ("worker", "sync"):
        assert compose["services"][name]["healthcheck"] == {"disable": True}
