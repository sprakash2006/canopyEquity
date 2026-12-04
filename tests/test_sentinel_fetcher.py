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
    """Native Sentinel-2 L2A resolutions; B10 absent as in L2A."""
    resolution = {
        "B01": 60, "B02": 10, "B03": 10, "B04": 10, "B05": 20, "B06": 20,
        "B07": 20, "B08": 10, "B8A": 20, "B09": 60, "B11": 20, "B12": 20,
    }
    bands = {name: _band(res, i + 1) for i, (name, res) in enumerate(resolution.items())}
    bands["B10"] = None
    return bands


def test_stack_uses_10m_reference_grid_even_though_b01_is_60m():
    stack, ref = _stack_to_reference(_scene())

    assert stack.shape == (13, 12, 12)  # 120 m / 10 m, not 120 m / 60 m
    res_x, res_y = ref.rio.resolution()
    assert abs(res_x) == pytest.approx(10)
    assert abs(res_y) == pytest.approx(10)


def test_band_order_values_and_b10_padding():
    stack, _ = _stack_to_reference(_scene())

    assert np.all(stack[FULL_BAND_ORDER.index("B10")] == 0)
    assert np.all(stack[FULL_BAND_ORDER.index("B02")] == 2)
    assert np.all(stack[FULL_BAND_ORDER.index("B01")] == 1)  # upsampled, not dropped
    assert stack.dtype == np.float32


def test_missing_reference_band_is_reported():
    scene = _scene()
    scene["B02"] = None
    with pytest.raises(RuntimeError, match="B02"):
        _stack_to_reference(scene)


# ---------------------------------------------------------------------------
# Issue #2: L2A BOA offset (+1000 DN from processing baseline 04.00)
# ---------------------------------------------------------------------------

from backend.imagery_fetcher.sentinel_fetcher import _boa_offset_dn, _remove_boa_offset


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


def test_offset_removed_from_real_bands_only():
    stack = np.full((13, 2, 2), 1500, dtype=np.float32)
    b10 = FULL_BAND_ORDER.index("B10")
    stack[b10] = 0
    stack[0, 0, 0] = np.nan   # nodata
    stack[1, 0, 0] = 400      # darker than the offset

    out = _remove_boa_offset(stack, 1000)

    assert out[2, 1, 1] == 500          # 1500 DN -> 0.05 reflectance * 10000
    assert np.all(out[b10] == 0)        # zero placeholder untouched
    assert np.isnan(out[0, 0, 0])       # nodata preserved
    assert out[1, 0, 0] == 0            # clipped, not negative
    assert stack[2, 1, 1] == 1500       # input not mutated


def test_no_offset_leaves_stack_unchanged():
    stack = np.full((13, 2, 2), 1500, dtype=np.float32)
    assert np.array_equal(_remove_boa_offset(stack, 0), stack)
