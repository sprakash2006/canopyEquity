"""Improvements #4, #5, #7, #9 and #10: accuracy file, weight sensitivity,
fitted cooling, phased plan, plantable space and the OSM road mask."""

import json

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from rasterio.transform import from_origin
from shapely.geometry import box

from backend.api import insights
from backend.recommendation_engine.cooling_model import CoolingModel, fit_cooling
from backend.recommendation_engine.phasing import phased_plan
from backend.recommendation_engine.tree_allocator import TreeAllocator
from backend.ward_engine import osm_roads, sensitivity
from backend.ward_engine.zonal_stats import add_plantable_space


# ---- #5 sensitivity ---------------------------------------------------------------

def _factor_wards(n=30, seed=0):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "ward_name": [f"W{i}" for i in range(n)],
        "Factor_Heat": rng.random(n),
        "Factor_Canopy": rng.random(n),
        "Factor_Vulnerability": rng.random(n),
        "Factor_Vegetation": rng.random(n),
    })
    w = sensitivity.DEFAULT_WEIGHTS
    df["Composite_Score"] = 100 * sum(w[k] * df[c] for k, c in sensitivity.FACTOR_COLUMNS.items())
    return df


def test_shifted_weights_still_sum_to_one():
    for key in sensitivity.DEFAULT_WEIGHTS:
        for factor in (0.9, 1.1):
            weights = sensitivity.shifted(sensitivity.DEFAULT_WEIGHTS, key, factor)
            assert sum(weights.values()) == pytest.approx(1.0)
            assert weights[key] == pytest.approx(sensitivity.DEFAULT_WEIGHTS[key] * factor)


def test_default_weights_reproduce_the_score():
    df = _factor_wards()
    table = sensitivity.factor_table(df)
    scores = sensitivity.reweighted_scores(df["Composite_Score"], table, sensitivity.DEFAULT_WEIGHTS)
    assert np.allclose(scores, df["Composite_Score"])


def test_analyse_reports_every_scenario(tmp_path):
    df = _factor_wards()
    result = sensitivity.write(df, tmp_path)
    assert len(result["scenarios"]) == 8
    assert result["k"] == 20
    assert 0 <= result["summary"]["min_top_k_kept_pct"] <= 100
    for s in result["scenarios"]:
        assert s["top_k_kept"] == 20 - len(s["left_top_k"]) == 20 - len(s["entered_top_k"])
    assert json.loads((tmp_path / "sensitivity.json").read_text())["k"] == 20


def test_no_factors_means_no_sensitivity_file(tmp_path):
    (tmp_path / "sensitivity.json").write_text("{}")
    assert sensitivity.write(pd.DataFrame({"Composite_Score": [1.0]}), tmp_path) is None
    assert not (tmp_path / "sensitivity.json").exists()


# ---- #7 cooling ---------------------------------------------------------------------

def _climate_wards(slope=-5.0, n=20):
    canopy = np.linspace(0.05, 0.4, n)
    return pd.DataFrame({
        "Mean_LST_C": 40 + slope * canopy,
        "Canopy_Fraction": canopy,
        "Ward_Area_m2": np.full(n, 1_000_000.0),
        "Recommended_Trees": np.full(n, 5000),
    })


def test_fit_recovers_the_slope():
    fit = fit_cooling(_climate_wards())
    assert fit["usable"] and fit["slope_c_per_canopy_share"] == pytest.approx(-5.0)
    assert fit["r2"] == pytest.approx(1.0)


def test_fitted_cooling_uses_crown_area():
    model = CoolingModel(_climate_wards())
    out = model.compute()
    # 5000 trees x 20 m2 / 1 km2 = 0.1 canopy share; x 5 deg C = 0.5 deg C.
    assert out["Estimated_Cooling_C"].tolist() == [0.5] * 20
    assert model.fit["method"] == "fitted" and model.warnings() == []


@pytest.mark.parametrize("wards, reason", [
    (_climate_wards(slope=3.0), "not cooler"),
    (_climate_wards(n=5), "only 5 wards"),
    (pd.DataFrame({"Recommended_Trees": [1000, 2000]}), "no per-ward"),
])
def test_unusable_fit_falls_back_to_fixed_rate(wards, reason):
    model = CoolingModel(wards.copy())
    out = model.compute()
    assert model.fit["method"] == "fixed_rate" and reason in model.fit["reason"]
    assert (out["Estimated_Cooling_C"] >= 0).all()
    assert model.warnings() and "fixed rate" in model.warnings()[0]


# ---- #9 phased plan ---------------------------------------------------------------

def _plan_wards():
    return pd.DataFrame({
        "ward_name": ["Low", "Top", "Mid"],
        "Composite_Score": [10.0, 90.0, 50.0],
        "Recommended_Trees": [100, 100, 100],
        "Estimated_Budget": [10_000, 10_000, 10_000],   # 100 per tree
    })


def test_phased_plan_plants_in_score_order_and_pays_care_first():
    plan = phased_plan(_plan_wards(), annual_budget=12_000, years=3,
                       survival_rate=0.5, maintenance_cost=20, maintenance_years=2)
    y1, y2, y3 = plan["schedule"]
    assert y1["trees_planted"] == 120 and y1["maintenance_cost"] == 0
    assert y1["wards_completed"] == ["Top"] and y1["wards_started"] == ["Top", "Mid"]
    # Year 2 cares for the 60 survivors (60 x 20 = 1200) before planting.
    assert y2["trees_in_care"] == 60 and y2["maintenance_cost"] == 1200
    assert y2["trees_planted"] == 108
    assert y3["trees_in_care"] == 60 + 54
    assert plan["totals"]["trees_surviving"] == sum(y["trees_surviving"] for y in plan["schedule"])
    assert [w["ward_name"] for w in plan["wards"]][0] == "Top"


def test_phased_plan_stops_planting_when_care_eats_the_budget():
    plan = phased_plan(_plan_wards(), annual_budget=10_000, years=2,
                       survival_rate=1.0, maintenance_cost=1_000, maintenance_years=5)
    assert plan["schedule"][1]["trees_planted"] == 0
    assert plan["schedule"][1]["maintenance_cost"] == 10_000


def test_phased_plan_rejects_bad_input():
    with pytest.raises(ValueError):
        phased_plan(_plan_wards(), annual_budget=0, years=3)
    with pytest.raises(ValueError):
        phased_plan(_plan_wards(), annual_budget=100, years=3, survival_rate=1.5)


# ---- #10 plantable space ------------------------------------------------------------

def _land(tmp_path):
    land = np.zeros((10, 10), dtype=np.uint8)
    land[:, :5] = 1            # bare
    land[:, 5:] = 2            # cropland
    land[0, :] = 255           # no data
    profile = dict(driver="GTiff", width=10, height=10, count=1, dtype="uint8", nodata=255,
                   crs="EPSG:32643", transform=from_origin(0, 100, 10, 10))
    with rasterio.open(tmp_path / "plantable_land.tif", "w", **profile) as dst:
        dst.write(land, 1)
    return gpd.GeoDataFrame({"ward_name": ["All"]}, geometry=[box(0, 0, 100, 100)], crs="EPSG:32643")


def test_plantable_space_counts_bare_and_half_cropland(tmp_path):
    wards = add_plantable_space(_land(tmp_path), tmp_path)
    # 9 rows x (5 bare + 0.5 x 5 cropland) x 100 m2
    assert wards["Plantable_Area_m2"].iloc[0] == pytest.approx(9 * 7.5 * 100)
    assert (tmp_path / "plantable_space.tif").exists()


def test_roads_are_removed_from_plantable_space(tmp_path):
    road = np.zeros((10, 10), dtype=bool)
    road[:, 0] = True          # one column of bare land is a road
    wards = add_plantable_space(_land(tmp_path), tmp_path, road_mask=road)
    assert wards["Plantable_Area_Before_Roads_m2"].iloc[0] == pytest.approx(6750)
    assert wards["Plantable_Area_m2"].iloc[0] == pytest.approx(6750 - 9 * 100)


def test_tree_count_is_capped_by_plantable_space():
    wards = pd.DataFrame({"Composite_Score": [90.0, 10.0], "Pixel_Count": [100, 50],
                          "Plantable_Area_m2": [2500.0, 1e9]})
    out = TreeAllocator(wards).allocate()
    assert out["Tree_Capacity"].iloc[0] == 100
    assert out["Recommended_Trees"].iloc[0] == 100
    assert out["Recommended_Trees"].iloc[1] == 2000


def test_road_mask_rasterises_and_caches(tmp_path, monkeypatch):
    ref = tmp_path / "ref.tif"
    with rasterio.open(ref, "w", driver="GTiff", width=100, height=100, count=1, dtype="uint8",
                       crs="EPSG:4326", transform=from_origin(77.0, 28.01, 0.0001, 0.0001)) as dst:
        dst.write(np.zeros((100, 100), dtype=np.uint8), 1)
    calls = []

    def fake_query(bbox):
        calls.append(bbox)
        return [{"tags": {"highway": "primary"},
                 "geometry": [{"lon": 77.0, "lat": 28.005}, {"lon": 77.01, "lat": 28.005}]}]

    monkeypatch.setattr(osm_roads, "DATA_DIR", tmp_path)
    monkeypatch.setattr(osm_roads, "_query", fake_query)
    mask, info = osm_roads.road_mask(ref, log=lambda *_: None)
    assert info["source"] == "overpass" and info["roads"] == 1
    assert mask.shape == (100, 100) and mask[50].all() and not mask[0].any()

    mask2, info2 = osm_roads.road_mask(ref, log=lambda *_: None)
    assert info2["source"] == "cache" and (mask2 == mask).all() and len(calls) == 1


def test_road_mask_reports_overpass_failure(tmp_path, monkeypatch):
    ref = tmp_path / "ref.tif"
    with rasterio.open(ref, "w", driver="GTiff", width=10, height=10, count=1, dtype="uint8",
                       crs="EPSG:4326", transform=from_origin(77.0, 28.01, 0.001, 0.001)) as dst:
        dst.write(np.zeros((10, 10), dtype=np.uint8), 1)

    def down(bbox):
        raise RuntimeError("Overpass request failed: HTTP 504")

    monkeypatch.setattr(osm_roads, "DATA_DIR", tmp_path)
    monkeypatch.setattr(osm_roads, "_query", down)
    mask, info = osm_roads.road_mask(ref, log=lambda *_: None)
    assert mask is None and "504" in info["error"]


# ---- #4 and the insights API -----------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(insights, "OUTPUT_DIR", tmp_path)
    app = FastAPI()
    app.include_router(insights.router)
    return TestClient(app), tmp_path


def test_insight_files_are_served_or_marked_missing(client):
    http, out = client
    assert http.get("/model-evaluation").json() == {"available": False}
    (out / "model_evaluation.json").write_text(json.dumps({"holdout": {"pixel_accuracy": 0.93}}))
    body = http.get("/model-evaluation").json()
    assert body["available"] and body["holdout"]["pixel_accuracy"] == 0.93
    (out / "sensitivity.json").write_text("not json")
    assert http.get("/sensitivity").json() == {"available": False}


def test_phased_plan_endpoint(client):
    http, out = client
    assert http.post("/phased-plan", json={"annual_budget": 12_000}).status_code == 404
    _plan_wards().to_csv(out / "final_recommendations.csv", index=False)
    body = http.post("/phased-plan", json={"annual_budget": 12_000, "years": 2}).json()
    assert len(body["schedule"]) == 2 and body["totals"]["wards_total"] == 3
    assert http.post("/phased-plan", json={"annual_budget": -1}).status_code == 422
    assert http.get("/phased-plan/defaults").json()["years"] == 5


def test_holdout_script_masks_training_cover():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "scripts" / "evaluate_holdout.py"
    spec = importlib.util.spec_from_file_location("evaluate_holdout", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    meta = pd.DataFrame({"tile_id": [1, 2, 3], "row": [0, 0, 1000], "col": [0, 128, 0]})
    cover = module._train_cover(meta, {2, 3}, row=0, col=0)
    assert cover[:, 128:].all() and not cover[:, :128].any()


def test_road_mask_resumes_after_a_failed_chunk(tmp_path, monkeypatch):
    ref = tmp_path / "ref.tif"
    with rasterio.open(ref, "w", driver="GTiff", width=100, height=100, count=1, dtype="uint8",
                       crs="EPSG:4326", transform=from_origin(77.0, 28.01, 0.0001, 0.0001)) as dst:
        dst.write(np.zeros((100, 100), dtype=np.uint8), 1)
    calls = []

    def flaky(bbox):
        calls.append(bbox)
        if len(calls) == 3:
            raise RuntimeError("Overpass request failed: HTTP 502")
        return []

    monkeypatch.setattr(osm_roads, "DATA_DIR", tmp_path)
    monkeypatch.setattr(osm_roads, "CHUNK_DEG", 0.005)       # 2 x 2 chunks
    monkeypatch.setattr(osm_roads, "SPLIT_DEPTH", 0)
    monkeypatch.setattr(osm_roads, "_query", flaky)
    mask, info = osm_roads.road_mask(ref, log=lambda *_: None)
    assert mask is None and info["chunks_done"] == 2 and info["chunks"] == 4
    mask, info = osm_roads.road_mask(ref, log=lambda *_: None)
    assert info["source"] == "overpass" and len(calls) == 5   # only the 2 missing chunks again
    assert not list(tmp_path.glob("cache/*_parts"))


def test_a_failing_chunk_is_split_into_quarters(monkeypatch):
    calls = []

    def dense(bbox):
        calls.append(bbox)
        if bbox[2] - bbox[0] > 0.06:          # the whole 0.1 deg box is too big
            raise RuntimeError("Overpass request failed: timeout")
        return [{"id": 7, "tags": {}}, {"id": len(calls), "tags": {}}]

    monkeypatch.setattr(osm_roads, "_query", dense)
    ways = osm_roads._query_split((28.0, 77.0, 28.1, 77.1))
    assert len(calls) == 5
    assert sorted(w["id"] for w in ways) == [2, 3, 4, 5, 7]     # way 7 kept once
