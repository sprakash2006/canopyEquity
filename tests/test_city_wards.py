"""Issue #30: a fetched city is ranked over its own wards, not Delhi's."""

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box, mapping

from backend.recommendation_engine.water_feasibility import WaterFeasibility
from backend.runtime_layers import (
    MANIFEST_FILENAME, RUNTIME_LAYERS, SENTINEL_FILENAME, WARDS_FILENAME,
    clear_runtime_layers, write_manifest,
)
from backend.settings import DATA_DIR
from backend.ward_engine.city_wards import save_city_wards
from backend.ward_engine.loader import WardLoader
from backend.ward_engine.run_engine import coverage_warnings


def _wards(*props):
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": p, "geometry": mapping(box(77 + i * 0.01, 28, 77.01 + i * 0.01, 28.01))}
        for i, p in enumerate(props)
    ]}


# ---- saving the city's wards -------------------------------------------------

def test_saved_wards_get_names_from_the_first_name_field(tmp_path):
    info = save_city_wards(_wards({"ward_name": "Rohini"}, {"name": "Dwarka"}, {"ward_no": 7}, {}),
                           tmp_path / WARDS_FILENAME)
    saved = gpd.read_file(tmp_path / WARDS_FILENAME)
    assert list(saved["ward_name"]) == ["Rohini", "Dwarka", "7", "Ward 4"]
    assert info["wards"] == 4 and saved.crs.to_epsg() == 4326


def test_repeated_names_are_made_distinct(tmp_path):
    save_city_wards(_wards({"ward_name": "A"}, {"ward_name": "A"}), tmp_path / WARDS_FILENAME)
    assert list(gpd.read_file(tmp_path / WARDS_FILENAME)["ward_name"]) == ["A", "A (2)"]


def test_census_fields_are_kept(tmp_path):
    save_city_wards(_wards({"ward_name": "A", "total_population": 1000}), tmp_path / WARDS_FILENAME)
    assert gpd.read_file(tmp_path / WARDS_FILENAME)["total_population"].iloc[0] == 1000


def test_empty_ward_file_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="no features"):
        save_city_wards({"type": "FeatureCollection", "features": []}, tmp_path / WARDS_FILENAME)


# ---- the ward engine picks the right wards ------------------------------------

@pytest.fixture
def uploads(tmp_path):
    folder = tmp_path / "uploads"
    folder.mkdir()
    (folder / SENTINEL_FILENAME).write_bytes(b"city image")
    save_city_wards(_wards({"ward_name": "Fetched A"}, {"ward_name": "Fetched B"}), folder / WARDS_FILENAME)
    return folder


def test_wards_are_a_runtime_layer(uploads):
    assert WARDS_FILENAME in RUNTIME_LAYERS
    assert WARDS_FILENAME in write_manifest(uploads)["layers"]


def test_fetched_wards_are_used_when_they_match_latest_tif(uploads):
    write_manifest(uploads)
    loader = WardLoader(upload_dir=uploads)
    assert list(loader.load_wards()["ward_name"]) == ["Fetched A", "Fetched B"]
    assert loader.source == "fetched"


@pytest.mark.skipif(not (DATA_DIR / WardLoader.BASELINE_WARDS).exists(), reason="no Delhi baseline")
def test_a_new_upload_falls_back_to_the_baseline(uploads):
    write_manifest(uploads)
    (uploads / SENTINEL_FILENAME).write_bytes(b"a different image")   # manual upload
    loader = WardLoader(upload_dir=uploads)
    assert len(loader.load_wards()) == 250 and loader.source == "baseline"


@pytest.mark.skipif(not (DATA_DIR / WardLoader.BASELINE_WARDS).exists(), reason="no Delhi baseline")
def test_no_manifest_means_baseline(uploads):
    loader = WardLoader(upload_dir=uploads)
    loader.load_wards()
    assert loader.source == "baseline"


def test_baseline_is_the_master_file_not_whichever_geojson_globs_first(tmp_path):
    (tmp_path / "aaa_other.geojson").write_text(json.dumps(_wards({"ward_name": "Wrong"})))
    loader = WardLoader(data_dir=tmp_path, upload_dir=tmp_path)
    with pytest.raises(FileNotFoundError, match=WardLoader.BASELINE_WARDS):
        loader.load_wards()


def test_clearing_runtime_layers_removes_the_city_wards(uploads):
    write_manifest(uploads)
    removed = clear_runtime_layers(uploads)
    assert WARDS_FILENAME in removed and MANIFEST_FILENAME in removed
    assert not (uploads / WARDS_FILENAME).exists()


def test_staged_fetch_promotes_the_wards(tmp_path, uploads):
    from backend.api.services import AIService

    write_manifest(uploads)
    target = tmp_path / "live"
    target.mkdir()
    service = AIService.__new__(AIService)
    service.uploads = target
    service._promote_staged_fetch(uploads)
    assert (target / WARDS_FILENAME).exists()
    assert WardLoader(upload_dir=target).load_wards()["ward_name"].tolist() == ["Fetched A", "Fetched B"]


# ---- warnings ------------------------------------------------------------------

def test_mostly_empty_wards_warn_and_name_the_baseline():
    stats = pd.DataFrame({"Pixel_Count": [0] * 8 + [100] * 2})
    [warning] = coverage_warnings(stats, "baseline")
    assert "8 of 10 wards" in warning and "baseline" in warning
    assert coverage_warnings(pd.DataFrame({"Pixel_Count": [0, 100, 100, 100, 100, 100]}), "fetched") == []


def _ward_frame(**extra):
    return pd.DataFrame({"ward_name": ["A", "B", "C"], **extra})


def test_water_inputs_missing_from_a_city_are_neutral_and_reported():
    water = WaterFeasibility(_ward_frame())
    out = water.compute()
    assert np.allclose(out["Water_Feasibility"], 0.5)
    assert set(water.missing) == {"mean_gw_depth_m", "mean_annual_rainfall_mm", "water_tier"}
    assert "neutral" in water.warnings()[0]


def test_water_inputs_present_give_no_warning():
    water = WaterFeasibility(_ward_frame(mean_gw_depth_m=[2.0, 10.0, 20.0],
                                         mean_annual_rainfall_mm=[600.0, 700.0, 800.0],
                                         water_tier=["W1", "W2", "W4"]))
    out = water.compute()
    assert water.warnings() == []
    assert out["Water_Feasibility"].iloc[0] > out["Water_Feasibility"].iloc[2]


def test_a_constant_water_input_is_neutral_not_worst():
    out = WaterFeasibility(_ward_frame(mean_gw_depth_m=[5.0] * 3, mean_annual_rainfall_mm=[700.0] * 3,
                                       water_tier=["W2"] * 3)).compute()
    assert np.allclose(out["Water_Feasibility"], 0.45 * 0.5 + 0.35 * 0.5 + 0.20 * 0.75)
