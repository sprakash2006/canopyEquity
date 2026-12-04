"""Hexagon aggregation and pixel windows of the impact raster."""

import numpy as np
import rasterio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

from backend.api import impact_hex


def _client(tmp_path, monkeypatch, data):
    with rasterio.open(tmp_path / "impact_score.tif", "w", driver="GTiff", width=data.shape[1], height=data.shape[0],
                       count=1, dtype="float32", crs="EPSG:32643", transform=from_origin(370000, 2050000, 10, 10)) as dst:
        dst.write(data, 1)
    monkeypatch.setattr(impact_hex, "OUTPUT_DIR", tmp_path)
    impact_hex._hexagons.cache_clear()
    impact_hex._source_stats.cache_clear()
    app = FastAPI()
    app.include_router(impact_hex.router)
    return TestClient(app)


def test_hexagons_cover_raster_and_rank_by_mean(tmp_path, monkeypatch):
    data = np.zeros((300, 400), dtype="float32")
    data[:, 200:] = 80.0                     # east half is high impact
    client = _client(tmp_path, monkeypatch, data)
    body = client.get("/impact/hexagons").json()
    props = [f["properties"] for f in body["features"]]
    assert len(props) > 10
    assert props[0]["rank"] == 1 and props[0]["mean_score"] >= props[-1]["mean_score"]
    assert max(p["mean_score"] for p in props) == 80.0 and min(p["mean_score"] for p in props) == 0.0


def test_pixels_stay_inside_the_hexagon(tmp_path, monkeypatch):
    data = np.full((300, 400), 50.0, dtype="float32")
    data[0, 0] = np.nan
    client = _client(tmp_path, monkeypatch, data)
    hex_id = client.get("/impact/hexagons").json()["features"][0]["properties"]["id"]
    body = client.get("/impact/pixels", params={"hex": hex_id}).json()
    values = [v for row in body["values"] for v in row]
    assert len(body["values"]) == body["height"] and len(body["values"][0]) == body["width"]
    assert {v for v in values if v is not None} == {50.0}
    assert None in values                    # corners outside the hexagon are masked
    assert body["stats"]["mean_score"] == 50.0
    assert sum(b["count"] for b in body["histogram"]) == body["stats"]["pixels"]


def test_rejects_unknown_sources_and_bad_ids(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch, np.ones((50, 50), dtype="float32"))
    assert client.get("/impact/hexagons", params={"source": "../secret"}).status_code == 422
    assert client.get("/impact/pixels", params={"hex": "x"}).status_code == 422
