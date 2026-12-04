"""Planner: adjustable TPIS weights, 200 m water filter, 0/1 Knapsack solvers."""

import itertools

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import planner


def _brute(costs, values, budget):
    best = 0.0
    for picks in itertools.product([0, 1], repeat=len(costs)):
        p = np.array(picks, dtype=bool)
        if costs[p].sum() <= budget:
            best = max(best, values[p].sum())
    return best


@pytest.mark.parametrize("seed", range(20))
def test_exact_matches_brute_force(seed):
    rng = np.random.default_rng(seed)
    costs = rng.integers(1, 40, size=10).astype(float) * 1000   # multiples of the DP unit
    values = rng.uniform(1, 100, size=10)
    budget = float(rng.integers(20, 150) * 1000)
    chosen, unit = planner.solve_exact(costs, values, budget)
    assert unit == 1000
    assert costs[chosen].sum() <= budget
    assert values[chosen].sum() == pytest.approx(_brute(costs, values, budget))


def test_greedy_is_feasible_and_never_better_than_exact():
    costs = np.array([6000.0, 5000, 5000])
    values = np.array([60.0, 45, 45])          # greedy takes 6000 first, exact takes the two 5000s
    budget = 10000.0
    greedy = planner.solve_greedy(costs, values, budget)
    exact, _ = planner.solve_exact(costs, values, budget)
    assert costs[greedy].sum() <= budget
    assert values[exact].sum() == 90 and values[greedy].sum() == 60


def _client(tmp_path, monkeypatch):
    df = pd.DataFrame({
        "ward_name": ["Hot", "Green", "Far", "Mid"],
        "mean_lst_c": [44, 36, 45, 40],
        "wc_canopy_frac": [0.05, 0.6, 0.02, 0.3],
        "mean_ndvi": [0.1, 0.6, 0.05, 0.3],
        "total_population": [50000, 20000, 60000, 30000],
        "area_ha": [100, 400, 80, 200],
        "jj_households": [900, 10, 1200, 200],
        "Recommended_Trees": [2000, 2000, 2000, 2000],
        "Estimated_Budget": [400000, 400000, 400000, 400000],
        "dist_to_water_m": [50, 0, 450, 120],
        "Priority": ["LOW"] * 4,
    })
    df.to_csv(tmp_path / "final_recommendations.csv", index=False)
    monkeypatch.setattr(planner, "OUTPUT_DIR", tmp_path)
    app = FastAPI()
    app.include_router(planner.router)
    return TestClient(app)


def test_water_filter_sets_aside_far_wards(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    body = client.post("/plan", json={"budget": 2_000_000}).json()
    status = {w["ward_name"]: w["status"] for w in body["wards"]}
    assert status["Far"] == "water" and body["counts"]["water_excluded"] == 1
    assert status["Hot"] == status["Mid"] == "selected"
    assert status["Green"] == "not_selected"          # TPIS 0: no benefit
    off = client.post("/plan", json={"budget": 2_000_000, "max_water_distance_m": None}).json()
    assert {w["ward_name"]: w["status"] for w in off["wards"]}["Far"] == "selected"


def test_weights_change_the_ranking(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    heat = client.post("/plan", json={"budget": 400_000, "weights": {"heat": 1, "canopy": 0, "vulnerability": 0, "vegetation": 0}}).json()
    assert heat["wards"][0]["ward_name"] == "Far" and heat["wards"][0]["tpis"] == 100
    assert [w["ward_name"] for w in heat["wards"] if w["status"] == "selected"] == ["Hot"]
    assert heat["missing_indicators"] == ["illiteracy", "no piped water"]


def test_rejects_all_zero_weights(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    zero = {"heat": 0, "canopy": 0, "vulnerability": 0, "vegetation": 0}
    assert client.post("/plan", json={"budget": 1000, "weights": zero}).status_code == 422
