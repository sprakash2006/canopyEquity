"""
==========================================================
CanopyAI
Auxiliary raster fetcher
==========================================================

Produces the extra rasters the impact engine needs when
we're not running on the pre-baked Delhi data:

    uploads/ndvi.tif        derived from Sentinel B04, B08
    uploads/worldcover.tif  ESA WorldCover 10m (remapped to 4 classes)
    uploads/lst.tif         Landsat 8/9 C2 L2 surface temperature (30 m, cloud-masked)
    uploads/rainfall.tif    uniform placeholder (0.5)

All rasters are written to the SAME grid as
uploads/latest.tif (Sentinel-2 stack), so the impact
engine aligner can consume them without reprojection
surprises.

Skipped rasters just default to the placeholder — the
pipeline degrades gracefully rather than crashing.
==========================================================
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from backend.settings import UPLOAD_DIR

import numpy as np
import rasterio
from rasterio.enums import Resampling

from backend.imagery_fetcher.limits import FetchTimeout, check_deadline
from backend.settings import FETCH_HTTP_TIMEOUT_S


# ESA WorldCover 10-class → CanopyAI 4-class remap
# Target classes: 0 = bare/other, 1 = canopy, 2 = built-up, 3 = cropland
WORLDCOVER_REMAP = {
    10: 1,   # Tree cover        -> canopy
    20: 0,   # Shrubland         -> bare/other
    30: 0,   # Grassland         -> bare/other
    40: 3,   # Cropland          -> cropland
    50: 2,   # Built-up          -> built-up
    60: 0,   # Bare/sparse veg   -> bare/other
    70: 0,   # Snow/ice          -> bare/other
    80: 0,   # Permanent water   -> bare/other
    90: 0,   # Herbaceous wetl.  -> bare/other
    95: 1,   # Mangroves         -> canopy
    100: 0,  # Moss/lichen       -> bare/other
}


# =====================================================
# NDVI FROM SENTINEL
# =====================================================


def derive_ndvi(sentinel_path, save_path):

    """NDVI = (B08 - B04) / (B08 + B04)
       Band stack order: 1:B01 2:B02 3:B03 4:B04 5:B05 6:B06 7:B07 8:B08 ..."""

    print(f"[aux] deriving NDVI from {sentinel_path}")

    with rasterio.open(sentinel_path) as src:

        # The stack is in training DN (reflectance * 10000 + 1000, #16);
        # NDVI needs true reflectance, like the GEE-harmonised Delhi NDVI.
        from backend.imagery_fetcher.sentinel_fetcher import TRAINING_OFFSET_DN
        red = np.maximum(src.read(4).astype(np.float32) - TRAINING_OFFSET_DN, 0)   # B04
        nir = np.maximum(src.read(8).astype(np.float32) - TRAINING_OFFSET_DN, 0)   # B08

        with np.errstate(divide="ignore", invalid="ignore"):
            ndvi = (nir - red) / (nir + red + 1e-6)

        ndvi = np.clip(ndvi, -1.0, 1.0)

        profile = src.profile.copy()
        profile.update(count=1, dtype="float32", compress="lzw")

    with rasterio.open(save_path, "w", **profile) as dst:
        dst.write(ndvi, 1)

    print(f"[aux] wrote {save_path}  range=[{ndvi.min():.2f}, {ndvi.max():.2f}]")


# =====================================================
# WORLDCOVER  (ESA 10m global, remapped to 4 classes)
# =====================================================


def fetch_worldcover(geom, ref_path, save_path):

    import pystac_client, planetary_computer
    import rioxarray as rxr
    from shapely.geometry import shape

    print("[aux] fetching ESA WorldCover ...")

    geom_shape = shape(geom)
    bbox = list(geom_shape.bounds)

    catalog = pystac_client.Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=planetary_computer.sign_inplace,
        timeout=FETCH_HTTP_TIMEOUT_S,
    )

    search = catalog.search(
        collections=["esa-worldcover"],
        bbox=bbox
    )

    items = list(search.items())

    if not items:
        raise RuntimeError("No ESA WorldCover data covers this polygon")

    # Take the most recent (WorldCover has 2020 + 2021 versions)
    items.sort(
        key=lambda i: i.properties.get("start_datetime", ""),
        reverse=True
    )
    item = items[0]

    asset = item.assets.get("map")
    if asset is None:
        raise RuntimeError("WorldCover item missing 'map' asset")

    with rasterio.open(ref_path) as ref:
        ref_crs = ref.crs
        ref_transform = ref.transform
        ref_shape = (ref.height, ref.width)
        ref_profile = ref.profile.copy()

    da = rxr.open_rasterio(asset.href, masked=True)

    # Clip in native CRS (WorldCover is EPSG:4326)
    da = da.rio.clip(
        [geom_shape.__geo_interface__],
        crs="EPSG:4326",
        from_disk=True,
        all_touched=True
    )

    # Reproject to Sentinel grid (nearest — preserve categorical values)
    da = da.rio.reproject(
        dst_crs=ref_crs,
        transform=ref_transform,
        shape=ref_shape,
        resampling=Resampling.nearest
    )

    # NaN outside the polygon -> 0 (not a WorldCover class) before the cast.
    src_classes = np.nan_to_num(da.squeeze().values, nan=0).astype(np.uint16)

    # Remap to 4 classes
    out = np.zeros_like(src_classes, dtype=np.uint8)
    for src_val, dst_val in WORLDCOVER_REMAP.items():
        out[src_classes == src_val] = dst_val

    ref_profile.update(count=1, dtype="uint8", compress="lzw", nodata=None)

    with rasterio.open(save_path, "w", **ref_profile) as dst:
        dst.write(out, 1)

    print(f"[aux] wrote {save_path}  classes={np.unique(out).tolist()}")


# =====================================================
# LST  (Landsat Collection 2 Level-2, native 30 m)
# =====================================================


# Landsat C2 L2 surface temperature scale: K = DN * 0.00341802 + 149.0
ST_SCALE, ST_OFFSET_K = 0.00341802, 149.0
LST_SEARCH_DAYS = 120
LST_MAX_TRIES = 3


def _landsat_date_lst(items, geom_shape):
    """Cloud-masked LST (deg C) mosaic of one date's Landsat tiles.

    Returns (DataArray on the first tile's 30 m grid, clear share of polygon).
    """
    import rioxarray as rxr
    from rioxarray.merge import merge_arrays
    from backend.imagery_fetcher import scenes

    layers = []
    for item in items:
        st = item.assets.get("lwir11") or item.assets.get("ST_B10") or item.assets.get("st_b10")
        qa = item.assets.get("qa_pixel") or item.assets.get("QA_PIXEL")
        if st is None or qa is None:
            print(f"[aux] {item.id}: missing surface-temperature or QA asset, skipped")
            continue
        try:
            st_da = rxr.open_rasterio(st.href, masked=True).rio.clip(
                [geom_shape.__geo_interface__], crs="EPSG:4326", from_disk=True, all_touched=True)
            qa_da = rxr.open_rasterio(qa.href, masked=True).rio.clip(
                [geom_shape.__geo_interface__], crs="EPSG:4326", from_disk=True, all_touched=True)
        except Exception as e:
            print(f"[aux] {item.id}: clip skipped ({e})")
            continue
        qa_da = qa_da.rio.reproject_match(st_da, resampling=Resampling.nearest)
        clear = scenes.landsat_clear_mask(qa_da.values)
        lst = (st_da.astype("float32") * ST_SCALE + ST_OFFSET_K - 273.15).where(clear)
        layers.append(lst.astype("float32").rio.write_nodata(np.nan, encoded=False))

    if not layers:
        return None, 0.0
    if len(layers) > 1:
        crs = layers[0].rio.crs
        layers = [l if l.rio.crs == crs else l.rio.reproject(crs, resolution=30) for l in layers]
        mosaic = merge_arrays(layers, nodata=np.nan)
    else:
        mosaic = layers[0]
    values = mosaic.squeeze().values
    inside = scenes.polygon_pixels(geom_shape, mosaic.rio.crs, mosaic.rio.transform(), values.shape)
    return mosaic, scenes.share(np.isfinite(values), inside)


def fetch_lst(geom, ref_path, save_path, scene_date=None, deadline=None):
    """Cloud-masked Landsat 8/9 LST on its native 30 m grid (issue #15).

    Picks the date closest to the Sentinel-2 scene whose tiles cover the
    polygon, mosaics that date's tiles, and masks cloud, cirrus and shadow
    with QA_PIXEL. Tries up to LST_MAX_TRIES dates until FETCH_MIN_LST_CLEAR
    of the polygon is clear; otherwise keeps the clearest one and says so.
    Returns details for the layer record.
    """
    import pystac_client, planetary_computer
    from shapely.geometry import shape
    from backend.imagery_fetcher import scenes
    from backend.settings import FETCH_MIN_COVERAGE, FETCH_MIN_LST_CLEAR, FETCH_WARN_LST_GAP_DAYS

    print("[aux] fetching Landsat 8/9 Collection 2 L2 surface temperature (30 m) ...")

    geom_shape = shape(geom)
    catalog = pystac_client.Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=planetary_computer.sign_inplace,
        timeout=FETCH_HTTP_TIMEOUT_S,
    )

    # Search around the Sentinel date when known, else the last 120 days.
    centre = datetime.fromisoformat(scene_date[:10]) if scene_date else datetime.now(timezone.utc).replace(tzinfo=None)
    start = (centre - timedelta(days=LST_SEARCH_DAYS)).strftime("%Y-%m-%d")
    end = min(centre + timedelta(days=LST_SEARCH_DAYS), datetime.now(timezone.utc).replace(tzinfo=None)).strftime("%Y-%m-%d")

    items = list(catalog.search(
        collections=["landsat-c2-l2"],
        bbox=list(geom_shape.bounds),
        datetime=f"{start}/{end}",
        # Landsat 7 (SLC-off stripes) is excluded.
        query={"eo:cloud_cover": {"lt": 40}, "platform": {"in": ["landsat-8", "landsat-9"]}},
    ).items())
    if not items:
        raise RuntimeError(f"No Landsat 8/9 scenes between {start} and {end} for this area")

    candidates = scenes.rank_landsat_dates(items, geom_shape, scene_date, FETCH_MIN_COVERAGE)
    if not candidates:
        raise RuntimeError(
            f"No Landsat date covers the polygon (best {scenes.best_footprint_coverage(items, geom_shape):.0%})")

    best = None
    for cand in candidates[:LST_MAX_TRIES]:
        check_deadline(deadline, f"Landsat {cand['date']}")
        mosaic, clear = _landsat_date_lst(cand["items"], geom_shape)
        print(f"[aux] Landsat {cand['date']}: gap {cand['gap_days']} d, clear {clear:.0%} of polygon")
        if mosaic is not None and (best is None or clear > best[2]):
            best = (cand, mosaic, clear)
        if clear >= FETCH_MIN_LST_CLEAR:
            break
    if best is None or best[2] == 0:
        raise RuntimeError("Every candidate Landsat scene is cloud-covered over the polygon")

    cand, mosaic, clear = best
    mosaic.rio.to_raster(save_path, compress="lzw")
    values = mosaic.squeeze().values
    print(f"[aux] wrote {save_path}  range=[{np.nanmin(values):.1f}, {np.nanmax(values):.1f}] deg C")

    warnings = []
    if cand["gap_days"] is not None and cand["gap_days"] > FETCH_WARN_LST_GAP_DAYS:
        warnings.append(f"LST scene ({cand['date']}) is {cand['gap_days']} days from the Sentinel-2 "
                        f"scene; heat and vegetation are from different seasons.")
    if clear < FETCH_MIN_LST_CLEAR:
        warnings.append(f"only {clear:.0%} of the polygon has cloud-free LST; "
                        f"the rest is left empty rather than guessed.")
    return {"scene_date": cand["date"], "date_gap_days": cand["gap_days"],
            "clear_coverage": round(clear, 4), "scene_ids": [i.id for i in cand["items"]],
            "warnings": warnings}


# =====================================================
# PLACEHOLDER WRITER
# =====================================================


def write_placeholder(ref_path, save_path, value=0.5,
                       dtype="float32", label="placeholder"):

    """
    Write a single-band raster of `value` on the SAME grid as
    ref_path. Used when a real fetch fails, so the impact
    engine still finds a file in uploads/ and doesn't fall
    back to the Delhi baseline data.
    """

    with rasterio.open(ref_path) as ref:
        profile = ref.profile.copy()
        shape_ = (ref.height, ref.width)

    profile.update(count=1, dtype=dtype, compress="lzw", nodata=None)

    if dtype == "uint8":
        arr = np.full(shape_, int(value), dtype=np.uint8)
    else:
        arr = np.full(shape_, value, dtype=np.float32)

    with rasterio.open(save_path, "w", **profile) as dst:
        dst.write(arr, 1)

    print(f"[aux] wrote {save_path}  ({label}, value={value})")


def make_rainfall_placeholder(ref_path, save_path):
    write_placeholder(
        ref_path, save_path,
        value=0.5,
        label="rainfall placeholder"
    )


# =====================================================
# ORCHESTRATOR
# =====================================================


def _layer(status, source, detail=None):
    """Status record for one auxiliary layer (issue #14).

    status: "fetched" (downloaded), "derived" (computed from the Sentinel
    stack) or "placeholder" (constant stand-in: the layer carries no
    information for this city and the result must say so).
    """
    record = {"status": status, "source": source}
    if detail:
        record["detail"] = detail
    return record


def build_all_aux(geom, sentinel_path=UPLOAD_DIR / "latest.tif",
                  uploads_dir=UPLOAD_DIR, deadline=None, scene_date=None):

    """Called after Sentinel is downloaded. Produces every aux
       raster the impact engine expects. A failed download falls back to a
       constant placeholder so the run can continue, but the returned
       status says "placeholder" with the reason; the fetch response, the
       runtime manifest and the pipeline run all carry it as a warning."""

    uploads_dir = Path(uploads_dir)
    uploads_dir.mkdir(parents=True, exist_ok=True)

    results = {}

    # ---- NDVI (pure math on Sentinel bands) ----
    try:
        derive_ndvi(sentinel_path, uploads_dir / "ndvi.tif")
        results["ndvi"] = _layer("derived", "Sentinel-2 B08/B04")
    except Exception as e:
        print(f"[aux] NDVI derivation FAILED: {e} — writing constant placeholder")
        write_placeholder(
            sentinel_path, uploads_dir / "ndvi.tif",
            value=0.0, label="ndvi placeholder"
        )
        results["ndvi"] = _layer("placeholder", "constant 0.0",
                                 f"NDVI could not be derived: {e}")

    # ---- WorldCover ----
    check_deadline(deadline, "WorldCover")
    try:
        fetch_worldcover(geom, sentinel_path, uploads_dir / "worldcover.tif")
        results["worldcover"] = _layer("fetched", "ESA WorldCover (Planetary Computer)")
    except Exception as e:
        print(f"[aux] WorldCover FAILED: {e} — writing class-0 placeholder")
        write_placeholder(
            sentinel_path, uploads_dir / "worldcover.tif",
            value=0, dtype="uint8", label="worldcover placeholder (all class 0)"
        )
        results["worldcover"] = _layer("placeholder", "constant class 0 (bare/other)",
                                       f"WorldCover download failed: {e}")

    # ---- LST ----
    check_deadline(deadline, "Landsat LST")
    try:
        details = fetch_lst(geom, sentinel_path, uploads_dir / "lst.tif",
                            scene_date=scene_date, deadline=deadline) or {}
        results["lst"] = {**_layer("fetched", "Landsat 8/9 Collection 2 L2 surface temperature (cloud-masked)"),
                          **details}
    except FetchTimeout:
        raise
    except Exception as e:
        print(f"[aux] LST FAILED: {e} — writing constant placeholder")
        write_placeholder(
            sentinel_path, uploads_dir / "lst.tif",
            value=0.5, label="lst placeholder (no heat information)"
        )
        results["lst"] = _layer("placeholder", "constant",
                                f"Landsat LST download failed: {e}. Heat does not vary across the city.")

    # ---- Rainfall: no source for fetched cities yet (always placeholder) ----
    make_rainfall_placeholder(
        sentinel_path, uploads_dir / "rainfall.tif"
    )
    results["rainfall"] = _layer(
        "placeholder", "constant",
        "No rainfall source is wired up for fetched cities. Water feasibility "
        "does not vary across the city.",
    )

    return results


def placeholder_warnings(aux_results):
    """Human-readable warnings for every placeholder layer."""
    return [
        f"{name}: {info.get('detail', 'placeholder used')}"
        for name, info in (aux_results or {}).items()
        if isinstance(info, dict) and info.get("status") == "placeholder"
    ]


def aux_warnings(aux_results):
    """Quality warnings of layers that were fetched (e.g. LST date gap)."""
    return [
        f"{name}: {warning}"
        for name, info in (aux_results or {}).items()
        if isinstance(info, dict)
        for warning in info.get("warnings") or []
    ]
