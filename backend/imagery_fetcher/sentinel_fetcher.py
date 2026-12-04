"""
==========================================================
CanopyAI
Sentinel-2 Fetcher (via Microsoft Planetary Computer)
==========================================================

Given a GeoJSON polygon, download a 13-band Sentinel-2
raster covering that area and save it as
uploads/latest.tif so the existing AI pipeline can run
on it exactly as if the user had uploaded a TIF.

Strategy: latest LEAST-CLOUDY scene in the last 90 days
that intersects the polygon.

Notes on the "13" bands:
    Sentinel-2 L2A publishes 12 usable bands
    (no B10 — cirrus band, absent from L2A).
    We stack B01..B09, B8A, insert a zeros band in the
    B10 slot, then B11, B12  →  13 bands total,
    matching what the AI model was trained on.

Dependencies (install once):
    pip install pystac-client planetary-computer rioxarray

The heavy imports are done LAZILY inside fetch() so the
rest of the backend still boots if these aren't installed.
==========================================================
"""

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import rasterio


# Band ordering the model was trained on
FULL_BAND_ORDER = [
    "B01", "B02", "B03", "B04", "B05",
    "B06", "B07", "B08", "B8A", "B09",
    "B10", "B11", "B12"
]

# L2A doesn't have B10 (cirrus) — we'll pad with zeros
L2A_MISSING = {"B10"}

# Native 10 m bands. B02 defines the output grid so the stack is always 10 m,
# regardless of the order bands are loaded in (B01 is 60 m, B05 is 20 m, ...).
REFERENCE_BAND = "B02"
NATIVE_10M_BANDS = {"B02", "B03", "B04", "B08"}


# From processing baseline 04.00 (Jan 2022) ESA stores L2A as
# DN = reflectance * 10000 + 1000. The model was trained on offset-free
# reflectance * 10000 (the tiler divides by 10000), so the offset must go.
BOA_ADD_OFFSET_DN = 1000
OFFSET_BASELINE = (4, 0)


def _parse_baseline(value):
    """'05.11' -> (5, 11); None for missing or malformed values."""
    try:
        major, minor = str(value).strip().split(".")
        return int(major), int(minor)
    except (AttributeError, ValueError):
        return None


def _boa_offset_dn(item_properties):
    """DN offset to subtract for this scene (1000 or 0).

    Planetary Computer exposes only 's2:processing_baseline' (no per-asset
    offset metadata). If the baseline is unknown we assume the modern
    format: every scene in the 90-day search window postdates 2022.
    """
    baseline = _parse_baseline(item_properties.get("s2:processing_baseline"))
    if baseline is None:
        print("[fetcher] WARN processing baseline unknown — assuming +1000 BOA offset")
        return BOA_ADD_OFFSET_DN
    return BOA_ADD_OFFSET_DN if baseline >= OFFSET_BASELINE else 0


def _remove_boa_offset(stack, offset_dn):
    """Subtract the L2A offset from the real bands; keep NaN nodata.

    Zero-filled placeholder bands (B10) stay zero, and dark pixels are
    clipped at 0 so no band goes negative.
    """
    if not offset_dn:
        return stack
    out = stack.copy()
    for i, band in enumerate(FULL_BAND_ORDER):
        if band in L2A_MISSING:
            continue
        out[i] = np.maximum(out[i] - offset_dn, 0)  # NaN stays NaN
    return out


def _stack_to_reference(band_arrays):
    """Resample every band onto the B02 10 m grid and stack in model order.

    band_arrays maps band name -> rioxarray DataArray (or None when the band
    is missing). Coarser 20/60 m bands are resampled bilinearly, matching
    data_scripts/fetch_aoi_13band.py; 10 m bands use nearest neighbour.
    Missing bands (B10 in L2A) are filled with zeros.

    Returns (stack float32 [13, H, W], reference DataArray).
    """
    from rasterio.enums import Resampling

    ref_da = band_arrays.get(REFERENCE_BAND)
    if ref_da is None:
        raise RuntimeError(
            f"Reference band {REFERENCE_BAND} (10 m) could not be loaded — "
            "polygon may be outside the scene footprint."
        )

    ref_values = ref_da.squeeze().values
    stacked = []
    for band in FULL_BAND_ORDER:
        da = band_arrays.get(band)
        if da is None:
            stacked.append(np.zeros(ref_values.shape, dtype=np.float32))
            continue
        if band != REFERENCE_BAND:
            resampling = (
                Resampling.nearest if band in NATIVE_10M_BANDS
                else Resampling.bilinear
            )
            da = da.rio.reproject_match(ref_da, resampling=resampling)
        stacked.append(da.squeeze().values.astype(np.float32))

    assert len(stacked) == 13, f"Expected 13 bands, got {len(stacked)}"
    return np.stack(stacked, axis=0).astype(np.float32), ref_da


def _extract_geometry(geojson):

    """Accept FeatureCollection / Feature / bare geometry."""

    if not isinstance(geojson, dict):
        raise ValueError("GeoJSON must be a dict")

    t = geojson.get("type")

    if t == "FeatureCollection":
        feats = geojson.get("features") or []
        if not feats:
            raise ValueError("FeatureCollection has no features")
        return feats[0].get("geometry")

    if t == "Feature":
        return geojson.get("geometry")

    if t in ("Polygon", "MultiPolygon"):
        return geojson

    raise ValueError(
        f"Unsupported GeoJSON type: {t!r} "
        "(expected FeatureCollection, Feature, Polygon, or MultiPolygon)"
    )


# =====================================================
# MAIN FETCH
# =====================================================


def fetch(geojson, save_path="uploads/latest.tif", max_cloud=30,
          cleanup=True, run_aux=True, wards_geojson=None):

    """Fetch a 13-band Sentinel-2 raster covering the GeoJSON.

    cleanup: if True, delete every *.tif in save_path's parent first
             (matches the /upload behaviour so old uploads don't linger).
             Set False if you want to keep siblings (e.g. latest.tif).
    run_aux: if True, also build NDVI / WorldCover / 30 m LST / rainfall.
    wards_geojson: Census-enriched ward FeatureCollection used to create the
        runtime Urban Vulnerability Index.
    """

    # Lazy imports — if the user doesn't have these installed
    # the rest of the backend still works.
    try:
        import pystac_client
        import planetary_computer
        import rioxarray  # noqa: F401 (registers .rio accessor)
        from shapely.geometry import shape
    except ImportError as e:
        raise ImportError(
            "Sentinel fetcher requires extra packages. "
            "Install with:\n"
            "    pip install pystac-client planetary-computer rioxarray shapely\n"
            f"(missing: {e.name})"
        )

    geometry = _extract_geometry(geojson)
    geom_shape = shape(geometry)
    bbox = list(geom_shape.bounds)   # [minx, miny, maxx, maxy]

    print(f"[fetcher] bbox = {bbox}")

    # -------------------------------------------------
    # 1. Search Planetary Computer STAC
    # -------------------------------------------------

    catalog = pystac_client.Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=planetary_computer.sign_inplace
    )

    now = datetime.utcnow()
    start = (now - timedelta(days=90)).strftime("%Y-%m-%d")
    end = now.strftime("%Y-%m-%d")

    print(f"[fetcher] searching {start} → {end}, cloud < {max_cloud}%")

    search = catalog.search(
        collections=["sentinel-2-l2a"],
        bbox=bbox,
        datetime=f"{start}/{end}",
        query={"eo:cloud_cover": {"lt": max_cloud}}
    )

    items = list(search.items())

    if not items:
        raise RuntimeError(
            f"No Sentinel-2 L2A scenes found in the last 90 days "
            f"with cloud cover < {max_cloud}% intersecting the polygon. "
            f"Try widening the polygon or a different area."
        )

    items.sort(
        key=lambda i: i.properties.get("eo:cloud_cover", 100)
    )
    best = items[0]

    cloud = best.properties.get("eo:cloud_cover", "?")
    scene_date = best.properties.get("datetime", "?")

    print(f"[fetcher] chosen scene {best.id}")
    print(f"[fetcher] date   = {scene_date}")
    print(f"[fetcher] cloud  = {cloud}%")

    # -------------------------------------------------
    # 2. Download + resample each band to 10m grid
    # -------------------------------------------------

    band_arrays = {}

    for band in FULL_BAND_ORDER:

        if band in L2A_MISSING:
            band_arrays[band] = None
            continue

        asset = best.assets.get(band)
        if asset is None:
            print(f"[fetcher] WARN band {band} not in assets — padding zeros")
            band_arrays[band] = None
            continue

        print(f"[fetcher] loading {band} from {asset.href[:80]}...")

        # Use rioxarray (registered via `import rioxarray` above)
        import rioxarray as rxr
        da = rxr.open_rasterio(asset.href, masked=True)

        # Clip to polygon.
        # IMPORTANT: our geometry is in EPSG:4326 (lon/lat) but the
        # Sentinel raster is in UTM (meters) — pass crs= so rioxarray
        # reprojects the geometry before intersecting.
        try:
            da = da.rio.clip(
                [geom_shape.__geo_interface__],
                crs="EPSG:4326",
                from_disk=True,
                all_touched=True
            )
        except Exception as e:
            print(f"[fetcher] clip failed for {band}: {e} — skipping band")
            band_arrays[band] = None
            continue

        band_arrays[band] = da

    # Resample everything onto the B02 10 m grid (not whichever band loaded
    # first — that was B01 at 60 m, which downsampled the whole stack).
    stack, ref_da = _stack_to_reference(band_arrays)

    baseline = best.properties.get("s2:processing_baseline")
    offset_dn = _boa_offset_dn(best.properties)
    stack = _remove_boa_offset(stack, offset_dn)
    print(f"[fetcher] processing baseline {baseline} — removed BOA offset of {offset_dn} DN")

    # -------------------------------------------------
    # 3. Save as multi-band GeoTIFF
    # -------------------------------------------------

    save_path = Path(save_path)
    save_path.parent.mkdir(parents=True, exist_ok=True)

    # remove old TIFs in uploads to match existing upload behaviour
    if cleanup:
        from backend.runtime_layers import clear_runtime_layers

        clear_runtime_layers(save_path.parent)
        for old in save_path.parent.glob("*.tif"):
            try:
                old.unlink()
            except Exception:
                pass
        for old in save_path.parent.glob("*.tiff"):
            try:
                old.unlink()
            except Exception:
                pass

    profile = {
        "driver": "GTiff",
        "height": stack.shape[1],
        "width": stack.shape[2],
        "count": 13,
        "dtype": "float32",
        "crs": ref_da.rio.crs,
        "transform": ref_da.rio.transform(),
        "compress": "lzw",
        "tiled": True
    }

    with rasterio.open(save_path, "w", **profile) as dst:
        for i in range(13):
            dst.write(stack[i], i + 1)

    print(f"[fetcher] saved {save_path} — shape {stack.shape}")

    # -------------------------------------------------
    # 4. Build auxiliary rasters (NDVI, WorldCover, LST, rainfall)
    #    Impact engine will now find them in uploads/ and
    #    prefer them over the Delhi files in data/.
    # -------------------------------------------------

    aux_results = None

    if run_aux:
        from backend.imagery_fetcher.aux_fetcher import build_all_aux

        aux_results = build_all_aux(
            geometry,
            sentinel_path=str(save_path),
            uploads_dir=str(save_path.parent)
        )

    vulnerability = None
    if wards_geojson is not None:
        from backend.imagery_fetcher.vulnerability import build_vulnerability_raster

        vulnerability = build_vulnerability_raster(
            wards_geojson,
            reference_path=save_path,
            output_path=save_path.parent / "vulnerability.tif",
        )

    # Record that these layers belong to this exact latest.tif, so a later
    # manual upload can never be scored with them (issue #4).
    from backend.runtime_layers import write_manifest

    manifest = write_manifest(
        save_path.parent,
        scene={"scene_id": best.id, "scene_date": scene_date},
    )

    return {
        "status": "success",
        "saved_path": str(save_path),
        "runtime_layers": manifest["layers"],
        "scene_id": best.id,
        "scene_date": scene_date,
        "cloud_cover_pct": cloud,
        "processing_baseline": baseline,
        "boa_offset_removed_dn": offset_dn,
        "shape": list(stack.shape),
        "bbox": bbox,
        "aux": aux_results,
        "vulnerability": vulnerability,
    }
