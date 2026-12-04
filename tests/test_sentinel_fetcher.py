import numpy as np
import pytest
import xarray as xr

rioxarray = pytest.importorskip("rioxarray")

from backend.imagery_fetcher.sentinel_fetcher import FULL_BAND_ORDER, _stack_to_reference


ORIGIN_X, ORIGIN_Y = 500_000.0, 3_200_000.0  # UTM 43N, near Delhi
EXTENT_M = 120


def _band(resolution_m, value):
    """A single-band DataArray covering the same 120 m square at a given GSD."""
    size = EXTENT_M // resolution_m
    xs = ORIGIN_X + resolution_m * (np.arange(size) + 0.5)
    ys = ORIGIN_Y - resolution_m * (np.arange(size) + 0.5)
    da = xr.DataArray(
        np.full((1, size, size), value, dtype=np.float32),
        dims=("band", "y", "x"),
        coords={"band": [1], "y": ys, "x": xs},
    )
    return da.rio.write_crs("EPSG:32643")


def _scene():
    """Native Sentinel-2 L2A resolutions, including the 20 m SCL."""
    resolution = {
        "B01": 60, "B02": 10, "B03": 10, "B04": 10, "B05": 20, "B06": 20,
        "B07": 20, "B08": 10, "B8A": 20, "B09": 60, "B11": 20, "B12": 20, "SCL": 20,
    }
    return {name: _band(res, i + 1) for i, (name, res) in enumerate(resolution.items())}


def test_stack_uses_10m_reference_grid_even_though_b01_is_60m():
    stack, ref = _stack_to_reference(_scene())

    assert stack.shape == (13, 12, 12)  # 120 m / 10 m, not 120 m / 60 m
    res_x, res_y = ref.rio.resolution()
    assert abs(res_x) == pytest.approx(10)
    assert abs(res_y) == pytest.approx(10)


def test_band_order_matches_the_training_image():
    """Issue #16: B01..B09, B8A, B11, B12, SCL — no B10 slot."""
    stack, _ = _stack_to_reference(_scene())

    assert FULL_BAND_ORDER[10:] == ["B11", "B12", "SCL"] and "B10" not in FULL_BAND_ORDER
    assert np.all(stack[10] == 11) and np.all(stack[11] == 12)   # B11, B12 in slots 11, 12
    assert np.all(stack[12] == 13)                               # SCL last, nearest-resampled
    assert np.all(stack[FULL_BAND_ORDER.index("B01")] == 1)      # upsampled, not dropped
    assert stack.dtype == np.float32


def test_band_descriptions_match_the_training_image():
    import rasterio
    from backend.imagery_fetcher.sentinel_fetcher import BAND_DESCRIPTIONS
    from backend.settings import DATA_DIR
    path = DATA_DIR / "13-band_satellite.tif"
    if not path.exists():
        pytest.skip("training image not present")
    with rasterio.open(path) as src:
        assert tuple(src.descriptions) == BAND_DESCRIPTIONS


def test_missing_reference_band_is_reported():
    scene = _scene()
    scene["B02"] = None
    with pytest.raises(RuntimeError, match="B02"):
        _stack_to_reference(scene)


# ---------------------------------------------------------------------------
# Issues #2 / #16: the model expects L2A DN *with* the +1000 offset
# ---------------------------------------------------------------------------

from backend.imagery_fetcher.sentinel_fetcher import _boa_offset_dn, _to_training_dn


@pytest.mark.parametrize("baseline, expected", [
    ("05.11", 1000),  # current Planetary Computer scenes
    ("04.00", 1000),  # first baseline with the offset
    ("03.01", 0),     # pre-2022
    ("02.14", 0),
    (None, 1000),     # unknown: assume modern format
    ("garbage", 1000),
])
def test_boa_offset_depends_on_processing_baseline(baseline, expected):
    props = {} if baseline is None else {"s2:processing_baseline": baseline}
    assert _boa_offset_dn(props) == expected


def test_modern_scene_is_already_in_training_dn():
    stack = np.full((13, 2, 2), 1500, dtype=np.float32)
    stack[0, 0, 0] = np.nan
    assert np.array_equal(_to_training_dn(stack, 1000), stack, equal_nan=True)


def test_pre_2022_scene_gets_the_offset_added_except_scl():
    stack = np.full((13, 2, 2), 500, dtype=np.float32)
    scl = FULL_BAND_ORDER.index("SCL")
    stack[scl] = 4
    stack[0, 0, 0] = np.nan

    out = _to_training_dn(stack, 0)

    assert out[2, 1, 1] == 1500          # 0.05 reflectance -> 1500 DN, as in training
    assert np.all(out[scl] == 4)         # class codes untouched
    assert np.isnan(out[0, 0, 0])
    assert stack[2, 1, 1] == 500         # input not mutated


# ---------------------------------------------------------------------------
# Issue #16: NDVI removes the offset; uploads in another layout are rejected
# ---------------------------------------------------------------------------

def _write_stack(path, data, descriptions=None):
    import rasterio
    from rasterio.transform import from_origin
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[1], width=data.shape[2], count=13,
                       dtype="float32", crs="EPSG:32643", transform=from_origin(500_000, 3_200_000, 10, 10)) as dst:
        dst.write(data.astype("float32"))
        for i, name in enumerate(descriptions or []):
            dst.set_band_description(i + 1, name)
    return path


def test_ndvi_uses_reflectance_not_offset_dn(tmp_path):
    import rasterio
    from backend.imagery_fetcher.aux_fetcher import derive_ndvi
    data = np.full((13, 4, 4), 1000.0)
    data[3] = 1000 + 500     # red reflectance 0.05
    data[7] = 1000 + 3000    # nir reflectance 0.30
    derive_ndvi(_write_stack(tmp_path / "s.tif", data), tmp_path / "ndvi.tif")
    with rasterio.open(tmp_path / "ndvi.tif") as src:
        assert src.read(1)[0, 0] == pytest.approx((0.30 - 0.05) / (0.30 + 0.05), abs=1e-4)


def _upload_ok(path):
    import rasterio
    from backend.api.services import AIService
    with rasterio.open(path) as raster:
        AIService._check_band_layout(raster)


def test_upload_in_training_layout_is_accepted(tmp_path):
    from backend.imagery_fetcher.sentinel_fetcher import BAND_DESCRIPTIONS
    data = np.full((13, 40, 40), 2000.0); data[12] = 4
    _upload_ok(_write_stack(tmp_path / "ok.tif", data, BAND_DESCRIPTIONS))
    _upload_ok(_write_stack(tmp_path / "unnamed.tif", data))        # no descriptions: SCL values decide


def test_upload_with_b10_layout_is_rejected(tmp_path):
    names = ["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B09", "B10", "B11", "B12"]
    data = np.full((13, 40, 40), 2000.0)
    with pytest.raises(ValueError, match="training order"):
        _upload_ok(_write_stack(tmp_path / "named.tif", data, names))
    with pytest.raises(ValueError, match="SCL"):
        _upload_ok(_write_stack(tmp_path / "unnamed.tif", data))    # band 13 is reflectance
