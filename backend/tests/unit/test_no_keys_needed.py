"""The backend base needs no model provider key (FR-027, NFR-TST-001)."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


def test_app_starts_without_any_provider_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The app starts and answers with no model key. Input: OPENAI_API_KEY and ANTHROPIC_API_KEY unset, GET /healthz."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    app = create_app(make_settings(postgres_host="127.0.0.1", postgres_port=1))
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
