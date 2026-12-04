"""Issue #7: /fetch-city-imagery input limits, timeouts and staging."""

import time

import pytest
from fastapi.testclient import TestClient

import backend.api.services as services
import backend.imagery_fetcher.sentinel_fetcher as sentinel_fetcher
from backend import settings
from backend.api.main import app
from backend.api.services import AIService
from backend.imagery_fetcher.limits import FetchTimeout, check_deadline, validate_fetch_request
from backend.runtime_layers import MANIFEST_FILENAME, valid_runtime_layers


def _square(lon, lat, size_deg):
    return {"type": "Polygon", "coordinates": [[
        [lon, lat], [lon + size_deg, lat], [lon + size_deg, lat + size_deg],
        [lon, lat + size_deg], [lon, lat],
    ]]}


SMALL = _square(77.20, 28.60, 0.01)   # ~1 km²
HUGE = _square(76.0, 28.0, 1.0)       # ~10,800 km²
WARDS = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": SMALL, "properties": {}}]}
LIMITS = dict(max_area_km2=2000, max_wards=2000, max_vertices=1_000_000)


# ---------------------------------------------------------------- validation

def test_small_city_passes_and_reports_area():
    summary = validate_fetch_request(SMALL, WARDS, **LIMITS)
    assert 0.9 < summary["area_km2"] < 1.3
    assert summary["wards"] == 1


def test_oversized_area_rejected():
    with pytest.raises(ValueError, match="km² limit"):
        validate_fetch_request(HUGE, WARDS, **LIMITS)


def test_too_many_wards_rejected():
    wards = {"type": "FeatureCollection", "features": WARDS["features"] * 3}
    with pytest.raises(ValueError, match="wards exceeds"):
        validate_fetch_request(SMALL, wards, **{**LIMITS, "max_wards": 2})


def test_too_many_vertices_rejected():
    with pytest.raises(ValueError, match="vertices"):
        validate_fetch_request(SMALL, WARDS, **{**LIMITS, "max_vertices": 5})


@pytest.mark.parametrize("boundary, message", [
    ({"type": "Point", "coordinates": [77.2, 28.6]}, "Unsupported GeoJSON type"),
    (_square(500, 28.6, 1), "longitude/latitude"),  # projected metres, not degrees
    ({"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}, "invalid"),  # bow-tie
])
def test_bad_boundaries_rejected(boundary, message):
    with pytest.raises(ValueError, match=message):
        validate_fetch_request(boundary, WARDS, **LIMITS)


def test_wards_must_be_feature_collection():
    with pytest.raises(ValueError, match="FeatureCollection"):
        validate_fetch_request(SMALL, {"type": "Feature"}, **LIMITS)


def test_real_delhi_wards_fit_the_defaults():
    import json
    from pathlib import Path

    wards = json.loads(Path("data/mcd_wards_master.geojson").read_text(encoding="utf-8"))
    boundary = _square(76.83, 28.40, 0.37)  # Delhi bounding box, ~1,450 km²
    summary = validate_fetch_request(
        boundary, wards,
        max_area_km2=settings.FETCH_MAX_AREA_KM2,
        max_wards=settings.FETCH_MAX_WARDS,
        max_vertices=settings.FETCH_MAX_VERTICES,
    )
    assert summary["wards"] == 250


# ----------------------------------------------------------------- deadline

def test_deadline_check():
    check_deadline(None, "anything")
    check_deadline(time.monotonic() + 60, "anything")
    with pytest.raises(FetchTimeout, match="before step x"):
        check_deadline(time.monotonic() - 1, "step x")


# ---------------------------------------------------------- HTTP boundaries

@pytest.fixture
def local_client(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", None)
    return TestClient(app, client=("127.0.0.1", 50000))


def test_body_over_limit_gets_413(local_client, monkeypatch):
    import backend.api.main as main
    monkeypatch.setattr(main, "FETCH_MAX_BODY_BYTES", 1024)
    response = local_client.post("/fetch-city-imagery", content=b"x" * 2048,
                                 headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert "CANOPY_FETCH_MAX_BODY_MB" in response.json()["detail"]


def test_413_carries_cors_headers(local_client, monkeypatch):
    import backend.api.main as main
    monkeypatch.setattr(main, "FETCH_MAX_BODY_BYTES", 1024)
    response = local_client.post("/fetch-city-imagery", content=b"x" * 2048,
                                 headers={"content-type": "application/json",
                                          "origin": "http://localhost:5173"})
    assert response.status_code == 413
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_oversized_area_gets_422_without_network(local_client, monkeypatch):
    monkeypatch.setattr(sentinel_fetcher, "fetch", lambda *a, **k: pytest.fail("must not fetch"))
    response = local_client.post("/fetch-city-imagery", json={"boundary": HUGE, "wards": WARDS})
    assert response.status_code == 422
    assert "km² limit" in response.json()["detail"]


def test_timeout_gets_504(local_client, monkeypatch, tmp_path):
    import backend.api.routes as routes

    def slow_fetch(*_a, **_k):
        raise FetchTimeout("City imagery fetch timed out before auxiliary layers.")

    monkeypatch.setattr(sentinel_fetcher, "fetch", slow_fetch)
    monkeypatch.setattr(routes.service, "uploads", tmp_path)  # keep the real uploads/ untouched
    response = local_client.post("/fetch-city-imagery", json={"boundary": SMALL, "wards": WARDS})
    assert response.status_code == 504


# ------------------------------------------------------------------ staging

@pytest.fixture
def service(tmp_path):
    svc = AIService()
    svc.uploads = tmp_path / "uploads"
    svc.uploads.mkdir()
    (svc.uploads / "latest.tif").write_bytes(b"previous city")
    (svc.uploads / "ndvi.tif").write_bytes(b"previous ndvi")
    (svc.uploads / "pune.tif").write_bytes(b"user's own file")
    yield svc
    if AIService._run_lock.locked():
        AIService._run_lock.release()


def test_failed_fetch_leaves_previous_files_intact(service, monkeypatch):
    def half_done_fetch(boundary, save_path, **_kwargs):
        save_path.write_bytes(b"partial")
        raise RuntimeError("No Landsat scenes")

    monkeypatch.setattr(sentinel_fetcher, "fetch", half_done_fetch)
    with pytest.raises(RuntimeError):
        service.fetch_city_imagery(SMALL, WARDS, max_cloud=30)

    assert (service.uploads / "latest.tif").read_bytes() == b"previous city"
    assert (service.uploads / "ndvi.tif").read_bytes() == b"previous ndvi"
    assert not list(service.uploads.glob(".fetch-*"))  # staging cleaned up
    assert not AIService._run_lock.locked()


def test_successful_fetch_promotes_files_and_keeps_user_files(service, monkeypatch):
    from backend.runtime_layers import write_manifest

    def good_fetch(boundary, save_path, **_kwargs):
        save_path.write_bytes(b"new city")
        (save_path.parent / "ndvi.tif").write_bytes(b"new ndvi")
        write_manifest(save_path.parent)
        return {"status": "success", "saved_path": str(save_path)}

    monkeypatch.setattr(sentinel_fetcher, "fetch", good_fetch)
    result = service.fetch_city_imagery(SMALL, WARDS, max_cloud=30)

    uploads = service.uploads
    assert (uploads / "latest.tif").read_bytes() == b"new city"
    assert (uploads / "ndvi.tif").read_bytes() == b"new ndvi"
    assert (uploads / "pune.tif").exists()                 # unrelated file kept
    assert (uploads / MANIFEST_FILENAME).exists()
    assert valid_runtime_layers(uploads) == {"ndvi.tif"}   # manifest still matches after the move
    assert result["saved_path"] == str(uploads / "latest.tif")
    assert result["limits"]["wards"] == 1
    assert not list(uploads.glob(".fetch-*"))
