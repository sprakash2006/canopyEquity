"""Input limits for /fetch-city-imagery (issue #7).

Rejects requests that would download a huge area, exhaust memory or run for
hours, before any network call is made.
"""

from __future__ import annotations

import time

import shapely
from pyproj import Geod
from shapely.geometry import shape

from backend.imagery_fetcher.sentinel_fetcher import _extract_geometry

_GEOD = Geod(ellps="WGS84")


class FetchTimeout(RuntimeError):
    """The fetch ran past its overall deadline."""


def check_deadline(deadline: float | None, stage: str) -> None:
    """Stop between steps once the overall fetch deadline has passed."""
    if deadline is not None and time.monotonic() > deadline:
        raise FetchTimeout(f"City imagery fetch timed out before {stage}.")


def _vertex_count(features) -> int:
    total = 0
    for feature in features:
        geometry = (feature or {}).get("geometry")
        if geometry:
            total += int(shapely.get_num_coordinates(shape(geometry)))
    return total


def validate_fetch_request(boundary: dict, wards: dict, *, max_area_km2: float,
                           max_wards: int, max_vertices: int) -> dict:
    """Validate the boundary and ward inputs. Raises ValueError with a
    user-facing message; returns a summary on success."""
    geometry = _extract_geometry(boundary)
    if not geometry:
        raise ValueError("Boundary has no geometry.")
    try:
        boundary_shape = shape(geometry)
    except Exception as error:  # shapely raises several types for bad input
        raise ValueError(f"Boundary geometry is not valid GeoJSON: {error}") from error

    if boundary_shape.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError(f"Boundary must be a Polygon or MultiPolygon, got {boundary_shape.geom_type}.")
    if boundary_shape.is_empty:
        raise ValueError("Boundary polygon is empty.")
    if not boundary_shape.is_valid:
        raise ValueError(f"Boundary polygon is invalid: {shapely.is_valid_reason(boundary_shape)}.")

    min_x, min_y, max_x, max_y = boundary_shape.bounds
    if min_x < -180 or max_x > 180 or min_y < -90 or max_y > 90:
        raise ValueError("Boundary coordinates must be longitude/latitude in EPSG:4326.")

    area_km2 = abs(_GEOD.geometry_area_perimeter(boundary_shape)[0]) / 1_000_000
    if area_km2 > max_area_km2:
        raise ValueError(
            f"Boundary covers {area_km2:,.0f} km², above the {max_area_km2:,.0f} km² limit "
            "(CANOPY_FETCH_MAX_AREA_KM2). Split the city into smaller areas."
        )

    if not isinstance(wards, dict) or wards.get("type") != "FeatureCollection":
        raise ValueError("wards must be a GeoJSON FeatureCollection.")
    features = wards.get("features") or []
    if not features:
        raise ValueError("wards FeatureCollection has no features.")
    if len(features) > max_wards:
        raise ValueError(f"{len(features):,} wards exceeds the {max_wards:,} limit (CANOPY_FETCH_MAX_WARDS).")

    try:
        vertices = _vertex_count(features) + int(shapely.get_num_coordinates(boundary_shape))
    except Exception as error:
        raise ValueError(f"A ward geometry is not valid GeoJSON: {error}") from error
    if vertices > max_vertices:
        raise ValueError(
            f"Inputs have {vertices:,} vertices, above the {max_vertices:,} limit "
            "(CANOPY_FETCH_MAX_VERTICES). Simplify the ward boundaries."
        )

    return {"area_km2": round(area_km2, 1), "wards": len(features), "vertices": vertices}
