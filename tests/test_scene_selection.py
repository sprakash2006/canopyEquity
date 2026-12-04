"""Issue #15: scenes are chosen by coverage of the polygon, mosaicked, and
cloud-checked; Landsat LST is masked and matched to the Sentinel date."""

from types import SimpleNamespace

import numpy as np
import pytest
import xarray as xr
from shapely.geometry import box, mapping

rioxarray = pytest.importorskip("rioxarray")

from backend.imagery_fetcher import scenes
from backend.imagery_fetcher.sentinel_fetcher import FULL_BAND_ORDER, _mosaic_grid, _stack_to_reference
from backend.impact_engine import data_quality

CITY = box(77.0, 28.0, 77.2, 28.2)


def _item(item_id, date, footprint, cloud=5.0):
    return SimpleNamespace(id=item_id, geometry=mapping(footprint),
                           properties={"datetime": f"{date}T05:30:00Z", "eo:cloud_cover": cloud}, assets={})


# ---- choosing a date --------------------------------------------------------

def test_two_tiles_of_one_pass_cover_a_city_one_alone_does_not():
    west = _item("W", "2026-03-01", box(76.9, 27.9, 77.1, 28.3))
    east = _item("E", "2026-03-01", box(77.1, 27.9, 77.3, 28.3))
    assert scenes.footprint_coverage([west], CITY) == pytest.approx(0.5)
    assert scenes.footprint_coverage([west, east], CITY) == pytest.approx(1.0)


def test_least_cloudy_half_tile_no_longer_wins():
    # Old rule: least-cloudy item touching the bbox -> the 1 % half tile.
    half = _item("half", "2026-03-05", box(76.9, 27.9, 77.1, 28.3), cloud=1)
    west = _item("W", "2026-03-01", box(76.9, 27.9, 77.1, 28.3), cloud=8)
    east = _item("E", "2026-03-01", box(77.1, 27.9, 77.3, 28.3), cloud=12)

    ranked = scenes.rank_sentinel_dates([half, west, east], CITY, min_coverage=0.95)

    assert [c["date"] for c in ranked] == ["2026-03-01"]
    assert [i.id for i in ranked[0]["items"]] == ["W", "E"]   # least cloudy tile first
    assert ranked[0]["cloud"] == pytest.approx(10)


def test_no_covering_date_reports_best_coverage():
    half = _item("half", "2026-03-05", box(76.9, 27.9, 77.1, 28.3))
    assert scenes.rank_sentinel_dates([half], CITY, 0.95) == []
    assert scenes.best_footprint_coverage([half], CITY) == pytest.approx(0.5)


def test_sentinel_ties_prefer_the_recent_date():
    whole = box(76.9, 27.9, 77.3, 28.3)
    ranked = scenes.rank_sentinel_dates(
        [_item("old", "2026-01-01", whole, 5), _item("new", "2026-02-01", whole, 5)], CITY, 0.95)
    assert ranked[0]["date"] == "2026-02-01"


def test_landsat_prefers_the_date_closest_to_sentinel():
    whole = box(76.9, 27.9, 77.3, 28.3)
    items = [_item("far_clear", "2025-12-01", whole, cloud=0),
             _item("near", "2026-03-04", whole, cloud=20),
             _item("partial", "2026-03-02", box(76.9, 27.9, 77.1, 28.3), cloud=0)]
    ranked = scenes.rank_landsat_dates(items, CITY, "2026-03-01", 0.95)
    assert [c["date"] for c in ranked] == ["2026-03-04", "2025-12-01"]   # partial tile excluded
    assert ranked[0]["gap_days"] == 3 and ranked[1]["gap_days"] == 90


# ---- cloud masks ------------------------------------------------------------

def test_landsat_qa_pixel_masks_fill_cloud_cirrus_and_shadow():
    clear = 0b1_0101_0100_0000  # 21824: typical clear-land value (bits 6, 8, 10, 12)
    qa = np.array([clear, 1 << 0, 1 << 1, 1 << 2, 1 << 3, 1 << 4, np.nan], dtype=np.float32)
    assert scenes.landsat_clear_mask(qa).tolist() == [True, False, False, False, False, False, False]


def test_scl_flags_cloud_shadow_and_cirrus_only():
    scl = np.array([4, 5, 6, 3, 8, 9, 10, 1, np.nan])
    assert scenes.scl_cloud_mask(scl).tolist() == [False, False, False, True, True, True, True, True, False]


# ---- mosaicking -------------------------------------------------------------

def test_first_valid_takes_whole_pixels_from_one_tile():
    a = np.full((3, 2, 2), 1.0); a[:, 0, 0] = np.nan
    b = np.full((3, 2, 2), 2.0); b[2, 0, 0] = np.nan          # b lacks band 2 there
    out = scenes.first_valid([a, b], valid_band=0)
    assert out[:, 0, 0].tolist()[:2] == [2.0, 2.0] and np.isnan(out[2, 0, 0])
    assert np.all(out[:, 1, 1] == 1.0)


def _tile(x0, value):
    xs = x0 + 10 * (np.arange(6) + 0.5)
    ys = 3_200_000 - 10 * (np.arange(6) + 0.5)
    da = xr.DataArray(np.full((1, 6, 6), value, np.float32), dims=("band", "y", "x"),
                      coords={"band": [1], "y": ys, "x": xs})
    return da.rio.write_crs("EPSG:32643").rio.write_nodata(np.nan)


def test_two_adjacent_tiles_mosaic_onto_one_grid_without_gaps():
    left, right = _tile(500_000, 1), _tile(500_060, 2)
    grid = _mosaic_grid([left, right])
    assert grid.shape[-2:] == (6, 12)

    stacks = []
    for tile in (left, right):
        bands = {b: tile for b in FULL_BAND_ORDER}
        bands["B10"] = None
        stack, _ = _stack_to_reference(bands, ref_grid=grid)
        stacks.append(stack)
    mosaic = scenes.first_valid(stacks, valid_band=FULL_BAND_ORDER.index("B02"))
    b02 = mosaic[FULL_BAND_ORDER.index("B02")]
    assert np.all(b02[:, :6] == 1) and np.all(b02[:, 6:] == 2)


def test_polygon_pixel_coverage():
    from rasterio.transform import from_origin
    inside = scenes.polygon_pixels(mapping(box(77.0, 28.0, 77.1, 28.1)), "EPSG:4326",
                                   from_origin(77.0, 28.2, 0.01, 0.01), (20, 20))
    assert inside.sum() == 100
    data = np.ones((20, 20), bool); data[10:15] = False
    assert scenes.share(data, inside) == pytest.approx(0.5)


# ---- end to end with a fake catalogue --------------------------------------

def test_fetch_fails_clearly_when_no_date_covers_the_polygon(monkeypatch, tmp_path):
    import pystac_client
    from backend.imagery_fetcher import sentinel_fetcher

    half = _item("half", "2026-03-05", box(76.9, 27.9, 77.1, 28.3))
    catalog = SimpleNamespace(search=lambda **kw: SimpleNamespace(items=lambda: [half]))
    monkeypatch.setattr(pystac_client.Client, "open", lambda *a, **k: catalog)

    with pytest.raises(RuntimeError, match="best single date covers 50%"):
        sentinel_fetcher.fetch(mapping(CITY), save_path=tmp_path / "latest.tif", run_aux=False)
    assert not (tmp_path / "latest.tif").exists()


# ---- warnings reach the run ------------------------------------------------

def test_scene_warnings_reach_data_quality_only_for_runtime_layers():
    ranges = {n: {"constant": False, "coverage": 1.0} for n in data_quality.SCORED_LAYERS}
    sources = {n: "runtime" for n in data_quality.SCORED_LAYERS}
    w = ["lst: LST scene is 60 days from the Sentinel-2 scene"]
    assert data_quality.assess(sources, ranges, [], True, scene_warnings=w)["warnings"] == w
    base = {n: "baseline" for n in data_quality.SCORED_LAYERS}
    assert w[0] not in data_quality.assess(base, ranges, [], False, scene_warnings=w)["warnings"]


def test_aux_warnings_collects_fetched_layer_warnings():
    from backend.imagery_fetcher.aux_fetcher import aux_warnings
    results = {"lst": {"status": "fetched", "warnings": ["only 60% clear"]}, "ndvi": {"status": "derived"}}
    assert aux_warnings(results) == ["lst: only 60% clear"]


def test_uint16_tiles_mosaic_with_nan_outside_each_tile(tmp_path):
    """Regression from the live check: real tiles are uint16 with nodata 0;
    reprojecting one onto the mosaic grid must leave NaN outside it, not
    65535 that then beats the neighbouring tile."""
    import rasterio
    from rasterio.transform import from_origin
    from shapely.geometry import box as sbox
    from backend.imagery_fetcher.sentinel_fetcher import _load_clipped

    def write(path, x0, value):
        # Like the real COGs: uint16, no nodata declared, DN 0 at the tile edge.
        data = np.full((1, 6, 6), value, np.uint16)
        data[:, :, -1] = 0 if value == 1500 else value
        with rasterio.open(path, "w", driver="GTiff", height=6, width=6, count=1, dtype="uint16",
                           crs="EPSG:32643", transform=from_origin(x0, 3_200_000, 10, 10)) as dst:
            dst.write(data)

    write(tmp_path / "a.tif", 500_000, 1500)
    write(tmp_path / "b.tif", 500_050, 2500)   # overlaps a's zero edge column
    from pyproj import Transformer
    to_ll = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
    (x0, y0), (x1, y1) = to_ll.transform(500_000, 3_199_940), to_ll.transform(500_120, 3_200_000)
    polygon = sbox(x0, y0, x1, y1)

    tiles = [_load_clipped(str(tmp_path / n), polygon) for n in ("a.tif", "b.tif")]
    grid = _mosaic_grid(tiles)
    stacks = []
    for tile in tiles:
        bands = {b: tile for b in FULL_BAND_ORDER}
        bands["B10"] = None
        stacks.append(_stack_to_reference(bands, ref_grid=grid)[0])
    b02 = scenes.first_valid(stacks, valid_band=FULL_BAND_ORDER.index("B02"))[FULL_BAND_ORDER.index("B02")]
    assert np.all(np.isfinite(b02))
    assert set(np.unique(b02).tolist()) == {1500.0, 2500.0}   # no 0, no 65535
    assert np.all(b02[:, 5] == 2500)                         # a's edge filled from b
