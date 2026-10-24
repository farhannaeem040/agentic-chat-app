"""Liveness and readiness with the test database reachable (FR-003 to FR-005)."""

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("path", ["/healthz", "/api/v1/healthz"])
def test_liveness(client: TestClient, path: str) -> None:
    """Liveness answers 200 {"status": "ok"}. Input: GET /healthz and GET /api/v1/healthz."""
    response = client.get(path)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/readyz", "/api/v1/readyz"])
def test_readiness_when_database_is_up(client: TestClient, path: str) -> None:
    """Readiness answers 200 "ready" when the test database is up. Input: GET /readyz and GET /api/v1/readyz."""
    response = client.get(path)

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}
