"""OpenStreetMap road mask on the analysis grid (improvement #10).

At 10 m a road is often classed as bare ground, so the land-cover model
counts it as plantable. This fetches drivable roads from the Overpass API,
buffers each by a typical width for its class, and rasterises them onto the
impact grid. The mask is cached per grid in data/cache/, so a city is
fetched once. Only the map's bounding box is sent to Overpass.

Buildings are not fetched: at 10 m they are already the model's built-up
class, and a city's footprints are far larger to download.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.features import rasterize
from rasterio.warp import transform_bounds
from shapely.geometry import LineString, mapping
from shapely.ops import transform as shp_transform
from pyproj import Transformer

from backend.settings import DATA_DIR

# Main server first, then public mirrors when it is busy or down.
OVERPASS_URLS = ("https://overpass-api.de/api/interpreter",
                 "https://overpass.kumi.systems/api/interpreter")
USER_AGENT = "CanopyAI/1.0"
CHUNK_DEG = 0.1
REQUEST_TIMEOUT_S = 240
RETRIES = 4
SPLIT_DEPTH = 2          # a failing chunk is retried as 4, then 16 smaller boxes

# Typical carriageway + verge width (m) by OSM highway class.
ROAD_WIDTH_M = {
    "motorway": 20, "trunk": 16, "primary": 14, "secondary": 12, "tertiary": 10,
    "motorway_link": 8, "trunk_link": 8, "primary_link": 8, "secondary_link": 8, "tertiary_link": 8,
    "residential": 7, "unclassified": 7, "living_street": 6,
}


def _cache_path(profile: dict, name: str = "osm_roads") -> Path:
    key = json.dumps([str(profile["crs"]), list(profile["transform"])[:6], profile["width"], profile["height"]])
    digest = hashlib.sha256(key.encode()).hexdigest()[:16]
    return DATA_DIR / "cache" / f"{name}_{digest}.tif"


def _chunks(west, south, east, north, step=None):
    """Bounding boxes (south, west, north, east) of at most step x step degrees."""
    step = step or CHUNK_DEG
    rows = max(1, math.ceil((north - south) / step - 1e-9))
    cols = max(1, math.ceil((east - west) / step - 1e-9))
    for r in range(rows):
        for c in range(cols):
            yield (south + r * step, west + c * step,
                   min(south + (r + 1) * step, north), min(west + (c + 1) * step, east))


ROAD_QUERY = 'way["highway"~"^(' + "|".join(ROAD_WIDTH_M) + ')$"]({bbox});out tags geom qt;'


def _query(bbox, body: str = ROAD_QUERY) -> list:
    """Overpass elements for one box. body is an Overpass QL statement with {bbox}."""
    box = f"{bbox[0]:.5f},{bbox[1]:.5f},{bbox[2]:.5f},{bbox[3]:.5f}"
    q = f'[out:json][timeout:{REQUEST_TIMEOUT_S - 30}];' + body.replace("{bbox}", box)
    last = None
    for attempt in range(RETRIES):
        url = OVERPASS_URLS[attempt % len(OVERPASS_URLS)]
        try:
            r = requests.post(url, data={"data": q}, headers={"User-Agent": USER_AGENT},
                              timeout=REQUEST_TIMEOUT_S)
            if r.status_code == 200:
                return r.json().get("elements", [])
            last = f"HTTP {r.status_code}"
        except (requests.RequestException, ValueError) as error:
            last = str(error)
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Overpass request failed: {last}")


def _query_split(bbox, depth: int | None = None, body: str = ROAD_QUERY) -> list:
    """_query, retrying a dense box that fails as four quarters."""
    depth = SPLIT_DEPTH if depth is None else depth
    try:
        return _query(bbox, body)
    except RuntimeError:
        if depth <= 0:
            raise
    s, w, n, e = bbox
    mid_lat, mid_lon = (s + n) / 2, (w + e) / 2
    out, seen = [], set()
    for q in ((s, w, mid_lat, mid_lon), (s, mid_lon, mid_lat, e), (mid_lat, w, n, mid_lon), (mid_lat, mid_lon, n, e)):
        for el in _query_split(q, depth - 1, body):
            key = (el.get("type"), el.get("id"))
            if el.get("id") is None or key not in seen:
                seen.add(key)
                out.append(el)
    return out


def _road_shapes(elements, to_grid, pixel, metres_per_unit=1.0):
    """Buffered road polygons in grid units (metres, or degrees on a lat/lon grid)."""
    for way in elements:
        width = ROAD_WIDTH_M.get(way.get("tags", {}).get("highway"))
        coords = [(p["lon"], p["lat"]) for p in way.get("geometry", []) if "lon" in p]
        if not width or len(coords) < 2:
            continue
        line = shp_transform(to_grid, LineString(coords))
        # Buffer by half the width; at least half a pixel so thin roads stay.
        yield mapping(line.buffer(max(width / 2 / metres_per_unit, pixel / 2), cap_style=2)), 1


def fetch_mask(reference_path, name: str, body: str, make_shapes, label: str = "features",
               use_cache: bool = True, log=print):
    """(mask, info): OpenStreetMap features rasterised onto the reference grid.

    make_shapes(elements, to_grid, pixel, metres_per_unit) yields (geometry,
    value) pairs; values are OR-ed, so they can be bit flags. The result is
    cached per grid in data/cache/<name>_<grid hash>.tif, and finished chunks
    are kept so a failed fetch resumes where it stopped. mask is None when
    Overpass could not be reached (info["error"] says why).
    """
    with rasterio.open(reference_path) as ref:
        profile = ref.profile.copy()
        bounds = ref.bounds
        crs = ref.crs
    cache = _cache_path(profile, name)
    if use_cache and cache.exists():
        with rasterio.open(cache) as src:
            return src.read(1), {"source": "cache", "path": str(cache)}

    west, south, east, north = transform_bounds(crs, "EPSG:4326", *bounds)
    to_grid = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    pixel = abs(profile["transform"].a)
    # ~111 km per degree; good enough for widths on a lat/lon grid.
    metres_per_unit = 111_320.0 if crs.is_geographic else 1.0
    mask = np.zeros((profile["height"], profile["width"]), dtype=np.uint8)
    chunks = list(_chunks(west, south, east, north))
    parts = cache.parent / (cache.stem + "_parts")
    parts.mkdir(parents=True, exist_ok=True)
    found = 0
    try:
        for i, bbox in enumerate(chunks, 1):
            done = parts / f"chunk_{i:03d}.npz"
            if done.exists():
                with np.load(done) as saved:
                    mask |= saved["part"]
                    found += int(saved["count"])
                continue
            elements = _query_split(bbox, body=body)
            found += len(elements)
            shapes = list(make_shapes(elements, to_grid, pixel, metres_per_unit))
            part = np.zeros_like(mask)
            for value in sorted({v for _, v in shapes}):
                layer = [g for g, v in shapes if v == value]
                part |= rasterize(layer, out_shape=mask.shape, transform=profile["transform"],
                                  fill=0, default_value=value, dtype="uint8")
            mask |= part
            np.savez_compressed(done, part=part, count=len(elements))
            log(f"[osm] {name} chunk {i}/{len(chunks)}: {len(elements)} {label}")
    except RuntimeError as error:
        return None, {"source": "unavailable", "error": str(error),
                      "chunks_done": len(list(parts.glob("chunk_*.npz"))), "chunks": len(chunks)}

    cache.parent.mkdir(parents=True, exist_ok=True)
    out = profile.copy()
    out.update(driver="GTiff", count=1, dtype="uint8", nodata=None, compress="lzw")
    with rasterio.open(cache, "w", **out) as dst:
        dst.write(mask, 1)
    for done in parts.glob("chunk_*.npz"):
        done.unlink()
    parts.rmdir()
    return mask, {"source": "overpass", label: found, "chunks": len(chunks), "path": str(cache)}


def road_mask(reference_path, use_cache: bool = True, log=print):
    """(mask, info). mask is bool on the reference grid (True = road), or
    None when OpenStreetMap could not be reached (info["error"] says why)."""
    mask, info = fetch_mask(reference_path, "osm_roads", ROAD_QUERY, _road_shapes, "roads", use_cache, log)
    return (None if mask is None else mask.astype(bool)), info
