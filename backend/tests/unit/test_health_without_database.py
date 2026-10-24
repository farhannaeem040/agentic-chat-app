"""Liveness and readiness with no database reachable (FR-003 to FR-005)."""

import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = make_settings(postgres_host="127.0.0.1", postgres_port=1)
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.mark.parametrize("path", ["/healthz", "/api/v1/healthz"])
def test_liveness_answers_without_database(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/readyz", "/api/v1/readyz"])
def test_readiness_reports_not_ready_quickly(client: TestClient, path: str) -> None:
    started = time.monotonic()
    response = client.get(path)
    elapsed = time.monotonic() - started

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"] == {"database": "unreachable"}
    # The target is 2 seconds (the database timeout); one extra second is slack for slow machines.
    assert elapsed < 3
