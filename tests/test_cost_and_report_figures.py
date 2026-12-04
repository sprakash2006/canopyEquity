"""Issue #20: one cost-per-tree constant. Issue #29: the PDF report prints
this run's figures, never invented fallbacks."""

import inspect

import pandas as pd
from fastapi.testclient import TestClient

from backend import config
from backend.api.main import app
from backend.api.services import AIService
from backend.recommendation_engine.budget_optimizer import BudgetOptimizer
from backend.report_engine import report_generator as rg


def test_no_hard_coded_200_per_tree_left():
    from backend.api import routes
    from backend.services.scoring import tpis
    assert "trees * 200" not in inspect.getsource(routes)
    assert "per_tree = 200" not in inspect.getsource(AIService)
    assert "* 200" not in inspect.getsource(BudgetOptimizer)
    assert "base_tree_cost = 200" not in inspect.getsource(tpis)


def test_pipeline_budget_follows_config(monkeypatch):
    import backend.recommendation_engine.budget_optimizer as bo
    monkeypatch.setattr(bo, "COST_PER_TREE", 300)
    monkeypatch.setattr(bo, "PRIORITY_BUDGET_UPLIFT", 0.0)
    wards = pd.DataFrame({"Recommended_Trees": [10, 20], "Composite_Score": [1.0, 2.0]})
    out = BudgetOptimizer(wards).compute()
    assert out["Estimated_Budget"].tolist() == [3000, 6000]


def test_planting_scenario_uses_config_cost():
    body = TestClient(app).post("/planting-scenario", json={"trees": 1000}).json()
    assert body["estimated_cost_inr"] == 1000 * config.COST_PER_TREE
    assert body["cost_per_tree_inr"] == config.COST_PER_TREE


def test_budget_plan_uses_each_wards_own_cost_per_tree(tmp_path):
    csv = tmp_path / "final.csv"
    pd.DataFrame({"ward_name": ["A", "B"], "Composite_Score": [2, 1], "Recommended_Trees": [100, 50],
                  "Estimated_Budget": [24_000, None]}).to_csv(csv, index=False)
    service = AIService.__new__(AIService)
    service.final_recommendation_file = csv

    plan = service.budget_plan(30_000)["wards"]

    # Ward A: its own pipeline cost of 240/tree (base + priority uplift), as the UI shows.
    assert (plan[0]["ward_name"], plan[0]["trees"], plan[0]["cost"]) == ("A", 100, 24_000)
    # Ward B has no budget yet: COST_PER_TREE for the remaining 6,000.
    remaining_trees = 6_000 // config.COST_PER_TREE
    assert (plan[1]["ward_name"], plan[1]["trees"]) == ("B", remaining_trees)
    assert plan[1]["cost"] == remaining_trees * config.COST_PER_TREE


def test_report_metrics_come_from_this_runs_outputs():
    data = {"summary": {"total_wards": 250, "top_ward": "CHHAWALA", "highest_score": 10.0},
            "recommendations": {"total_trees": 752846, "total_budget": 154707999.0, "average_cooling": 0.3012}}
    m = rg.get_metrics(data)
    assert m["trees"] == "752,846"
    assert m["budget"] == "₹15,47,07,999"
    assert m["cooling"].startswith("0.30 °C")
    assert m["wards"] == "250" and m["top_ward"] == "CHHAWALA"


def test_report_never_invents_figures():
    m = rg.get_metrics({})
    assert set(m.values()) == {rg.MISSING}
    source = inspect.getsource(rg.get_metrics)
    for fake in ("140,180", "23,64,420", "14°C", "BAZAR SITA RAM", "88.52", "58.27"):
        assert fake not in source


def test_indian_rupee_grouping():
    assert rg.inr(999) == "₹999"
    assert rg.inr(1000) == "₹1,000"
    assert rg.inr(100000) == "₹1,00,000"
    assert rg.inr(154707999) == "₹15,47,07,999"
