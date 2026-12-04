"""Issue #19: one CO2 rate (kg per tree per YEAR, mature tree) used everywhere."""

import inspect

import pandas as pd
from fastapi.testclient import TestClient

from backend import config
from backend.api.main import app
from backend.recommendation_engine.carbon_model import CarbonModel


def test_config_defines_a_per_year_rate_only():
    assert config.CO2_KG_PER_TREE_PER_YEAR == 25 and config.CO2_HORIZON_YEARS == 10
    assert not hasattr(config, "CO2_PER_TREE_10Y")


def test_pipeline_annual_and_ten_year_follow_the_rate(monkeypatch):
    import backend.recommendation_engine.carbon_model as carbon_model
    monkeypatch.setattr(carbon_model, "CO2_KG_PER_TREE_PER_YEAR", 20)
    wards = CarbonModel(pd.DataFrame({"Recommended_Trees": [1000, 0]})).compute()
    assert wards["Annual_CO2_Tons"].tolist() == [20.0, 0.0]          # 1000 trees * 20 kg / 1000
    assert wards["CO2_10Y_Tons"].tolist() == [200.0, 0.0]


def test_planting_scenario_labels_and_values_agree():
    body = TestClient(app).post("/planting-scenario", json={"trees": 1000}).json()
    assert body["estimated_annual_co2_kg"] == 25_000
    assert body["estimated_10y_co2_kg_upper_bound"] == 250_000
    assert body["co2_kg_per_tree_per_year"] == 25
    assert any("mature-tree rate" in a for a in body["assumptions"])


def test_no_hard_coded_25_left_in_carbon_code():
    from backend.api import routes
    from backend.services.scoring import tpis
    assert "* 25" not in inspect.getsource(CarbonModel)
    assert "trees * 25" not in inspect.getsource(routes)
    assert "co2_per_tree = 25" not in inspect.getsource(tpis)
