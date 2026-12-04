"""Multi-year phased planting plan (improvement #9).

Each year has one budget that must cover two things:
  1. maintenance (watering, guards, care) of every surviving tree planted in
     the last MAINTENANCE_YEARS years, at a cost per tree per year, and
  2. new planting with what is left, ward by ward in Priority-score order,
     at each ward's own cost per tree.

Saplings that die in establishment (1 - survival rate) are lost and not
replanted. Survivors are what count for CO2 and canopy.
"""

from __future__ import annotations

import math

import pandas as pd

from backend.config import (
    CO2_KG_PER_TREE_PER_YEAR, COST_PER_TREE, MAINTENANCE_COST_PER_TREE_PER_YEAR,
    MAINTENANCE_YEARS, SAPLING_SURVIVAL_RATE,
)


def _cost_per_tree(row) -> float:
    trees = pd.to_numeric(row.get("Recommended_Trees"), errors="coerce")
    budget = pd.to_numeric(row.get("Estimated_Budget"), errors="coerce")
    if pd.notna(trees) and trees > 0 and pd.notna(budget) and budget > 0:
        return float(budget) / float(trees)
    return float(COST_PER_TREE)


def phased_plan(wards: pd.DataFrame, annual_budget: float, years: int,
                survival_rate: float = SAPLING_SURVIVAL_RATE,
                maintenance_cost: float = MAINTENANCE_COST_PER_TREE_PER_YEAR,
                maintenance_years: int = MAINTENANCE_YEARS) -> dict:
    if annual_budget <= 0 or years < 1:
        raise ValueError("annual_budget must be > 0 and years >= 1")
    if not 0 < survival_rate <= 1:
        raise ValueError("survival_rate must be in (0, 1]")

    df = wards.copy()
    df["Composite_Score"] = pd.to_numeric(df.get("Composite_Score"), errors="coerce")
    df = df.sort_values("Composite_Score", ascending=False, na_position="last", kind="stable")
    queue = []
    for _, row in df.iterrows():
        target = pd.to_numeric(row.get("Recommended_Trees"), errors="coerce")
        if pd.isna(target) or target <= 0:
            continue
        queue.append({"ward_name": str(row.get("ward_name", "Unnamed ward")),
                      "remaining": int(target), "target": int(target),
                      "cost": _cost_per_tree(row), "planted": 0, "start_year": None, "end_year": None})

    cohorts = []          # (year planted, surviving trees)
    schedule = []
    total_planted = total_surviving = 0
    total_planting = total_maintenance = 0.0

    for year in range(1, years + 1):
        # A cohort is cared for in each of the maintenance_years after the year it was planted.
        in_care = sum(n for y, n in cohorts if 0 < year - y <= maintenance_years)
        maintenance = in_care * maintenance_cost
        if maintenance > annual_budget:
            # Not even care is affordable: spend it all on care, plant nothing.
            maintenance = annual_budget
        available = annual_budget - maintenance
        planted = 0
        spent = 0.0
        started, finished = [], []
        for ward in queue:
            if ward["remaining"] <= 0:
                continue
            affordable = math.floor((available - spent) / ward["cost"] + 1e-9)
            if affordable <= 0:
                continue
            n = min(ward["remaining"], affordable)
            if ward["start_year"] is None:
                ward["start_year"] = year
                started.append(ward["ward_name"])
            ward["remaining"] -= n
            ward["planted"] += n
            planted += n
            spent += n * ward["cost"]
            if ward["remaining"] == 0:
                ward["end_year"] = year
                finished.append(ward["ward_name"])
        survivors = int(round(planted * survival_rate))
        if planted:
            cohorts.append((year, survivors))
        total_planted += planted
        total_surviving += survivors
        total_planting += spent
        total_maintenance += maintenance
        schedule.append({
            "year": year,
            "trees_planted": planted,
            "trees_surviving": survivors,
            "trees_in_care": in_care,
            "planting_cost": round(spent, 2),
            "maintenance_cost": round(maintenance, 2),
            "unspent": round(annual_budget - maintenance - spent, 2),
            "wards_started": started,
            "wards_completed": finished,
            "cumulative_surviving_trees": total_surviving,
            "co2_tons_per_year_at_maturity": round(total_surviving * CO2_KG_PER_TREE_PER_YEAR / 1000, 2),
        })

    complete = sum(1 for w in queue if w["remaining"] == 0)
    return {
        "annual_budget": annual_budget,
        "years": years,
        "assumptions": {
            "survival_rate": survival_rate,
            "maintenance_cost_per_tree_per_year": maintenance_cost,
            "maintenance_years": maintenance_years,
            "co2_kg_per_tree_per_year_at_maturity": CO2_KG_PER_TREE_PER_YEAR,
            "losses_replanted": False,
        },
        "totals": {
            "trees_planted": total_planted,
            "trees_surviving": total_surviving,
            "planting_cost": round(total_planting, 2),
            "maintenance_cost": round(total_maintenance, 2),
            "wards_completed": complete,
            "wards_started": sum(1 for w in queue if w["start_year"] is not None),
            "wards_total": len(queue),
            "co2_tons_per_year_at_maturity": round(total_surviving * CO2_KG_PER_TREE_PER_YEAR / 1000, 2),
        },
        "schedule": schedule,
        "wards": [{k: w[k] for k in ("ward_name", "target", "planted", "start_year", "end_year")}
                  for w in queue if w["start_year"] is not None],
    }
