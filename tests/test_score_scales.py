"""Issue #13: every run records what its relative scores were scaled against."""

import json

import numpy as np
import pandas as pd
import pytest

from backend import score_scales
from backend.impact_engine.impact_score import ImpactScoreEngine
from backend.impact_engine.normalize import Normalizer
from backend.runtime_layers import runtime_scene, write_manifest
from backend.ward_engine.ranking import WardRanking


def test_normalizer_records_percentile_ranges_without_changing_output():
    rng = np.random.default_rng(0)
    lst = (25 + 20 * rng.random((100, 100))).astype(np.float32)  # 25..45 deg C
    lst[0, 0] = np.nan
    rasters = {"ndvi": rng.random((100, 100)), "lst": lst, "rainfall": rng.random((100, 100)),
               "vulnerability": rng.random((100, 100)), "landcover": np.zeros((100, 100))}

    normalizer = Normalizer()
    out = normalizer.normalize(rasters)

    p2, p98 = np.nanpercentile(lst, [2, 98])
    assert normalizer.ranges["lst"]["p2"] == pytest.approx(p2)
    assert normalizer.ranges["lst"]["p98"] == pytest.approx(p98)
    assert "deg C" in normalizer.ranges["lst"]["units"]
    # Same result as the original formula.
    expected = np.clip((np.clip(lst, p2, p98) - p2) / (p98 - p2 + 1e-8), 0, 1)
    # float32 pipeline vs float64 reference: differences are ~1e-8.
    np.testing.assert_allclose(out["lst"], expected, atol=1e-6, equal_nan=True)


def test_impact_engine_records_its_stretch():
    rng = np.random.default_rng(1)
    engine = ImpactScoreEngine()
    engine.compute({"benefit": rng.random((80, 80)), "plantability": rng.random((80, 80))})

    s = engine.stretch
    assert s["stretched"] is True
    assert 0 <= s["raw_low"] < s["raw_high"] <= 1
    assert s["percentiles"] == [2, 98] and s["sigma_px"] == 50


def test_impact_engine_with_nothing_plantable_records_no_stretch():
    engine = ImpactScoreEngine()
    engine.compute({"benefit": np.ones((5, 5)), "plantability": np.zeros((5, 5))})
    assert engine.stretch["stretched"] is False and engine.stretch["raw_low"] is None


def test_ward_ranking_records_feature_ranges():
    wards = pd.DataFrame({
        "ward_name": ["A", "B", "C"],
        "Impact_Mean": [10.0, 40.0, np.nan],
        "Impact_Max": [50.0, 90.0, 70.0],
        "Impact_Median": [8.0, 35.0, 20.0],
        "Pixel_Count": [1000, 3000, np.inf],
    })
    ranking = WardRanking(wards)
    ranking.compute()

    features = ranking.scales["features"]
    assert features["Impact_Mean"] == {"min": 0.0, "max": 40.0}   # NaN counted as 0, as in scoring
    assert features["Impact_Max"] == {"min": 50.0, "max": 90.0}
    assert features["Pixel_Count"]["max"] == 3000.0               # inf dropped, as in scoring
    assert sum(ranking.scales["composite_weights"].values()) == pytest.approx(1.0)


def test_record_file_starts_fresh_and_merges_sections(tmp_path):
    score_scales.start(tmp_path)
    score_scales.add("inputs", {"lst": {"p2": np.float32(28.5), "p98": float("nan")}}, tmp_path)
    score_scales.add("impact_score", {"raw_low": np.float64(0.1)}, tmp_path)

    record = json.loads((tmp_path / "score_scales.json").read_text(encoding="utf-8"))
    assert record["scale"] == "relative_to_this_run" and "Do not compare" in record["note"]
    assert record["inputs"]["lst"] == {"p2": 28.5, "p98": None}   # numpy -> float, NaN -> null
    assert record["impact_score"]["raw_low"] == pytest.approx(0.1)

    score_scales.start(tmp_path)  # next run
    assert "inputs" not in json.loads((tmp_path / "score_scales.json").read_text(encoding="utf-8"))


def test_uvi_reports_its_city_relative_ranges(tmp_path):
    from tests.test_vulnerability import test_builds_uvi_from_all_four_census_indicators  # noqa: F401
    import rasterio
    from rasterio.transform import from_origin
    from backend.imagery_fetcher.vulnerability import build_vulnerability_raster

    reference = tmp_path / "ref.tif"
    with rasterio.open(reference, "w", driver="GTiff", height=20, width=20, count=1, dtype="float32",
                       crs="EPSG:4326", transform=from_origin(77.0, 29.0, 0.01, 0.01)) as dst:
        dst.write(np.zeros((1, 20, 20), dtype=np.float32))
    square = lambda x0: {"type": "Polygon", "coordinates": [[[x0, 28.9], [x0 + 0.1, 28.9], [x0 + 0.1, 29.0], [x0, 29.0], [x0, 28.9]]]}
    wards = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": square(77.0), "properties": {"total_population": 100, "slum_households": 10,
         "literate_population": 90, "total_households": 25, "households_piped_water_premises": 24}},
        {"type": "Feature", "geometry": square(77.1), "properties": {"total_population": 200, "slum_households": 80,
         "literate_population": 80, "total_households": 80, "households_piped_water_premises": 20}},
    ]}

    result = build_vulnerability_raster(wards, reference, tmp_path / "uvi.tif")

    assert result["scale"] == "relative_to_these_wards"
    illiteracy = result["normalisation"]["illiteracy_share"]
    assert illiteracy["min"] == pytest.approx(0.1) and illiteracy["max"] == pytest.approx(0.6)


def test_uvi_ranges_reach_the_run_only_with_a_matching_manifest(tmp_path):
    (tmp_path / "latest.tif").write_bytes(b"city")
    (tmp_path / "vulnerability.tif").write_bytes(b"uvi")
    ranges = {"illiteracy_share": {"min": 0.1, "max": 0.6}}
    write_manifest(tmp_path, scene={"vulnerability_normalisation": ranges})

    assert runtime_scene(tmp_path)["vulnerability_normalisation"] == ranges
    (tmp_path / "latest.tif").write_bytes(b"another city")
    assert runtime_scene(tmp_path) == {}


def test_record_is_archived_with_each_run():
    import inspect
    from backend.api.services import AIService
    assert "score_scales.json" in inspect.getsource(AIService._archive_active_run)
