"""Hexagon aggregation and pixel windows of the impact-score raster.

GET /impact/sources                 rasters available (current run + archived runs)
GET /impact/hexagons?source=        hexagon grid with per-hex impact statistics
GET /impact/pixels?source=&hex=     native-resolution pixel scores inside one hexagon

Hexagons are pointy-top, laid out in axial coordinates (q, r) in the raster's
own projected CRS (metres), so every hexagon covers the same ground area.
"""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import rasterio
from fastapi import APIRouter, HTTPException, Query
from rasterio.warp import transform as warp_transform
from rasterio.windows import Window

from backend.settings import OUTPUT_DIR

router = APIRouter(prefix="/impact", tags=["impact"])

RASTER_NAME = "impact_score.tif"
TARGET_HEXAGONS = 600          # hexagon size is chosen to give about this many
MAX_AGG_CELLS = 1500           # longest side of the grid used for aggregation
MAX_PIXEL_SIDE = 400           # longest side of a pixel window sent to the client
MIN_VALID_SHARE = 0.2          # drop hexagons mostly outside the raster
SQRT3 = math.sqrt(3.0)
_RUN_ID = re.compile(r"^run_[0-9A-Za-z_]+$")


# ---------------------------------------------------------------- sources

def _run_dir() -> Path:
    return OUTPUT_DIR / "runs"


def _source_path(source: str) -> Path:
    if source == "current":
        path = OUTPUT_DIR / RASTER_NAME
    elif _RUN_ID.match(source or ""):
        path = _run_dir() / source / RASTER_NAME
    else:
        raise HTTPException(status_code=422, detail="Unknown impact source.")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No impact-score raster for this source.")
    return path


def _read_scores(src, out_shape=None) -> np.ndarray:
    data = src.read(1, out_shape=out_shape).astype("float32")
    if src.nodata is not None and not np.isnan(src.nodata):
        data[data == src.nodata] = np.nan
    data[~np.isfinite(data)] = np.nan
    return data


@lru_cache(maxsize=32)
def _source_stats(path: str, mtime: float) -> dict:
    with rasterio.open(path) as src:
        step = max(1, math.ceil(max(src.width, src.height) / 600))
        data = _read_scores(src, (max(1, src.height // step), max(1, src.width // step)))
        valid = np.isfinite(data)
        top = float(np.nanmax(data)) if valid.any() else 0.0
        return {
            "width": src.width,
            "height": src.height,
            "resolution_m": float(abs(src.res[0])),
            "crs": str(src.crs),
            "max_score": round(top, 2),
            "has_scores": bool(top > 0),
        }


def _created_at(run_dir: Path) -> str | None:
    try:
        return json.loads((run_dir / "metadata.json").read_text(encoding="utf-8")).get("created_at")
    except (OSError, ValueError):
        return None


@router.get("/sources")
def sources():
    items = []
    candidates = [("current", OUTPUT_DIR / RASTER_NAME, None)]
    if _run_dir().is_dir():
        for run in sorted(_run_dir().iterdir(), reverse=True):
            if _RUN_ID.match(run.name):
                candidates.append((run.name, run / RASTER_NAME, _created_at(run)))
    for source, path, created in candidates:
        if not path.is_file():
            continue
        try:
            stats = _source_stats(str(path), path.stat().st_mtime)
        except rasterio.errors.RasterioError:
            continue
        items.append({"source": source, "created_at": created, **stats})
    return {"sources": items}


# ---------------------------------------------------------------- hex maths

def _hex_size(width_m: float, height_m: float) -> float:
    size = math.sqrt(width_m * height_m / (TARGET_HEXAGONS * 1.5 * SQRT3))
    return max(50.0, round(size / 50.0) * 50.0)


def _axial(x: np.ndarray, y: np.ndarray, size: float):
    """Projected metres (relative to the grid origin) -> rounded axial (q, r)."""
    qf = (SQRT3 / 3.0 * x - y / 3.0) / size
    rf = (2.0 / 3.0 * y) / size
    sf = -qf - rf
    q, r, s = np.round(qf), np.round(rf), np.round(sf)
    dq, dr, ds = np.abs(q - qf), np.abs(r - rf), np.abs(s - sf)
    fix_q = (dq > dr) & (dq > ds)
    fix_r = ~fix_q & (dr > ds)
    q = np.where(fix_q, -r - s, q)
    r = np.where(fix_r, -q - s, r)
    return q.astype(np.int64), r.astype(np.int64)


def _hex_corners(q: int, r: int, size: float, origin):
    cx = origin[0] + size * (SQRT3 * q + SQRT3 / 2.0 * r)
    cy = origin[1] + size * 1.5 * r
    angles = [math.radians(60 * i - 30) for i in range(6)]
    return [(cx + size * math.cos(a), cy + size * math.sin(a)) for a in angles]


def _to_lonlat(crs, xs, ys):
    lons, lats = warp_transform(crs, "EPSG:4326", list(xs), list(ys))
    return lons, lats


def _parse_hex(hex_id: str):
    match = re.fullmatch(r"(-?\d+)_(-?\d+)", hex_id or "")
    if not match:
        raise HTTPException(status_code=422, detail="Hexagon id must look like 'q_r'.")
    return int(match.group(1)), int(match.group(2))


@lru_cache(maxsize=8)
def _hexagons(path: str, mtime: float) -> dict:
    with rasterio.open(path) as src:
        bounds, crs = src.bounds, src.crs
        if crs is None or not crs.is_projected:
            raise HTTPException(status_code=422, detail="Impact raster must use a projected CRS.")
        step = max(1, math.ceil(max(src.width, src.height) / MAX_AGG_CELLS))
        rows, cols = src.height // step, src.width // step
        data = _read_scores(src, (rows, cols))

    width_m, height_m = bounds.right - bounds.left, bounds.top - bounds.bottom
    size = _hex_size(width_m, height_m)
    origin = (bounds.left, bounds.bottom)
    cell_w, cell_h = width_m / cols, height_m / rows

    xs = (np.arange(cols) + 0.5) * cell_w
    ys = height_m - (np.arange(rows) + 0.5) * cell_h
    gx, gy = np.meshgrid(xs, ys)
    q, r = _axial(gx.ravel(), gy.ravel(), size)
    values = data.ravel()

    keys = (q - q.min()) * 100000 + (r - r.min())
    order = np.argsort(keys, kind="stable")
    keys, q, r, values = keys[order], q[order], r[order], values[order]
    starts = np.flatnonzero(np.r_[True, keys[1:] != keys[:-1]])
    ends = np.r_[starts[1:], len(keys)]

    hex_area = 1.5 * SQRT3 * size * size
    full_cells = hex_area / (cell_w * cell_h)
    features = []
    for start, end in zip(starts, ends):
        vals = values[start:end]
        valid = vals[np.isfinite(vals)]
        if valid.size < MIN_VALID_SHARE * full_cells:
            continue
        plantable = valid[valid > 0]
        hq, hr = int(q[start]), int(r[start])
        corners = _hex_corners(hq, hr, size, origin)
        lons, lats = _to_lonlat(crs, [c[0] for c in corners], [c[1] for c in corners])
        ring = [[round(lon, 6), round(lat, 6)] for lon, lat in zip(lons, lats)]
        ring.append(ring[0])
        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {
                "id": f"{hq}_{hr}",
                "mean_score": round(float(valid.mean()), 2),
                "plantable_mean": round(float(plantable.mean()), 2) if plantable.size else 0.0,
                "max_score": round(float(valid.max()), 2),
                "plantable_share": round(float(plantable.size / valid.size), 4),
            },
        })

    features.sort(key=lambda f: f["properties"]["mean_score"], reverse=True)
    for rank, feature in enumerate(features, start=1):
        feature["properties"]["rank"] = rank
    return {
        "type": "FeatureCollection",
        "features": features,
        "hex_size_m": size,
        "hex_area_ha": round(hex_area / 10000.0, 1),
        "resolution_m": float(cell_w),
    }


@router.get("/hexagons")
def hexagons(source: str = Query("current")):
    path = _source_path(source)
    result = _hexagons(str(path), path.stat().st_mtime)
    return {"source": source, **result}


@router.get("/pixels")
def pixels(source: str = Query("current"), hex: str = Query(...)):
    hq, hr = _parse_hex(hex)
    path = _source_path(source)
    with rasterio.open(path) as src:
        bounds, crs = src.bounds, src.crs
        if crs is None or not crs.is_projected:
            raise HTTPException(status_code=422, detail="Impact raster must use a projected CRS.")
        size = _hex_size(bounds.right - bounds.left, bounds.top - bounds.bottom)
        corners = _hex_corners(hq, hr, size, (bounds.left, bounds.bottom))
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        inv = ~src.transform
        cols_rows = [inv * (x, y) for x, y in zip(xs, ys)]
        c0 = max(0, int(math.floor(min(c for c, _ in cols_rows))))
        c1 = min(src.width, int(math.ceil(max(c for c, _ in cols_rows))))
        r0 = max(0, int(math.floor(min(r for _, r in cols_rows))))
        r1 = min(src.height, int(math.ceil(max(r for _, r in cols_rows))))
        if c1 <= c0 or r1 <= r0:
            raise HTTPException(status_code=404, detail="Hexagon is outside the raster.")
        window = Window(c0, r0, c1 - c0, r1 - r0)
        step = max(1, math.ceil(max(window.width, window.height) / MAX_PIXEL_SIDE))
        out_shape = (max(1, int(window.height) // step), max(1, int(window.width) // step))
        data = src.read(1, window=window, out_shape=out_shape).astype("float32")
        if src.nodata is not None and not np.isnan(src.nodata):
            data[data == src.nodata] = np.nan
        win_transform = src.window_transform(window)
        res = abs(src.res[0]) * step

    rows, cols = data.shape
    left, top = win_transform.c, win_transform.f
    right, bottom = left + cols * res, top - rows * res

    # Mask pixels whose centre lies outside the hexagon.
    px = left + (np.arange(cols) + 0.5) * res - bounds.left
    py = top - (np.arange(rows) + 0.5) * res - bounds.bottom
    gx, gy = np.meshgrid(px, py)
    q, r = _axial(gx.ravel(), gy.ravel(), size)
    inside = ((q == hq) & (r == hr)).reshape(rows, cols)
    data[~inside] = np.nan

    valid = data[np.isfinite(data)]
    if valid.size == 0:
        raise HTTPException(status_code=404, detail="No impact scores inside this hexagon.")
    plantable = valid[valid > 0]

    lons, lats = _to_lonlat(crs, [left, right, right, left], [top, top, bottom, bottom])
    hex_lons, hex_lats = _to_lonlat(crs, xs, ys)
    ring = [[round(lon, 6), round(lat, 6)] for lon, lat in zip(hex_lons, hex_lats)]
    ring.append(ring[0])

    histogram, edges = np.histogram(valid, bins=10, range=(0.0, 100.0))
    values = np.where(np.isfinite(data), np.round(data, 1), np.nan)
    return {
        "source": source,
        "hex": hex,
        "width": cols,
        "height": rows,
        "pixel_size_m": res,
        "bounds": {"south": min(lats), "west": min(lons), "north": max(lats), "east": max(lons)},
        "hexagon": {"type": "Polygon", "coordinates": [ring]},
        "values": [[None if not np.isfinite(v) else float(v) for v in row] for row in values],
        "stats": {
            "pixels": int(valid.size),
            "plantable_pixels": int(plantable.size),
            "mean_score": round(float(valid.mean()), 2),
            "plantable_mean": round(float(plantable.mean()), 2) if plantable.size else 0.0,
            "max_score": round(float(valid.max()), 2),
            "p90_score": round(float(np.percentile(valid, 90)), 2),
            "area_ha": round(valid.size * res * res / 10000.0, 1),
        },
        "histogram": [
            {"from": float(edges[i]), "to": float(edges[i + 1]), "count": int(histogram[i])}
            for i in range(len(histogram))
        ],
    }
