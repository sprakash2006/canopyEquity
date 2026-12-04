"""Issue #27: NaN pixels never reach the model, and pixels without data are
written as nodata 255 instead of class 0 ("bare/other")."""

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from backend.ai_engine.exporter import GeoTIFFExporter
from backend.ai_engine.stitcher import NODATA_CLASS, Stitcher
from backend.ai_engine.tiler import RasterTiler, valid_pixels
from backend.impact_engine.align import RasterAligner

TRANSFORM = from_origin(500_000, 3_200_000, 10, 10)


def _write(path, data, dtype, nodata=None):
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[1], width=data.shape[2], count=data.shape[0],
                       dtype=dtype, crs="EPSG:32643", transform=TRANSFORM, nodata=nodata) as dst:
        dst.write(data.astype(dtype))
    return path


def test_valid_pixels_rules():
    img = np.full((13, 2, 3), 500.0, np.float32)
    img[10] = 0                 # B10 is always zero padding
    img[:, 0, 0] = 0            # all bands == nodata -> invalid
    img[4, 0, 1] = np.nan       # any NaN -> invalid
    img[3, 0, 2] = 0            # one real band at 0 -> still valid
    assert valid_pixels(img, nodata=0).tolist() == [[False, False, True], [True, True, True]]
    assert valid_pixels(img, nodata=None).tolist() == [[True, False, True], [True, True, True]]


def test_tiles_are_finite_and_empty_tiles_are_skipped(tmp_path):
    data = np.full((13, 300, 600), 800.0, np.float32)
    data[:, :, :40] = np.nan        # strip outside the polygon, inside tile 1
    data[:, :, 300:] = np.nan       # right half outside entirely
    tiler = RasterTiler(_write(tmp_path / "img.tif", data, "float32"), tile_size=256, overlap=64)
    tiles = tiler.create_tiles()

    assert all(np.isfinite(t["image"]).all() for t in tiles)
    assert tiler.valid_mask[:, :40].sum() == 0 and tiler.valid_mask[:, 40:300].all()
    assert all(t["x"] < 300 for t in tiles)          # tiles wholly in the NaN half skipped
    first = next(t for t in tiles if t["x"] == 0 and t["y"] == 0)
    assert np.all(first["image"][:, :, :40] == 0)    # filled like edge padding
    assert np.allclose(first["image"][:, :, 40:], 0.08)


def test_stitcher_marks_invalid_pixels_nodata():
    probs = np.zeros((4, 4, 4), np.float32); probs[0] = 0.9; probs[1:] = 0.1 / 3   # class 0 everywhere
    valid = np.ones((4, 4), bool); valid[:, :2] = False
    stitcher = Stitcher([{"probs": probs, "x": 0, "y": 0}], 4, 4, valid_mask=valid)
    mask = stitcher.stitch()

    assert np.all(mask[:, :2] == NODATA_CLASS) and np.all(mask[:, 2:] == 0)
    assert np.isnan(stitcher.confidence_map[:, :2]).all()
    assert np.allclose(stitcher.confidence_map[:, 2:], 0.9)


def test_bare_land_survives_alignment(tmp_path):
    """The old exporter copied the input's nodata=0 onto the class raster, so
    the impact aligner turned every bare-land (class 0) pixel into NaN."""
    reference = _write(tmp_path / "input.tif", np.ones((13, 4, 4)), "uint16", nodata=0)
    mask = np.array([[0, 1, 2, 3]] * 3 + [[NODATA_CLASS] * 4], np.uint8)
    confidence = np.full((4, 4), 0.8, np.float32); confidence[3] = np.nan

    with rasterio.open(reference) as ref:
        out = GeoTIFFExporter(mask, confidence, ref, output_path=tmp_path / "canopy_prediction.tif").export()

    with rasterio.open(out) as pred:
        assert pred.nodata == NODATA_CLASS
        with rasterio.open(_write(tmp_path / "ndvi.tif", np.zeros((1, 4, 4)), "float32")) as ndvi:
            aligned = RasterAligner({"ndvi": ndvi}).reproject_raster(pred, resampling=rasterio.enums.Resampling.nearest)
    assert aligned[:3].tolist() == [[0, 1, 2, 3]] * 3     # class 0 kept
    assert np.isnan(aligned[3]).all()                     # nodata row -> NaN

    with rasterio.open(tmp_path / "confidence.tif") as c, rasterio.open(tmp_path / "uncertainty.tif") as u:
        assert c.read(1)[3].tolist() == [-9999.0] * 4 and u.read(1)[3].tolist() == [-9999.0] * 4
        assert u.read(1)[0, 0] == pytest.approx(0.2)
