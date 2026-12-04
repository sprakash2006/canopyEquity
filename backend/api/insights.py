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
