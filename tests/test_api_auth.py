"""Issue #6: expensive / state-changing endpoints need authentication."""

import pytest
from fastapi.testclient import TestClient

from backend import settings
from backend.api.main import app

PROTECTED = [
    ("post", "/upload"),
    ("post", "/predict"),
    ("post", "/fetch-city-imagery"),
    ("post", "/report/generate"),
    ("post", "/api/v1/upload"),
    ("post", "/api/v1/predict"),
    ("post", "/api/v1/fetch-city-imagery"),
]


def _client(host):
    # TestClient's default client host is "testclient", i.e. not loopback.
    return TestClient(app, client=(host, 50000))


@pytest.fixture
def no_key(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", None)


@pytest.fixture
def with_key(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "s3cret-test-key")


@pytest.mark.parametrize("method, path", PROTECTED)
def test_remote_client_refused_without_configured_key(no_key, method, path):
    response = getattr(_client("203.0.113.7"), method)(path)
    assert response.status_code == 403
    assert "CANOPY_API_KEY" in response.json()["detail"]


@pytest.mark.parametrize("method, path", PROTECTED)
def test_wrong_or_missing_key_rejected(with_key, method, path):
    client = _client("127.0.0.1")  # even localhost needs the key once it is set
    assert getattr(client, method)(path).status_code == 401
    assert getattr(client, method)(path, headers={"X-API-Key": "wrong"}).status_code == 401


def test_localhost_allowed_without_configured_key(no_key):
    # Auth passes, so the request reaches validation (422 = empty body).
    response = _client("127.0.0.1").post("/fetch-city-imagery", json={})
    assert response.status_code == 422


def test_ipv6_loopback_allowed_without_configured_key(no_key):
    assert _client("::1").post("/fetch-city-imagery", json={}).status_code == 422


def test_correct_key_allowed_from_anywhere(with_key):
    response = _client("203.0.113.7").post(
        "/fetch-city-imagery", json={}, headers={"X-API-Key": "s3cret-test-key"}
    )
    assert response.status_code == 422  # past auth, failed body validation


@pytest.mark.parametrize("path", ["/health", "/dashboard", "/ward-rankings", "/pipeline-status", "/report/status"])
def test_read_only_endpoints_stay_open(with_key, path):
    assert _client("203.0.113.7").get(path).status_code == 200
