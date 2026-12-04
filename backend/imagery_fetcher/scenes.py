"""Scene choice, coverage and cloud checks for city fetches (issue #15).

Before: the fetcher took the single least-cloudy Sentinel-2 tile that merely
touched the polygon's bounding box (a city on a tile edge came back half
empty), ranked by the whole tile's cloud figure rather than cloud over the
city, and the LST layer used one unmasked Landsat scene up to 120 days away.

These helpers are pure (no network) so the rules can be tested:
  * group STAC items by acquisition date, so tiles from one pass can be
    mosaicked;
  * measure how much of the polygon a date's footprints cover;
  * order Sentinel candidates (coverage first, then cloud) and Landsat
    candidates (closest to the Sentinel date, then cloud);
  * Landsat QA_PIXEL and Sentinel SCL cloud masks;
  * first-valid mosaicking and in-polygon coverage on a raster grid.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
from shapely.geometry import shape
from shapely.ops import unary_union

# Sentinel-2 SCL classes treated as unusable: saturated/defective, cloud
# shadow, cloud medium/high probability, thin cirrus.
SCL_CLOUD_CLASSES = (1, 3, 8, 9, 10)

# Landsat Collection 2 QA_PIXEL bits that mark a pixel unusable:
# 0 fill, 1 dilated cloud, 2 cirrus, 3 cloud, 4 cloud shadow.
LANDSAT_BAD_BITS = (0, 1, 2, 3, 4)


def item_date(item) -> str:
    """'YYYY-MM-DD' of an item's acquisition."""
    value = item.properties.get("datetime") or item.properties.get("start_datetime") or ""
    return str(value)[:10]


def days_between(a: str, b: str) -> int | None:
    try:
        return abs((datetime.fromisoformat(a[:10]) - datetime.fromisoformat(b[:10])).days)
    except (TypeError, ValueError):
        return None


def group_by_date(items) -> dict[str, list]:
    """Items acquired on the same day (one satellite pass), least cloudy first."""
    groups: dict[str, list] = {}
    for item in items:
        groups.setdefault(item_date(item), []).append(item)
    for members in groups.values():
        members.sort(key=lambda i: i.properties.get("eo:cloud_cover", 100))
    return groups


def footprint_coverage(items, polygon) -> float:
    """Share (0..1) of the polygon inside the union of the items' footprints."""
    polygon = shape(polygon) if isinstance(polygon, dict) else polygon
    if polygon.is_empty or polygon.area == 0:
        return 0.0
    footprints = [shape(i.geometry) for i in items if getattr(i, "geometry", None)]
    if not footprints:
        return 0.0
    return float(unary_union(footprints).intersection(polygon).area / polygon.area)


def _mean_cloud(items) -> float:
    return float(np.mean([i.properties.get("eo:cloud_cover", 100) for i in items]))


def rank_sentinel_dates(items, polygon, min_coverage: float) -> list[dict]:
    """Candidate dates whose tiles together cover the polygon, best first.

    Each entry: {"date", "items", "coverage", "cloud"}. Only dates with
    footprint coverage >= min_coverage are returned; within those, lower
    mean tile cloud first, then the more recent date.
    """
    candidates = []
    for date, members in group_by_date(items).items():
        coverage = footprint_coverage(members, polygon)
        if coverage >= min_coverage:
            candidates.append({"date": date, "items": members,
                               "coverage": coverage, "cloud": _mean_cloud(members)})
    candidates.sort(key=lambda c: (c["cloud"], _neg_date(c["date"])))
    return candidates


def best_footprint_coverage(items, polygon) -> float:
    """Highest single-date coverage, for the error message when none passes."""
    groups = group_by_date(items)
    return max((footprint_coverage(m, polygon) for m in groups.values()), default=0.0)


def rank_landsat_dates(items, polygon, target_date: str | None, min_coverage: float) -> list[dict]:
    """Landsat dates covering the polygon, closest to the Sentinel date first.

    Without a target date, the most recent first. Ties go to lower cloud.
    """
    candidates = []
    for date, members in group_by_date(items).items():
        coverage = footprint_coverage(members, polygon)
        if coverage < min_coverage:
            continue
        gap = days_between(date, target_date) if target_date else None
        candidates.append({"date": date, "items": members, "coverage": coverage,
                           "cloud": _mean_cloud(members), "gap_days": gap})
    if target_date:
        candidates.sort(key=lambda c: (c["gap_days"] if c["gap_days"] is not None else 10**6, c["cloud"]))
    else:
        candidates.sort(key=lambda c: (_neg_date(c["date"]), c["cloud"]))
    return candidates


def _neg_date(date: str) -> int:
    """Sort key that puts later dates first."""
    try:
        return -datetime.fromisoformat(date).toordinal()
    except ValueError:
        return 0


def landsat_clear_mask(qa_pixel: np.ndarray) -> np.ndarray:
    """True where a Landsat C2 pixel is not fill, cloud, cirrus or shadow."""
    qa = np.nan_to_num(qa_pixel, nan=1).astype(np.uint16)  # NaN -> fill bit set
    bad = np.zeros(qa.shape, dtype=bool)
    for bit in LANDSAT_BAD_BITS:
        bad |= (qa >> bit) & 1 == 1
    return ~bad


def scl_cloud_mask(scl: np.ndarray) -> np.ndarray:
    """True where a Sentinel-2 SCL pixel is cloud, shadow, cirrus or defective."""
    return np.isin(np.nan_to_num(scl, nan=0).astype(np.int16), SCL_CLOUD_CLASSES)


def first_valid(stacks: list[np.ndarray], valid_band: int = 0) -> np.ndarray:
    """Mosaic same-grid stacks [bands, H, W]: each pixel from the first stack
    whose `valid_band` is finite there. Whole pixels come from one scene, so
    bands are never mixed across tiles."""
    if not stacks:
        raise ValueError("nothing to mosaic")
    out = stacks[0].copy()
    filled = np.isfinite(out[valid_band])
    for stack in stacks[1:]:
        take = ~filled & np.isfinite(stack[valid_band])
        out[:, take] = stack[:, take]
        filled |= take
    return out


def polygon_pixels(polygon, crs, transform, out_shape) -> np.ndarray:
    """Boolean mask of grid pixels inside the lon/lat polygon."""
    from rasterio.features import geometry_mask
    from rasterio.warp import transform_geom

    geom = polygon if isinstance(polygon, dict) else polygon.__geo_interface__
    projected = transform_geom("EPSG:4326", crs, geom)
    inside = geometry_mask([projected], out_shape=out_shape, transform=transform, invert=True)
    if not inside.any():  # polygon smaller than a pixel
        inside = geometry_mask([projected], out_shape=out_shape, transform=transform,
                               invert=True, all_touched=True)
    return inside


def share(values_ok: np.ndarray, inside: np.ndarray) -> float:
    """Share (0..1) of in-polygon pixels where values_ok is True."""
    total = int(inside.sum())
    return float((values_ok & inside).sum() / total) if total else 0.0
