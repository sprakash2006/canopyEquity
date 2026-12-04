"""
==========================================================
CanopyAI Configuration
==========================================================
This file contains all configurable parameters
used across the Recommendation Engine.
"""

# ==========================================================
# TREE PLANTING IMPACT SCORE WEIGHTS
# ==========================================================

TPIS_WEIGHTS = {

    "low_canopy": 0.30,

    "high_temperature": 0.25,

    "vegetation_deficit": 0.20,

    "urban_vulnerability": 0.15,

    "water_score": 0.10

}

# ==========================================================
# URBAN VULNERABILITY SCORE WEIGHTS
# ==========================================================

# Weights of the Census indicators in the Urban Vulnerability Index built for
# fetched cities (backend/imagery_fetcher/vulnerability.py). Equal, like the
# Delhi baseline UVI (data_scripts/23_vulnerability_index.py). Must sum to 1.
# Replaces the unused UVS_WEIGHTS (population 0.4 / slum 0.4 / temperature
# 0.2): heat already enters the impact score through LST, so it is not part
# of the social index (issue #18).
UVI_WEIGHTS = {

    "population_density_per_km2": 0.25,

    "slum_households_per_km2": 0.25,

    "illiteracy_share": 0.25,

    "no_piped_water_share": 0.25,

}

# ==========================================================
# TREE PLANTATION PARAMETERS
# ==========================================================

# Average plantation cost per tree (₹). Single source for the pipeline
# budgets, /planting-scenario and /budget-plan (issue #20).
COST_PER_TREE = 200

# High-priority wards get up to this share extra per tree (maintenance,
# protection) in the pipeline budget: cost = trees * COST_PER_TREE * (1 + uplift * priority).
PRIORITY_BUDGET_UPLIFT = 0.20

# CO₂ absorbed per tree per YEAR (kg), at maturity. ~21-25 kg/yr is the
# commonly cited figure for a mature urban tree. Saplings absorb far less in
# their first years, so totals built from this rate are an upper bound.
# Single source for the pipeline, the API and the legacy scripts (issue #19;
# this used to be labelled "per 10 years" while the code used it per year).
CO2_KG_PER_TREE_PER_YEAR = 25
CO2_HORIZON_YEARS = 10

# Plantable space (improvement #10): one tree per this many m² of plantable
# land (400 trees per hectare, a common block-plantation density), and the
# share of cropland counted as plantable (it is only conditionally available).
TREE_SPACING_M2 = 25
CROPLAND_PLANTABLE_SHARE = 0.5

# Phased plan (improvement #9). Assumptions, shown with every plan.
# Share of saplings alive after establishment; Indian urban drives commonly
# report 60-90 %.
SAPLING_SURVIVAL_RATE = 0.80
# Watering, guards and care per surviving tree per year (₹), for the first
# MAINTENANCE_YEARS years after planting.
MAINTENANCE_COST_PER_TREE_PER_YEAR = 60
MAINTENANCE_YEARS = 3

# Fallback only: temperature reduction per 1000 trees (°C), used when a run
# has too little data to fit cooling from its own wards (improvement #7).
TEMP_REDUCTION_PER_1000_TREES = 0.10

# Crown area of one tree at maturity (m²), to turn trees into canopy share.
# 20 m² ≈ a 5 m crown; an assumption, stated in the cooling result.
CROWN_AREA_M2_PER_TREE = 20
# A fitted cooling slope needs at least this many wards with data.
COOLING_MIN_WARDS = 10
# Cooling cap per ward (°C), as before.
MAX_COOLING_C = 2.0

# Maximum trees recommended for highest TPIS ward
MAX_TREES = 20000