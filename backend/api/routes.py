"""
==========================================================
CanopyAI
API Routes
==========================================================
"""


from fastapi import APIRouter, UploadFile, File, HTTPException, status
from pydantic import BaseModel, Field

from fastapi.encoders import jsonable_encoder

from backend.api.services import AIService

from backend.api.pipeline_state import get_pipeline


import numpy as np
import pandas as pd
import math






# ==========================================================
# UNIVERSAL JSON CLEANER
# ==========================================================


def clean_json(obj):


    if obj is None:

        return None



    # Dictionary

    if isinstance(obj, dict):

        return {

            str(k): clean_json(v)

            for k,v in obj.items()

        }




    # List

    if isinstance(obj, list):

        return [

            clean_json(x)

            for x in obj

        ]




    # Tuple

    if isinstance(obj, tuple):

        return [

            clean_json(x)

            for x in obj

        ]





    # Pandas dataframe

    if isinstance(obj, pd.DataFrame):

        return clean_json(

            obj.to_dict(
                orient="records"
            )

        )






    # Pandas series

    if isinstance(obj, pd.Series):

        return clean_json(

            obj.tolist()

        )







    # Numpy array

    if isinstance(obj,np.ndarray):

        return clean_json(

            obj.tolist()

        )







    # Numpy integer

    if isinstance(obj,np.integer):

        return int(obj)







    # Numpy float

    if isinstance(obj,np.floating):


        value=float(obj)


        if math.isnan(value) or math.isinf(value):

            return None


        return value







    # Normal python float

    if isinstance(obj,float):


        if math.isnan(obj) or math.isinf(obj):

            return None


        return obj






    return obj










# ==========================================================
# ROUTER
# ==========================================================


router = APIRouter()


class BudgetRequest(BaseModel):
    total_budget: float = Field(gt=0, le=1_000_000_000)


class PlantingScenarioRequest(BaseModel):
    trees: int = Field(gt=0, le=10_000_000)


class CityImageryRequest(BaseModel):
    """Boundary and Census-enriched wards for a new city analysis."""
    boundary: dict
    wards: dict
    max_cloud: float = Field(default=30, gt=0, le=100)


service = AIService()








# ==========================================================
# ROOT
# ==========================================================


@router.get("/")
def root():

    return {

        "project":"CanopyAI",

        "status":"Running",

        "version":"1.0.0"

    }










# ==========================================================
# HEALTH
# ==========================================================


@router.get("/health")
def health():

    return jsonable_encoder(

        clean_json(
            service.health()
        )

    )










# ==========================================================
# UPLOAD
# ==========================================================


@router.post("/upload")
async def upload(
    
    file:UploadFile = File(...)

):

    result = await service.upload(file)

    return jsonable_encoder(

        clean_json(result)

    )


@router.post("/fetch-city-imagery")
def fetch_city_imagery(request: CityImageryRequest):
    """Fetch the 10 m Sentinel stack, 30 m Landsat LST, and ward UVI.

    Each ward must include Census properties for total population, slum
    households, literate population, total households, and piped-water
    households. The resulting files are written to uploads/ and can be sent
    directly to POST /predict.
    """
    try:
        result = service.fetch_city_imagery(
            request.boundary,
            request.wards,
            max_cloud=request.max_cloud,
        )
        return jsonable_encoder(clean_json(result))
    except (ImportError, RuntimeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error










# ==========================================================
# PREDICT
# ==========================================================


@router.post("/predict", status_code=status.HTTP_202_ACCEPTED)
def predict():
    # start_prediction() launches the pipeline worker itself, so a client
    # disconnect can no longer leave the run lock held.
    result = service.start_prediction()
    return jsonable_encoder(clean_json(result))










# ==========================================================
# DASHBOARD
# ==========================================================


@router.get("/dashboard")
def dashboard():

    return jsonable_encoder(

        clean_json(

            service.dashboard()

        )

    )










# ==========================================================
# STATISTICS
# ==========================================================


@router.get("/statistics")
def statistics():

    return jsonable_encoder(

        clean_json(

            service.statistics()

        )

    )










# ==========================================================
# RECOMMENDATIONS
# ==========================================================


@router.get("/recommendations")
def recommendations():

    return jsonable_encoder(

        clean_json(

            service.recommendations()

        )

    )










# ==========================================================
# WARD RANKINGS
# ==========================================================


@router.get("/ward-rankings")
def ward_rankings():

    return jsonable_encoder(

        clean_json(

            service.ward_rankings()

        )

    )










# ==========================================================
# STATUS
# ==========================================================


@router.get("/status")
def status():

    return jsonable_encoder(

        clean_json(

            service.status()

        )

    )










# ==========================================================
# PIPELINE STATUS
# ==========================================================


@router.get("/pipeline-status")
def pipeline_status():

    return jsonable_encoder({

        "status":"success",

        "pipeline":clean_json(

            get_pipeline()

        )

    })


@router.post("/budget-plan")
def budget_plan(request: BudgetRequest):
    return jsonable_encoder(clean_json(service.budget_plan(request.total_budget)))


@router.post("/planting-scenario")
def planting_scenario(request: PlantingScenarioRequest):
    trees = request.trees
    return {
        "status": "success",
        "label": "Scenario estimates — not observed outcomes",
        "trees": trees,
        "estimated_cost_inr": trees * 200,
        "estimated_annual_co2_kg": trees * 25,
        "estimated_cooling_c": min(2.0, (trees / 20_000) * 2.0),
        "assumptions": [
            "Cost, carbon, and cooling coefficients are configurable scenario assumptions.",
            "Survival, land access, species suitability, and maintenance are not guaranteed."
        ]
    }


@router.get("/runs")
def runs():
    return jsonable_encoder(clean_json(service.runs()))
