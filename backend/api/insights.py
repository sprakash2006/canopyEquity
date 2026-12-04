"""Results that back up the ranking: model accuracy (#4), weight sensitivity
(#5), the fitted cooling model (#7), and the multi-year phased plan (#9)."""

from __future__ import annotations

import json

import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.config import MAINTENANCE_COST_PER_TREE_PER_YEAR, MAINTENANCE_YEARS, SAPLING_SURVIVAL_RATE
from backend.recommendation_engine.phasing import phased_plan
from backend.settings import OUTPUT_DIR

router = APIRouter(tags=["insights"])


def _json(name: str) -> dict:
    path = OUTPUT_DIR / name
    if not path.is_file():
        return {"available": False}
    try:
        return {"available": True, **json.loads(path.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return {"available": False}


@router.get("/model-evaluation")
def model_evaluation():
    return _json("model_evaluation.json")


@router.get("/sensitivity")
def sensitivity():
    return _json("sensitivity.json")


@router.get("/cooling-model")
def cooling_model():
    return _json("cooling_model.json")


class PhasedPlanRequest(BaseModel):
    annual_budget: float = Field(gt=0, le=1e11)
    years: int = Field(5, ge=1, le=20)
    survival_rate: float = Field(SAPLING_SURVIVAL_RATE, gt=0, le=1)
    maintenance_cost_per_tree_per_year: float = Field(MAINTENANCE_COST_PER_TREE_PER_YEAR, ge=0, le=100_000)
    maintenance_years: int = Field(MAINTENANCE_YEARS, ge=0, le=20)


@router.get("/phased-plan/defaults")
def phased_plan_defaults():
    return {"survival_rate": SAPLING_SURVIVAL_RATE,
            "maintenance_cost_per_tree_per_year": MAINTENANCE_COST_PER_TREE_PER_YEAR,
            "maintenance_years": MAINTENANCE_YEARS, "years": 5}


@router.post("/phased-plan")
def phased(request: PhasedPlanRequest):
    path = OUTPUT_DIR / "final_recommendations.csv"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Run the pipeline before planning.")
    return phased_plan(pd.read_csv(path), request.annual_budget, request.years,
                       survival_rate=request.survival_rate,
                       maintenance_cost=request.maintenance_cost_per_tree_per_year,
                       maintenance_years=request.maintenance_years)


@router.get("/species-catalogue")
def species_catalogue():
    from backend.recommendation_engine.species_recommender import NOTE, catalogue_records
    return {"species": catalogue_records(), "note": NOTE}


@router.get("/land-summary")
def land_summary():
    """City totals for plantable land, street trees and the fixed-range need (#5, #6, #8)."""
    path = OUTPUT_DIR / "final_recommendations.csv"
    if not path.is_file():
        return {"available": False}
    df = pd.read_csv(path)

    def total(column):
        return float(pd.to_numeric(df[column], errors="coerce").sum()) if column in df else None

    raw, final = total("Plantable_Area_Raw_m2"), total("Plantable_Area_m2")
    need = pd.to_numeric(df["Absolute_Need_Score"], errors="coerce") if "Absolute_Need_Score" in df else None
    return {
        "available": True,
        "plantable_raw_km2": None if raw is None else round(raw / 1e6, 2),
        "plantable_km2": None if final is None else round(final / 1e6, 2),
        "plantable_public_km2": None if total("Plantable_Public_Area_m2") is None
        else round(total("Plantable_Public_Area_m2") / 1e6, 2),
        "street_verge_km": None if total("Street_Verge_m") is None else round(total("Street_Verge_m") / 1000, 1),
        "ground_trees": total("Ground_Trees"),
        "street_trees": total("Street_Trees"),
        "wards_with_street_trees": int((pd.to_numeric(df["Street_Trees"], errors="coerce") > 0).sum())
        if "Street_Trees" in df else None,
        "wards_without_trees": int((pd.to_numeric(df["Recommended_Trees"], errors="coerce") <= 0).sum())
        if "Recommended_Trees" in df else None,
        "absolute_need_mean": None if need is None or need.isna().all() else round(float(need.mean()), 2),
        "absolute_need_max": None if need is None or need.isna().all() else round(float(need.max()), 2),
    }
