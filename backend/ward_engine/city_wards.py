"""Ward boundaries for a fetched city (issue #30).

/fetch-city-imagery used the city's wards only for the vulnerability layer;
the ward engine always ranked Delhi's 250 wards from data/. The fetcher now
saves the city's wards as uploads/wards.geojson, listed in the runtime-layer
manifest, and the ward engine prefers it when it matches latest.tif.
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd

from backend.imagery_fetcher.vulnerability import _clean_geometries

# The first of these that a ward has becomes its ward_name.
NAME_FIELDS = ("ward_name", "name", "ward", "ward_no", "ward_id")


def _ward_names(frame: gpd.GeoDataFrame) -> list[str]:
    names = []
    for index in range(len(frame)):
        name = None
        for field in NAME_FIELDS:
            if field in frame.columns:
                value = frame[field].iloc[index]
                if isinstance(value, float) and value.is_integer():
                    value = int(value)   # ward_no 7 stays "7" when the column has gaps
                if value is not None and str(value).strip() not in ("", "nan", "None"):
                    name = str(value).strip()
                    break
        names.append(name or f"Ward {index + 1}")
    # Later steps look wards up by name; make repeats distinct.
    seen: dict[str, int] = {}
    unique = []
    for name in names:
        seen[name] = seen.get(name, 0) + 1
        unique.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    return unique


def save_city_wards(wards_geojson: dict, output_path: str | Path) -> dict:
    """Write the city's wards (EPSG:4326, repaired, each with a ward_name)."""
    features = (wards_geojson or {}).get("features") or []
    if not features:
        raise ValueError("The ward GeoJSON has no features.")
    wards = gpd.GeoDataFrame.from_features(features, crs="EPSG:4326")
    repaired = _clean_geometries(wards)
    wards["ward_name"] = _ward_names(wards)
    output_path = Path(output_path)
    wards.to_file(output_path, driver="GeoJSON")
    return {"path": str(output_path), "wards": int(len(wards)), "geometries_repaired": int(repaired)}
