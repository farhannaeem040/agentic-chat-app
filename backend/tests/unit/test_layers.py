"""Layer rules from the plans (001 FR-008, 002 FR-004): api/ and services/ never touch SQLAlchemy.

api/ may import app.db only for the readiness ping in api/health.py. Only app/llm/ may import a provider
package, and app/db/ never imports app.llm.
"""

import ast
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2] / "app"
# (file name, module, imported names) of the one allowed api -> db import.
ALLOWED_DB_IMPORT = ("health.py", "app.db.session", ["ping_database"])
# Packages that hold provider-specific code (002 plan, Layer Rules, rule 5).
PROVIDER_PACKAGES = {
    "langchain_ollama",
    "langchain_openai",
    "langchain_anthropic",
    "openai",
    "anthropic",
    "ollama",
    "httpx",
    "httpx2",
}


def imports_of(path: Path) -> list[tuple[str, list[str]]]:
    """(module, imported names) for every import statement in the file."""
    found: list[tuple[str, list[str]]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.extend((alias.name, []) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.module, [alias.name for alias in node.names]))
    return found


def layer_files(layer: str) -> list[Path]:
    folder = APP_DIR / layer
    return sorted(folder.rglob("*.py")) if folder.exists() else []


def test_api_and_services_never_import_sqlalchemy() -> None:
    """No file in app/api or app/services imports sqlalchemy. Input: every import statement in those folders."""
    offenders = [
        f"{path.relative_to(APP_DIR)}: {module}"
        for path in layer_files("api") + layer_files("services")
        for module, _ in imports_of(path)
        if module.split(".")[0] == "sqlalchemy"
    ]

    assert offenders == []


def test_api_imports_db_only_for_the_readiness_ping() -> None:
    """app/api imports app.db only as health.py's ping_database. Input: every app.db import under app/api."""
    offenders: list[str] = []
    for path in layer_files("api"):
        for module, names in imports_of(path):
            if not module.startswith("app.db"):
                continue
            if (path.name, module, names) == ALLOWED_DB_IMPORT:
                continue
            offenders.append(f"{path.relative_to(APP_DIR)}: {module} {names}")

    assert offenders == []


def test_only_llm_imports_provider_packages() -> None:
    """No file outside app/llm imports a provider package (FR-004). Input: every import statement under app/."""
    offenders: list[str] = []
    for path in sorted(APP_DIR.rglob("*.py")):
        if path.is_relative_to(APP_DIR / "llm"):
            continue
        for module, _ in imports_of(path):
            top_level = module.split(".")[0]
            if top_level in PROVIDER_PACKAGES:
                offenders.append(f"{path.relative_to(APP_DIR)}: {module}")

    assert offenders == []


def test_db_never_imports_llm() -> None:
    """app/db does not depend on the model-access code. Input: every import statement under app/db."""
    offenders: list[str] = []
    for path in layer_files("db"):
        for module, _ in imports_of(path):
            if module.startswith("app.llm"):
                offenders.append(f"{path.relative_to(APP_DIR)}: {module}")

    assert offenders == []
