"""Absolute need score on fixed ranges (improvement #8).

The Priority score is relative: every run rescales its inputs to that run,
so 80 in Delhi and 80 in another city, or in Delhi next year, are not the
same need. This score uses fixed physical ranges instead:

    heat        land surface temperature, 30 C -> 0, 50 C -> 1
    canopy      1 - canopy share (already absolute)
    vegetation  NDVI 0.6 -> 0, NDVI 0 -> 1

combined with the benefit weights (heat 0.35, canopy 0.30, vegetation 0.15,
rescaled to sum 1) and shown 0-100. Vulnerability is left out because the
Census index is built relative to each city's wards.

It is comparable across runs only when the inputs are: the same season of
temperature data, and the same land-cover model.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.config import ABSOLUTE_LST_RANGE_C, ABSOLUTE_NDVI_RANGE, ABSOLUTE_WEIGHTS

COLUMNS = {"heat": ("Mean_LST_C", "Abs_Heat"), "canopy": ("Canopy_Fraction", "Abs_Canopy_Deficit"),
           "vegetation": ("Mean_NDVI", "Abs_Vegetation_Deficit")}


def _scale(values, zero, full):
    return ((values - zero) / (full - zero)).clip(0, 1)


def add(wards: pd.DataFrame) -> tuple[pd.DataFrame, dict | None]:
    """Adds Abs_* factors and Absolute_Need_Score; returns the scale used."""
    parts = {}
    if "Mean_LST_C" in wards:
        parts["heat"] = _scale(pd.to_numeric(wards["Mean_LST_C"], errors="coerce"), *ABSOLUTE_LST_RANGE_C)
    if "Canopy_Fraction" in wards:
        parts["canopy"] = (1 - pd.to_numeric(wards["Canopy_Fraction"], errors="coerce")).clip(0, 1)
    if "Mean_NDVI" in wards:
        parts["vegetation"] = _scale(pd.to_numeric(wards["Mean_NDVI"], errors="coerce"), *ABSOLUTE_NDVI_RANGE)
    parts = {k: v for k, v in parts.items() if v.notna().any()}
    if not parts:
        return wards, None
    for key, series in parts.items():
        wards[COLUMNS[key][1]] = series.round(4)
    total = sum(ABSOLUTE_WEIGHTS[k] for k in parts)
    score = sum(ABSOLUTE_WEIGHTS[k] * parts[k] for k in parts) / total
    wards["Absolute_Need_Score"] = (100 * score).round(2)
    scale = {
        "scale": "fixed_ranges",
        "factors": {k: {"weight": round(ABSOLUTE_WEIGHTS[k] / total, 4)} for k in parts},
        "ranges": {"lst_c": list(ABSOLUTE_LST_RANGE_C), "ndvi": list(ABSOLUTE_NDVI_RANGE)},
        "city_mean": round(float(np.nanmean(wards["Absolute_Need_Score"])), 2),
        "note": "Comparable across runs when the inputs are the same season and model.",
    }
    return wards, scale
