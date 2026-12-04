"""Interactive plantation planner (FF180 objectives 4–6).

POST /plan
    Re-weights the ward-level Tree Planting Impact Score (TPIS) from four
    factors, sets aside wards too far from water infrastructure, and selects
    wards under a sapling budget as a 0/1 Knapsack problem, solved both
    greedily (instant) and exactly by dynamic programming.

Factors (each min–max scaled 0–1 across this run's wards, higher = more need):
    heat           mean land surface temperature
    canopy         1 − WorldCover canopy fraction
    vegetation     1 − mean NDVI
    vulnerability  Urban Vulnerability Index from Census indicators present
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.settings import OUTPUT_DIR

router = APIRouter(tags=["planner"])

RECOMMENDATIONS = "final_recommendations.csv"
DEFAULT_WEIGHTS = {"heat": 0.35, "canopy": 0.30, "vulnerability": 0.20, "vegetation": 0.15}
MAX_DP_CAPACITY = 200_000       # cost units in the DP table
MIN_COST_UNIT = 1_000           # ₹ per DP cost unit, at least


class Weights(BaseModel):
    heat: float = Field(DEFAULT_WEIGHTS["heat"], ge=0, le=1)
    canopy: float = Field(DEFAULT_WEIGHTS["canopy"], ge=0, le=1)
    vulnerability: float = Field(DEFAULT_WEIGHTS["vulnerability"], ge=0, le=1)
    vegetation: float = Field(DEFAULT_WEIGHTS["vegetation"], ge=0, le=1)


class PlanRequest(BaseModel):
    budget: float = Field(gt=0, le=1e11)
    weights: Weights = Weights()
    # Wards beyond this distance from water infrastructure are set aside;
    # None disables the check.
    max_water_distance_m: float | None = Field(200, ge=0, le=100_000)
    solver: str = Field("exact", pattern="^(exact|greedy)$")


# ---------------------------------------------------------------- factors

def _scale(values: pd.Series) -> pd.Series:
    values = pd.to_numeric(values, errors="coerce")
    if values.notna().sum() == 0:
        return pd.Series(np.nan, index=values.index)
    values = values.fillna(values.median())
    lo, hi = values.min(), values.max()
    if hi == lo:
        return pd.Series(0.0, index=values.index)
    return (values - lo) / (hi - lo)


def _ratio(df, num, den):
    if num not in df or den not in df:
        return pd.Series(np.nan, index=df.index)
    n = pd.to_numeric(df[num], errors="coerce")
    d = pd.to_numeric(df[den], errors="coerce").replace(0, np.nan)
    return n / d


def vulnerability_index(df: pd.DataFrame) -> tuple[pd.Series, list[str], list[str]]:
    """Equal-weight UVI from the Census indicators that have data."""
    slum = _ratio(df, "slum_households", "total_households")
    if slum.isna().all():
        # Delhi JJ-cluster households per head stand in for slum share.
        slum = _ratio(df, "jj_households", "total_population")
    indicators = {
        "slum share": slum,
        "illiteracy": 1 - _ratio(df, "literate_population", "total_population"),
        "no piped water": 1 - _ratio(df, "households_piped_water_premises", "total_households"),
        "population density": _ratio(df, "total_population", "area_ha"),
    }
    used, missing, parts = [], [], []
    for name, series in indicators.items():
        scaled = _scale(series)
        if scaled.isna().all():
            missing.append(name)
        else:
            used.append(name)
            parts.append(scaled)
    if not parts:
        return pd.Series(np.nan, index=df.index), used, missing
    return sum(parts) / len(parts), used, missing


def factors(df: pd.DataFrame):
    # Fetched cities have none of Delhi's baseline columns: missing = NaN.
    empty = pd.Series(np.nan, index=df.index)
    canopy = pd.to_numeric(df.get("wc_canopy_frac", empty), errors="coerce")
    ndvi = pd.to_numeric(df.get("mean_ndvi", empty), errors="coerce")
    uvi, used, missing = vulnerability_index(df)
    table = pd.DataFrame({
        "heat": _scale(df.get("mean_lst_c", empty)),
        "canopy": _scale(1 - canopy),
        "vegetation": _scale(1 - ndvi),
        "vulnerability": _scale(uvi),
    }, index=df.index)
    return table, used, missing


def priority_scores(df: pd.DataFrame, weights: dict):
    """Planner scores tied to the official ward Priority score (#3).

    At the default weights every ward keeps its Priority score
    (Composite_Score); other weights scale it by how the ward's own factor
    mix responds (`backend.ward_engine.sensitivity.reweighted_scores`).
    None when the run has no Priority score or factor columns.
    """
    from backend.ward_engine.sensitivity import factor_table, reweighted_scores

    table = factor_table(df)
    if table is None or "Composite_Score" not in df:
        return None
    scores = reweighted_scores(df["Composite_Score"], table, weights, DEFAULT_WEIGHTS)
    return scores.round(2), table, "run"


# ---------------------------------------------------------------- solvers

def solve_greedy(costs: np.ndarray, values: np.ndarray, budget: float) -> np.ndarray:
    """0/1 greedy: best value per rupee first, skip what does not fit."""
    order = np.argsort(-(values / np.maximum(costs, 1e-9)), kind="stable")
    chosen = np.zeros(len(costs), dtype=bool)
    remaining = budget
    for i in order:
        if values[i] > 0 and costs[i] <= remaining:
            chosen[i] = True
            remaining -= costs[i]
    return chosen


def solve_exact(costs: np.ndarray, values: np.ndarray, budget: float) -> tuple[np.ndarray, int]:
    """0/1 Knapsack by dynamic programming over integer cost units.

    Costs are rounded up to the unit, so every plan found fits the real
    budget; the unit is ₹1,000 unless the budget is large enough that the
    table would exceed MAX_DP_CAPACITY cells per row.
    """
    unit = max(MIN_COST_UNIT, math.ceil(budget / MAX_DP_CAPACITY))
    capacity = int(budget // unit)
    weights = np.ceil(costs / unit).astype(np.int64)
    n = len(costs)
    best = np.zeros(capacity + 1, dtype=np.float64)
    keep = np.zeros((n, capacity + 1), dtype=bool)
    for i in range(n):
        w, v = int(weights[i]), float(values[i])
        if w > capacity or v <= 0:
            continue
        candidate = best[: capacity + 1 - w] + v
        better = candidate > best[w:] + 1e-12
        keep[i, w:] = better
        best[w:] = np.where(better, candidate, best[w:])
    chosen = np.zeros(n, dtype=bool)
    c = int(np.argmax(best))
    for i in range(n - 1, -1, -1):
        if keep[i, c]:
            chosen[i] = True
            c -= int(weights[i])
    return chosen, unit


def _summary(chosen, costs, values, trees, budget):
    cost = float(costs[chosen].sum())
    return {
        "wards": int(chosen.sum()),
        "trees": int(trees[chosen].sum()),
        "cost": round(cost, 2),
        "remaining": round(budget - cost, 2),
        "tpis_total": round(float(values[chosen].sum()), 2),
    }


# ---------------------------------------------------------------- endpoint

def _load() -> pd.DataFrame:
    path = OUTPUT_DIR / RECOMMENDATIONS
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Run the pipeline before planning.")
    return pd.read_csv(path)


@router.get("/plan/defaults")
def plan_defaults():
    df = _load()
    _, used, missing = factors(df)
    return {"weights": DEFAULT_WEIGHTS, "max_water_distance_m": 200,
            "vulnerability_indicators": used, "missing_indicators": missing, "wards": len(df)}


@router.post("/plan")
def plan(request: PlanRequest):
    df = _load()
    weights = request.weights.model_dump()
    total_weight = sum(weights.values())
    if total_weight <= 0:
        raise HTTPException(status_code=422, detail="At least one weight must be above 0.")

    table, used, missing = factors(df)
    available = [k for k in weights if table[k].notna().any()]
    tied = priority_scores(df, weights)
    if tied is not None:
        tpis, table, score_source = tied
        available = [k for k in weights if table[k].notna().any()]
    else:
        # Older results: re-weight the ward baseline statistics instead.
        tpis = sum(weights[k] * table[k] for k in available) / max(sum(weights[k] for k in available), 1e-12)
        tpis = (tpis * 100).round(2)
        score_source = "ward_baseline"

    costs = pd.to_numeric(df.get("Estimated_Budget"), errors="coerce").to_numpy(dtype=float)
    trees = pd.to_numeric(df.get("Recommended_Trees"), errors="coerce").fillna(0).to_numpy(dtype=float)
    distance = pd.to_numeric(df.get("dist_to_water_m"), errors="coerce").to_numpy(dtype=float)

    valid = np.isfinite(costs) & (costs > 0) & (trees > 0)
    if request.max_water_distance_m is None:
        water_ok = np.ones(len(df), dtype=bool)
    else:
        water_ok = np.isfinite(distance) & (distance <= request.max_water_distance_m)
    eligible = valid & water_ok

    values = np.where(eligible, tpis.to_numpy(dtype=float), 0.0)
    safe_costs = np.where(eligible, costs, np.inf)

    greedy = solve_greedy(safe_costs, values, request.budget)
    exact, unit = solve_exact(np.where(eligible, costs, request.budget * 10 + 1), values, request.budget)
    # Rounding costs up can, rarely, hide a plan the greedy pass finds; the
    # better of the two is still within budget.
    if values[greedy].sum() > values[exact].sum() + 1e-9:
        exact = greedy.copy()
    chosen = exact if request.solver == "exact" else greedy

    order = np.argsort(-tpis.to_numpy(dtype=float), kind="stable")
    rank = np.empty(len(df), dtype=int)
    rank[order] = np.arange(1, len(df) + 1)

    wards = []
    for i in order:
        status = "selected" if chosen[i] else ("water" if valid[i] and not water_ok[i] else
                                               ("invalid" if not valid[i] else "not_selected"))
        wards.append({
            "ward_name": str(df.at[i, "ward_name"]) if "ward_name" in df else f"Ward {i + 1}",
            "rank": int(rank[i]),
            "tpis": float(tpis.iat[i]),
            "factors": {k: (None if pd.isna(table.at[i, k]) else round(float(table.at[i, k]), 3)) for k in weights},
            "trees": int(trees[i]),
            "cost": None if not np.isfinite(costs[i]) else round(float(costs[i]), 2),
            "dist_to_water_m": None if not np.isfinite(distance[i]) else round(float(distance[i]), 1),
            "priority": str(df.at[i, "Priority"]) if "Priority" in df else None,
            "status": status,
            "selected_greedy": bool(greedy[i]),
            "selected_exact": bool(exact[i]),
        })

    s_greedy = _summary(greedy, np.where(eligible, costs, 0), values, trees, request.budget)
    s_exact = _summary(exact, np.where(eligible, costs, 0), values, trees, request.budget)
    gap = 0.0 if s_exact["tpis_total"] <= 0 else round(100 * (1 - s_greedy["tpis_total"] / s_exact["tpis_total"]), 2)
    return {
        "budget": request.budget,
        "solver": request.solver,
        "weights": weights,
        "factors_used": available,
        "score_source": score_source,
        "vulnerability_indicators": used,
        "missing_indicators": missing,
        "max_water_distance_m": request.max_water_distance_m,
        "counts": {
            "wards": len(df),
            "eligible": int(eligible.sum()),
            "water_excluded": int((valid & ~water_ok).sum()),
            "invalid": int((~valid).sum()),
        },
        "greedy": s_greedy,
        "exact": {**s_exact, "cost_unit": unit},
        "greedy_gap_pct": gap,
        "wards": wards,
    }
