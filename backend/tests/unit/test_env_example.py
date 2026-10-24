"""`.env.example` lists every key the backend reads, each with a comment above it (FR-002)."""

from pathlib import Path

from app.core.config import Settings

HERE = Path(__file__).resolve()


def find_env_example() -> Path:
    # Inside the container the file is at /app (parents[2]); on the host it is at the repository root (parents[3]).
    for folder in (HERE.parents[2], HERE.parents[3]):
        candidate = folder / ".env.example"
        if candidate.exists():
            return candidate
    raise FileNotFoundError(".env.example not found next to backend/ or in it")


def test_every_setting_is_listed_with_a_comment() -> None:
    """Each Settings field is a key in .env.example with a # comment above. Input: for example LOG_LEVEL=INFO."""
    lines = find_env_example().read_text(encoding="utf-8").splitlines()
    key_lines = {line.split("=", 1)[0]: index for index, line in enumerate(lines) if "=" in line and line[0] != "#"}

    for field in Settings.model_fields:
        key = field.upper()
        assert key in key_lines, f"{key} is missing from .env.example"
        line_above = lines[key_lines[key] - 1] if key_lines[key] > 0 else ""
        assert line_above.startswith("#"), f"{key} needs a one-line comment directly above it"
