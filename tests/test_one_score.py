"""Improvements #2 and #3: relative priority classes and one official score."""

import numpy as np
import pandas as pd
import pytest
import rasterio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from rasterio.transform import from_origin
from shapely.geometry import box
import geopandas as gpd

from backend.api import planner
from backend.recommendation_engine.final_recommendation import FinalRecommendation
from backend.ward_engine.ranking import WardRanking
from backend.ward_engine.zonal_stats import FACTOR_COLUMNS, add_factor_means


# ---- #2 priority classes ------------------------------------------------------

def test_classes_follow_the_runs_own_ranking():
    classes = WardRanking.priority_classes(np.arange(100, 0, -1))
    assert classes.value_counts().to_dict() == {"VERY HIGH": 10, "HIGH": 20, "MEDIUM": 30, "LOW": 40}


def test_low_scores_no_longer_collapse_into_low():
    # The old cut-offs (80/65/45) made every one of these LOW.
    classes = WardRanking.priority_classes([10, 8, 6, 4, 2, 1, 0.5, 0.4, 0.3, 0.2])
    assert classes.iloc[0] == "VERY HIGH" and classes.iloc[1] == "HIGH" and "MEDIUM" in set(classes)


def test_ties_share_a_class_and_zero_is_low():
    assert WardRanking.priority_classes([10, 9, 9, 9, 1]).tolist() == ["VERY HIGH", "HIGH", "HIGH", "HIGH", "LOW"]
    assert WardRanking.priority_classes([0, 0, 0]).tolist() == ["LOW"] * 3
    assert WardRanking.priority_classes([5, 5, 0]).tolist() == ["MEDIUM", "MEDIUM", "LOW"]


# ---- #3 one score ---------------------------------------------------------------

def _wards():
    return pd.DataFrame({
        "ward_name": ["A", "B", "C"],
        "Composite_Score": [40.0, 90.0, 10.0],
        "Priority": ["HIGH", "VERY HIGH", "LOW"],
        "Water_Class": ["HIGH", "LOW", "MEDIUM"],
        "Recommended_Trees": [100, 200, 50],
        "Estimated_Budget": [20000, 40000, 10000],
        "Annual_CO2_Tons": [2.5, 5.0, 1.25],
        "Estimated_Cooling_C": [0.1, 0.2, 0.05],
        "Water_Feasibility": [0.9, 0.1, 0.5],
    })


def test_recommendations_follow_the_priority_score():
    out = FinalRecommendation(_wards()).compute()
    assert out["ward_name"].tolist() == ["B", "A", "C"]
    assert out["Final_Rank"].tolist() == [1, 2, 3]
    assert out["Recommendation"].tolist() == out["Priority"].tolist()
    assert "Final_Score" not in out.columns


def _run_frame():
    df = _wards()
    df["Factor_Heat"] = [0.9, 0.2, 0.5]
    df["Factor_Canopy"] = [0.5, 0.9, 0.5]
    df["Factor_Vulnerability"] = [0.5, 0.5, 0.5]
    df["Factor_Vegetation"] = [0.5, 0.8, 0.5]
    return df


def test_planner_default_weights_give_the_priority_score():
    scores, _, source = planner.priority_scores(_run_frame(), dict(planner.DEFAULT_WEIGHTS))
    assert source == "run" and scores.tolist() == [40.0, 90.0, 10.0]


def test_planner_reweighting_moves_wards_by_their_own_factors():
    heat_only = {"heat": 1, "canopy": 0, "vulnerability": 0, "vegetation": 0}
    scores, _, _ = planner.priority_scores(_run_frame(), heat_only)
    default = planner.priority_scores(_run_frame(), dict(planner.DEFAULT_WEIGHTS))[0]
    assert scores[0] > default[0]          # hot ward A gains
    assert scores[1] < default[1]          # cool ward B loses
    assert scores.max() <= 100


def test_planner_endpoint_uses_this_runs_score(tmp_path, monkeypatch):
    df = _run_frame()
    df["dist_to_water_m"] = [10, 10, 10]
    df.to_csv(tmp_path / "final_recommendations.csv", index=False)
    monkeypatch.setattr(planner, "OUTPUT_DIR", tmp_path)
    app = FastAPI()
    app.include_router(planner.router)
    body = TestClient(app).post("/plan", json={"budget": 1_000_000}).json()
    assert body["score_source"] == "run"
    assert {w["ward_name"]: w["tpis"] for w in body["wards"]} == {"A": 40.0, "B": 90.0, "C": 10.0}


def test_planner_without_run_factors_falls_back(tmp_path):
    assert planner.priority_scores(_wards(), dict(planner.DEFAULT_WEIGHTS)) is None


def test_factor_means_per_ward(tmp_path):
    profile = dict(driver="GTiff", height=2, width=4, count=1, dtype="float32",
                   crs="EPSG:32643", transform=from_origin(0, 20, 10, 10), nodata=float("nan"))
    data = np.array([[0.2, 0.4, 0.8, np.nan], [0.2, 0.4, 0.8, 1.0]], dtype=np.float32)
    for name in FACTOR_COLUMNS.values():
        with rasterio.open(tmp_path / name, "w", **profile) as dst:
            dst.write(data, 1)
    wards = gpd.GeoDataFrame({"ward_name": ["W", "E"]},
                             geometry=[box(0, 0, 20, 20), box(20, 0, 40, 20)], crs="EPSG:32643")
    out = add_factor_means(wards, tmp_path)
    assert out["Factor_Heat"].tolist() == pytest.approx([0.3, (0.8 + 0.8 + 1.0) / 3], abs=1e-4)
