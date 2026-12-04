"""Issue #4: layers fetched for one image must never be used with another."""

import asyncio
import io

import numpy as np
import pytest
import rasterio
from fastapi import UploadFile
from rasterio.transform import from_origin

from backend.api.services import AIService
from backend.impact_engine.loader import RasterLoader
from backend.runtime_layers import (
    MANIFEST_FILENAME, clear_runtime_layers, valid_runtime_layers, write_manifest,
)


def _write_tif(path, value, bands=1, size=32):
    profile = {"driver": "GTiff", "height": size, "width": size, "count": bands,
               "dtype": "float32", "crs": "EPSG:32643",
               "transform": from_origin(679_310, 3_197_360, 10, 10)}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(np.full((bands, size, size), value, dtype=np.float32))


@pytest.fixture
def dirs(tmp_path):
    uploads, data = tmp_path / "uploads", tmp_path / "data"
    uploads.mkdir()
    data.mkdir()
    _write_tif(uploads / "latest.tif", 1.0)
    _write_tif(uploads / "ndvi.tif", 0.7)            # runtime NDVI (fetched)
    _write_tif(data / "mcd_ndvi_2022_2023.tif", 0.2)  # baseline NDVI
    return uploads, data


def _ndvi_value(uploads, data):
    loader = RasterLoader(data, upload_dir=uploads)
    with loader.load_runtime_or_baseline("ndvi.tif", "mcd_ndvi_2022_2023.tif") as raster:
        return float(raster.read(1)[0, 0])


def test_layers_with_matching_manifest_are_used(dirs):
    uploads, data = dirs
    write_manifest(uploads)
    assert valid_runtime_layers(uploads) == {"ndvi.tif"}
    assert _ndvi_value(uploads, data) == pytest.approx(0.7)


def test_layers_without_manifest_are_ignored(dirs):
    uploads, data = dirs
    assert valid_runtime_layers(uploads) == set()
    assert _ndvi_value(uploads, data) == pytest.approx(0.2)


def test_layers_for_a_different_latest_tif_are_ignored(dirs):
    uploads, data = dirs
    write_manifest(uploads)
    _write_tif(uploads / "latest.tif", 5.0)  # a new image replaced latest.tif
    assert valid_runtime_layers(uploads) == set()
    assert _ndvi_value(uploads, data) == pytest.approx(0.2)


def test_corrupt_manifest_is_ignored(dirs):
    uploads, _ = dirs
    (uploads / MANIFEST_FILENAME).write_text("{not json", encoding="utf-8")
    assert valid_runtime_layers(uploads) == set()


def test_clear_removes_layers_and_manifest_only(dirs):
    uploads, _ = dirs
    write_manifest(uploads)
    removed = clear_runtime_layers(uploads)
    assert set(removed) == {"ndvi.tif", MANIFEST_FILENAME}
    assert (uploads / "latest.tif").exists()


def test_manual_upload_clears_previous_city_layers(dirs, tmp_path):
    uploads, _ = dirs
    write_manifest(uploads)
    service = AIService()
    service.uploads = uploads

    raster = tmp_path / "new_city.tif"
    _write_tif(raster, 3.0, bands=13)
    upload = UploadFile(file=io.BytesIO(raster.read_bytes()), filename="new_city.tif")

    result = asyncio.run(service.upload(upload))

    assert set(result["cleared_runtime_layers"]) == {"ndvi.tif", MANIFEST_FILENAME}
    assert not (uploads / "ndvi.tif").exists()
    assert (uploads / "latest.tif").exists()
