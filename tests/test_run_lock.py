"""Issue #3: the run lock must never stay held after a failed run setup."""

import pytest
from fastapi import HTTPException

import backend.api.services as services
from backend.api.pipeline_state import get_pipeline, reset_pipeline
from backend.api.services import AIService


@pytest.fixture
def service(tmp_path):
    svc = AIService()
    svc.uploads = tmp_path / "uploads"
    svc.runs_dir = tmp_path / "runs"
    svc.uploads.mkdir()
    svc.runs_dir.mkdir()
    (svc.uploads / "latest.tif").write_bytes(b"stand-in raster")
    svc.launched = []
    svc._launch_worker = svc.launched.append  # record instead of running the real pipeline
    reset_pipeline()
    yield svc
    # Never leak a held lock into other tests.
    if AIService._run_lock.locked():
        AIService._run_lock.release()


def _lock_is_free():
    if AIService._run_lock.acquire(blocking=False):
        AIService._run_lock.release()
        return True
    return False


def test_lock_released_when_model_metadata_fails(service, monkeypatch):
    def broken_metadata():
        raise FileNotFoundError("model_metadata.json missing")

    monkeypatch.setattr(services, "load_model_metadata", broken_metadata)

    with pytest.raises(HTTPException) as excinfo:
        service.start_prediction()

    assert excinfo.value.status_code == 500
    assert _lock_is_free()
    assert service.active_run_id is None
    assert get_pipeline()["upload"]["status"] == "failed"


def test_next_run_can_start_after_a_failed_setup(service, monkeypatch):
    monkeypatch.setattr(services, "load_model_metadata", lambda: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(HTTPException):
        service.start_prediction()

    monkeypatch.setattr(services, "load_model_metadata", lambda: {"name": "test-model"})
    result = service.start_prediction()

    assert result["status"] == "accepted"
    assert AIService._run_lock.locked()  # held until execute_prediction finishes


def test_concurrent_start_still_rejected(service, monkeypatch):
    monkeypatch.setattr(services, "load_model_metadata", lambda: {"name": "test-model"})
    service.start_prediction()

    with pytest.raises(HTTPException) as excinfo:
        service.start_prediction()

    assert excinfo.value.status_code == 409


def test_lock_released_after_pipeline_failure(service, monkeypatch):
    monkeypatch.setattr(services, "load_model_metadata", lambda: {"name": "test-model"})
    monkeypatch.setattr(services, "run_ai", lambda **_: (_ for _ in ()).throw(RuntimeError("GPU fell over")))
    service.start_prediction()

    service.execute_prediction()

    assert _lock_is_free()
    assert get_pipeline()["ai_engine"]["status"] == "failed"


# ---------------------------------------------------------------------------
# Issue #5: nothing may replace the input while a run or fetch is using it
# ---------------------------------------------------------------------------

import asyncio
import io

import numpy as np
import rasterio
from fastapi import UploadFile
from rasterio.transform import from_origin

import backend.imagery_fetcher.sentinel_fetcher as sentinel_fetcher

# ~1 km² square in Delhi: passes the #7 input limits.
SQUARE = {"type": "Polygon", "coordinates": [[[77.20, 28.60], [77.21, 28.60], [77.21, 28.61], [77.20, 28.61], [77.20, 28.60]]]}
BOUNDARY = {"type": "Feature", "geometry": SQUARE, "properties": {}}
WARDS = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": SQUARE, "properties": {}}]}


def _geotiff_upload(tmp_path):
    path = tmp_path / "new.tif"
    profile = {"driver": "GTiff", "height": 32, "width": 32, "count": 13, "dtype": "float32",
               "crs": "EPSG:32643", "transform": from_origin(679_310, 3_197_360, 10, 10)}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(np.ones((13, 32, 32), dtype=np.float32))
    return UploadFile(file=io.BytesIO(path.read_bytes()), filename="new.tif")


def test_start_prediction_launches_worker_itself(service, monkeypatch):
    monkeypatch.setattr(services, "load_model_metadata", lambda: {"name": "test-model"})
    service.start_prediction()
    assert service.launched == [service.execute_prediction]


def test_lock_released_when_worker_cannot_start(service, monkeypatch):
    monkeypatch.setattr(services, "load_model_metadata", lambda: {"name": "test-model"})

    def no_threads(_target):
        raise RuntimeError("can't start new thread")

    service._launch_worker = no_threads
    with pytest.raises(HTTPException) as excinfo:
        service.start_prediction()
    assert excinfo.value.status_code == 500
    assert _lock_is_free()


def test_upload_rejected_while_run_in_progress(service, tmp_path):
    AIService._run_lock.acquire()  # a run is going
    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(service.upload(_geotiff_upload(tmp_path)))

    assert excinfo.value.status_code == 409
    assert (service.uploads / "latest.tif").read_bytes() == b"stand-in raster"  # input untouched
    assert not list(service.uploads.glob(".*.uploading"))  # temp file cleaned up


def test_upload_works_and_frees_lock_when_idle(service, tmp_path):
    result = asyncio.run(service.upload(_geotiff_upload(tmp_path)))
    assert result["status"] == "success"
    assert _lock_is_free()


def test_fetch_rejected_while_run_in_progress(service, monkeypatch):
    called = []
    monkeypatch.setattr(sentinel_fetcher, "fetch", lambda *a, **k: called.append(1))
    AIService._run_lock.acquire()

    with pytest.raises(HTTPException) as excinfo:
        service.fetch_city_imagery(BOUNDARY, WARDS, max_cloud=30)

    assert excinfo.value.status_code == 409
    assert called == []


def test_fetch_holds_lock_and_writes_into_uploads_dir(service, monkeypatch):
    seen = {}

    def fake_fetch(boundary, save_path, max_cloud, wards_geojson, **_kwargs):
        seen["locked"] = AIService._run_lock.locked()
        seen["save_path"] = save_path
        save_path.write_bytes(b"new city")
        return {"status": "success"}

    monkeypatch.setattr(sentinel_fetcher, "fetch", fake_fetch)
    service.fetch_city_imagery(BOUNDARY, WARDS, max_cloud=30)

    assert seen["locked"] is True                      # predict/upload blocked meanwhile
    assert seen["save_path"].parent.parent == service.uploads    # staged, then promoted
    assert (service.uploads / "latest.tif").read_bytes() == b"new city"
    assert _lock_is_free()


def test_fetch_failure_releases_lock(service, monkeypatch):
    def failing_fetch(*_a, **_k):
        raise RuntimeError("No Sentinel-2 scenes found")

    monkeypatch.setattr(sentinel_fetcher, "fetch", failing_fetch)
    with pytest.raises(RuntimeError):
        service.fetch_city_imagery(BOUNDARY, WARDS, max_cloud=30)
    assert _lock_is_free()
