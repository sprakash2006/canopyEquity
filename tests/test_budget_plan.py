"""Issue #21: the budget plan walks every ward and survives bad rows."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.services import AIService
from backend.settings import OUTPUT_DIR

BASE = dict(Priority="High", Recommended_Species="Neem", Why_This_Ward="Hot and bare")


def _plan(rows, budget, tmp_path):
    csv = tmp_path / "final.csv"
    pd.DataFrame(rows).to_csv(csv, index=False)
    service = AIService.__new__(AIService)
    service.final_recommendation_file = csv
    return service.budget_plan(budget)


def _ward(name, score, trees, budget):
    return dict(ward_name=name, Composite_Score=score, Recommended_Trees=trees, Estimated_Budget=budget, **BASE)


def test_zero_tree_ward_does_not_end_the_plan(tmp_path):
    out = _plan([_ward("A", 3, 0, 0), _ward("B", 2, 10, 2000)], 5000, tmp_path)
    assert [(w["ward_name"], w["trees"]) for w in out["wards"]] == [("B", 10)]
    assert out["skipped_wards"]["no_trees_recommended"] == 1


@pytest.mark.parametrize("bad", [np.nan, "n/a", -5])
def test_bad_tree_count_is_skipped_not_a_500(tmp_path, bad):
    out = _plan([_ward("A", 3, bad, np.nan), _ward("B", 2, 10, 2000)], 5000, tmp_path)
    assert [w["ward_name"] for w in out["wards"]] == ["B"]
    assert out["skipped_wards"]["invalid_tree_count"] == 1


def test_cheaper_ward_below_an_unaffordable_one_still_gets_trees(tmp_path):
    # A and B cost 240/tree, C 200/tree. After A, 230 is left: B can't afford
    # one tree, C can.
    rows = [_ward("A", 3, 10, 2400), _ward("B", 2, 10, 2400), _ward("C", 1, 10, 2000)]
    out = _plan(rows, 2630, tmp_path)
    assert [(w["ward_name"], w["trees"]) for w in out["wards"]] == [("A", 10), ("C", 1)]
    assert out["remaining_budget"] == pytest.approx(30)
    assert out["skipped_wards"]["not_affordable"] == 1


def test_missing_text_and_score_get_defaults(tmp_path):
    rows = [dict(ward_name=None, Composite_Score=np.nan, Recommended_Trees=5, Estimated_Budget=1000,
                 Priority=None, Recommended_Species=None, Why_This_Ward=None),
            _ward("Top", 9, 5, 1000)]
    out = _plan(rows, 10_000, tmp_path)
    assert [w["ward_name"] for w in out["wards"]] == ["Top", "Unnamed ward"]   # NaN score sorts last
    assert out["wards"][1]["species"] == "Local native species" and out["wards"][1]["priority"] == "-"


def test_plan_never_overspends(tmp_path):
    rng = np.random.default_rng(0)
    rows = [_ward(f"W{i}", float(rng.random()), int(rng.integers(0, 500)), 0) for i in range(60)]
    for row in rows:
        row["Estimated_Budget"] = row["Recommended_Trees"] * float(rng.uniform(200, 240))
    out = _plan(rows, 1_234_567, tmp_path)
    assert sum(w["cost"] for w in out["wards"]) == pytest.approx(out["allocated_budget"], abs=1)
    assert out["allocated_budget"] <= 1_234_567 and out["remaining_budget"] >= 0


def test_real_run_through_the_api():
    if not (OUTPUT_DIR / "final_recommendations.csv").exists():
        pytest.skip("no pipeline outputs")
    body = TestClient(app).post("/budget-plan", json={"total_budget": 5_000_000}).json()
    assert body["status"] == "success" and body["wards"]
    assert 0 < body["allocated_budget"] <= 5_000_000
    assert sum(w["cost"] for w in body["wards"]) == pytest.approx(body["allocated_budget"], abs=1)
    # Greedy fill: what is left cannot buy one tree in any ward still wanting more.
    planned = {w["ward_name"]: w["trees"] for w in body["wards"]}
    final = pd.read_csv(OUTPUT_DIR / "final_recommendations.csv")
    unfilled = [r for _, r in final.iterrows() if planned.get(r["ward_name"], 0) < r["Recommended_Trees"]]
    cheapest = min((AIService._cost_per_tree(r) for r in unfilled), default=float("inf"))
    assert body["remaining_budget"] < cheapest
