"""
==========================================================
CanopyAI
Sentinel-2 Fetcher (via Microsoft Planetary Computer)
==========================================================

Given a GeoJSON polygon, download a 13-band Sentinel-2
raster covering that area and save it as
uploads/latest.tif so the existing AI pipeline can run
on it exactly as if the user had uploaded a TIF.

Strategy (issue #15): group the last 90 days of tiles by
acquisition date, keep dates whose tiles together cover the
polygon, pick the one with least cloud OVER THE POLYGON
(SCL mask), mosaic its tiles, and fail if the result still
does not cover the polygon.

The 13 bands (issue #16) are exactly the training format,
i.e. data/13-band_satellite.tif that the model's tiles were
cut from (data_scripts/04c_fetch_s2_multiband.py):
    B01..B09, B8A, B11, B12, SCL
as raw L2A DN *including* the +1000 offset of processing
baseline >= 04.00 (the training image is a 2024 scene and the
dataset only divides by 10000). There is no B10 slot.

Dependencies (install once):
    pip install pystac-client planetary-computer rioxarray

The heavy imports are done LAZILY inside fetch() so the
rest of the backend still boots if these aren't installed.
==========================================================
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from backend.settings import UPLOAD_DIR

import numpy as np
import rasterio


# Band order of the training image (band descriptions of
# data/13-band_satellite.tif). Earlier versions put a zero B10 in slot 11 and
# shifted B11/B12, which cut agreement with training-format predictions to
# ~8 % on real Delhi tiles (issue #16).
FULL_BAND_ORDER = [
    "B01", "B02", "B03", "B04", "B05",
    "B06", "B07", "B08", "B8A", "B09",
    "B11", "B12", "SCL"
]
BAND_DESCRIPTIONS = (
    "B01_coastal_443", "B02_blue_490", "B03_green_560", "B04_red_665",
    "B05_rededge_705", "B06_rededge_740", "B07_rededge_783", "B08_nir_842",
    "B8A_narrownir_865", "B09_watervapor_945", "B11_swir_1610",
    "B12_swir_2190", "SCL_scene_class",
)

# Scene classification: categorical, resampled nearest, never offset.
CATEGORICAL_BANDS = {"SCL"}

# Native 10 m bands. B02 defines the output grid so the stack is always 10 m,
# regardless of the order bands are loaded in (B01 is 60 m, B05 is 20 m, ...).
REFERENCE_BAND = "B02"
NATIVE_10M_BANDS = {"B02", "B03", "B04", "B08"}


# From processing baseline 04.00 (Jan 2022) ESA stores L2A as
# DN = reflectance * 10000 + 1000. The training image (2024-05-08, baseline
# >= 05) carries that offset and the dataset only divides by 10000, so the
# model expects it: fetched scenes are brought to DN *with* the offset.
# (Removing it, as an earlier fix did, cut agreement to ~40 %.)
BOA_ADD_OFFSET_DN = 1000
TRAINING_OFFSET_DN = BOA_ADD_OFFSET_DN
OFFSET_BASELINE = (4, 0)


def _parse_baseline(value):
    """'05.11' -> (5, 11); None for missing or malformed values."""
    try:
        major, minor = str(value).strip().split(".")
        return int(major), int(minor)
    except (AttributeError, ValueError):
        return None


def _boa_offset_dn(item_properties):
    """DN offset already present in this scene (1000 or 0).

    Planetary Computer exposes only 's2:processing_baseline' (no per-asset
    offset metadata). If the baseline is unknown we assume the modern
    format: every scene in the 90-day search window postdates 2022.
    """
    baseline = _parse_baseline(item_properties.get("s2:processing_baseline"))
    if baseline is None:
        print("[fetcher] WARN processing baseline unknown — assuming +1000 BOA offset")
        return BOA_ADD_OFFSET_DN
    return BOA_ADD_OFFSET_DN if baseline >= OFFSET_BASELINE else 0


def _to_training_dn(stack, scene_offset_dn):
    """Bring reflectance bands to the training convention (+1000 DN offset).

    Scenes from baseline >= 04.00 already carry it (no change); older ones
    get it added. SCL is categorical and never shifted. NaN stays NaN.
    """
    shift = TRAINING_OFFSET_DN - scene_offset_dn
    if not shift:
        return stack
    out = stack.copy()
    for i, band in enumerate(FULL_BAND_ORDER):
        if band in CATEGORICAL_BANDS:
            continue
        out[i] = np.maximum(out[i] + shift, 0)
    return out


def _stack_to_reference(band_arrays, ref_grid=None):
    """Resample every band onto the B02 10 m grid and stack in model order.

    band_arrays maps band name -> rioxarray DataArray (or None when the band
    is missing). Coarser 20/60 m bands are resampled bilinearly, matching
    data_scripts/04c_fetch_s2_multiband.py; 10 m bands and SCL use nearest
    neighbour. A missing asset is filled with zeros.

    ref_grid: optional DataArray defining the output grid (a multi-tile
    mosaic). When given, B02 is resampled onto it like any other band.

    Returns (stack float32 [13, H, W], reference DataArray).
    """
    from rasterio.enums import Resampling

    ref_da = band_arrays.get(REFERENCE_BAND)
    if ref_da is None and ref_grid is None:
        raise RuntimeError(
            f"Reference band {REFERENCE_BAND} (10 m) could not be loaded — "
            "polygon may be outside the scene footprint."
        )

    if ref_grid is not None:
        ref_da = ref_grid
    ref_values = ref_da.squeeze().values
    stacked = []
    for band in FULL_BAND_ORDER:
        da = band_arrays.get(band)
        if da is None:
            stacked.append(np.zeros(ref_values.shape, dtype=np.float32))
            continue
        if ref_grid is not None or band != REFERENCE_BAND:
            resampling = (
                Resampling.nearest if band in NATIVE_10M_BANDS | CATEGORICAL_BANDS
                else Resampling.bilinear
            )
            da = da.rio.reproject_match(ref_da, resampling=resampling)
        stacked.append(da.squeeze().values.astype(np.float32))

    assert len(stacked) == 13, f"Expected 13 bands, got {len(stacked)}"
    return np.stack(stacked, axis=0).astype(np.float32), ref_da


def _extract_geometry(geojson):

    """Accept FeatureCollection / Feature / bare geometry.

    A FeatureCollection becomes the union of ALL its features. It used to
    return only the first one, so a city sent as several pieces (e.g. one
    feature per zone) was fetched partly, and the #7 area limit measured
    only the first piece (issue #17).
    """

    if not isinstance(geojson, dict):
        raise ValueError("GeoJSON must be a dict")

    t = geojson.get("type")

    if t == "FeatureCollection":
        feats = geojson.get("features") or []
        if not feats:
            raise ValueError("FeatureCollection has no features")
        if len(feats) == 1:
            return (feats[0] or {}).get("geometry")
        return _union_features(feats)

    if t == "Feature":
        return geojson.get("geometry")

    if t in ("Polygon", "MultiPolygon"):
        return geojson

    raise ValueError(
        f"Unsupported GeoJSON type: {t!r} "
        "(expected FeatureCollection, Feature, Polygon, or MultiPolygon)"
    )


def _union_features(features):
    """Union of every feature's Polygon/MultiPolygon, as a GeoJSON geometry."""
    import shapely
    from shapely.geometry import mapping, shape

    parts = []
    for index, feature in enumerate(features):
        geometry = (feature or {}).get("geometry")
        if not geometry:
            raise ValueError(f"Boundary feature {index} has no geometry.")
        try:
            part = shape(geometry)
        except Exception as error:
            raise ValueError(f"Boundary feature {index} is not valid GeoJSON: {error}") from error
        if part.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"Boundary feature {index} must be a Polygon or MultiPolygon, got {part.geom_type}.")
        if not part.is_valid:
            raise ValueError(f"Boundary feature {index} is invalid: {shapely.is_valid_reason(part)}.")
        parts.append(part)
    return mapping(shapely.union_all(parts))


def _load_clipped(href, geom_shape):
    """Open a COG asset and clip it to the lon/lat polygon (None if no overlap)."""
    import rioxarray as rxr

    da = rxr.open_rasterio(href, masked=True)
    # The geometry is lon/lat but tiles are UTM: pass crs= so rioxarray
    # reprojects the geometry before intersecting.
    try:
        da = da.rio.clip([geom_shape.__geo_interface__], crs="EPSG:4326",
                         from_disk=True, all_touched=True)
    except Exception as e:  # NoDataInBounds etc.: this tile misses the polygon
        print(f"[fetcher] clip skipped for {href[:60]}...: {e}")
        return None
    return _as_float_nan(da)


def _as_float_nan(da):
    """float32 with NaN as nodata (issue #15).

    Planetary Computer's Sentinel-2 COGs declare no nodata value, so
    masked=True masks nothing: DN 0 (L2A no-data, also SCL class 0) looked
    like real pixels, and reprojecting a tile onto a larger mosaic grid
    filled the area outside it with 65535, which then won the mosaic.
    """
    da = da.astype("float32")
    da = da.where(da != 0)
    return da.rio.write_nodata(np.nan, encoded=False)


def _mosaic_grid(arrays):
    """One 10 m grid covering every tile's clipped B02 (in the first tile's CRS)."""
    from rioxarray.merge import merge_arrays

    if len(arrays) == 1:
        return arrays[0]
    crs = arrays[0].rio.crs
    res = abs(arrays[0].rio.resolution()[0])
    floats = [_as_float_nan(a) for a in arrays]
    same = [a if a.rio.crs == crs else a.rio.reproject(crs, resolution=res) for a in floats]
    return merge_arrays(same, nodata=np.nan)


def _aoi_cloud_pct(items, geom_shape):
    """% of the polygon flagged cloud/shadow/cirrus by SCL on this date's tiles.

    None when SCL is unavailable. SCL is 20 m, so this is a cheap download.
    """
    from rasterio.enums import Resampling
    from backend.imagery_fetcher.scenes import first_valid, polygon_pixels, scl_cloud_mask, share

    arrays = []
    for item in items:
        asset = item.assets.get("SCL")
        if asset is None:
            continue
        da = _load_clipped(asset.href, geom_shape)
        if da is not None:
            arrays.append(da)
    if not arrays:
        return None
    grid = arrays[0]
    layers = [grid.squeeze().values[None].astype(np.float32)]
    for da in arrays[1:]:
        layers.append(da.rio.reproject_match(grid, resampling=Resampling.nearest)
                      .squeeze().values[None].astype(np.float32))
    scl = first_valid(layers)[0]
    inside = polygon_pixels(geom_shape, grid.rio.crs, grid.rio.transform(), scl.shape)
    return round(100 * share(scl_cloud_mask(scl) & np.isfinite(scl), inside), 2)


# =====================================================
# MAIN FETCH
# =====================================================


def fetch(geojson, save_path=UPLOAD_DIR / "latest.tif", max_cloud=30,
          cleanup=True, run_aux=True, wards_geojson=None, deadline=None):

    """Fetch a 13-band Sentinel-2 raster covering the GeoJSON.

    cleanup: if True, delete every *.tif in save_path's parent first
             (matches the /upload behaviour so old uploads don't linger).
             Set False if you want to keep siblings (e.g. latest.tif).
    run_aux: if True, also build NDVI / WorldCover / 30 m LST / rainfall.
    wards_geojson: Census-enriched ward FeatureCollection used to create the
        runtime Urban Vulnerability Index.
    deadline: time.monotonic() value after which the fetch stops between
        steps (FetchTimeout). None = no overall limit.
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

    from backend.imagery_fetcher.limits import check_deadline
    from backend.settings import FETCH_HTTP_TIMEOUT_S

    geometry = _extract_geometry(geojson)
    geom_shape = shape(geometry)
    bbox = list(geom_shape.bounds)   # [minx, miny, maxx, maxy]

    print(f"[fetcher] bbox = {bbox}")

    # -------------------------------------------------
    # 1. Search Planetary Computer STAC
    # -------------------------------------------------

    catalog = pystac_client.Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=planetary_computer.sign_inplace,
        timeout=FETCH_HTTP_TIMEOUT_S,
    )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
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

    from backend.imagery_fetcher import scenes
    from backend.settings import (FETCH_MIN_COVERAGE, FETCH_SCENE_CANDIDATES,
                                  FETCH_WARN_AOI_CLOUD_PCT)

    # Tiles from one pass are mosaicked, so judge each date by the union of
    # its footprints, not by one tile that merely touches the bbox (#15).
    candidates = scenes.rank_sentinel_dates(items, geom_shape, FETCH_MIN_COVERAGE)
    if not candidates:
        best_cov = scenes.best_footprint_coverage(items, geom_shape)
        raise RuntimeError(
            f"No Sentinel-2 date in the last 90 days (cloud < {max_cloud}%) covers the "
            f"polygon: the best single date covers {best_cov:.0%}, "
            f"{FETCH_MIN_COVERAGE:.0%} is required. Try a smaller area."
        )

    # Tile cloud % is for a 110 km tile; check cloud over the city itself.
    shortlist = candidates[:max(1, FETCH_SCENE_CANDIDATES)]
    for cand in shortlist:
        check_deadline(deadline, f"cloud check {cand['date']}")
        try:
            cand["aoi_cloud_pct"] = _aoi_cloud_pct(cand["items"], geom_shape)
        except Exception as e:
            print(f"[fetcher] SCL cloud check failed for {cand['date']}: {e}")
            cand["aoi_cloud_pct"] = None
        print(f"[fetcher] candidate {cand['date']}: {len(cand['items'])} tile(s), "
              f"coverage {cand['coverage']:.0%}, tile cloud {cand['cloud']:.1f}%, "
              f"cloud over polygon {cand['aoi_cloud_pct']}%")
    chosen = min(shortlist, key=lambda c: (
        c["aoi_cloud_pct"] if c["aoi_cloud_pct"] is not None else c["cloud"],
        shortlist.index(c)))

    best = chosen["items"][0]
    cloud = round(chosen["cloud"], 2)
    aoi_cloud = chosen["aoi_cloud_pct"]
    scene_date = best.properties.get("datetime", "?")

    print(f"[fetcher] chosen date {chosen['date']} — tiles {[i.id for i in chosen['items']]}")

    # -------------------------------------------------
    # 2. Download each tile's bands, mosaic onto one 10 m grid
    # -------------------------------------------------

    tiles = []
    for item in chosen["items"]:
        band_arrays = {}
        for band in FULL_BAND_ORDER:
            check_deadline(deadline, f"loading band {band} of {item.id}")
            asset = item.assets.get(band)
            if asset is None:
                print(f"[fetcher] WARN band {band} not in {item.id} — padding zeros")
                band_arrays[band] = None
                continue
            print(f"[fetcher] loading {item.id} {band}...")
            band_arrays[band] = _load_clipped(asset.href, geom_shape)
            if band == REFERENCE_BAND and band_arrays[band] is None:
                break  # tile does not reach the polygon
        if band_arrays.get(REFERENCE_BAND) is not None:
            tiles.append((item, band_arrays))

    if not tiles:
        raise RuntimeError("None of the chosen Sentinel-2 tiles overlaps the polygon.")

    grid = _mosaic_grid([b[REFERENCE_BAND] for _, b in tiles]) if len(tiles) > 1 else None
    stacks, baselines, offsets = [], [], []
    for item, band_arrays in tiles:
        # B02 defines the 10 m grid (not B01 at 60 m, see _stack_to_reference).
        tile_stack, tile_ref = _stack_to_reference(band_arrays, ref_grid=grid)
        offset = _boa_offset_dn(item.properties)
        stacks.append(_to_training_dn(tile_stack, offset))
        baselines.append(item.properties.get("s2:processing_baseline"))
        offsets.append(offset)
    ref_da = grid if grid is not None else tile_ref
    stack = scenes.first_valid(stacks, valid_band=FULL_BAND_ORDER.index(REFERENCE_BAND))

    baseline = baselines[0] if len(set(baselines)) == 1 else baselines
    offset_dn = offsets[0] if len(set(offsets)) == 1 else offsets
    print(f"[fetcher] processing baseline {baseline} — scene offset {offset_dn} DN, "
          f"stack in training DN (+{TRAINING_OFFSET_DN})")

    # Pixel-level check: the mosaic must actually contain the polygon.
    inside = scenes.polygon_pixels(geom_shape, ref_da.rio.crs, ref_da.rio.transform(), stack.shape[1:])
    pixel_coverage = scenes.share(np.isfinite(stack[FULL_BAND_ORDER.index(REFERENCE_BAND)]), inside)
    print(f"[fetcher] mosaic covers {pixel_coverage:.1%} of the polygon")
    if pixel_coverage < FETCH_MIN_COVERAGE:
        raise RuntimeError(
            f"The Sentinel-2 mosaic for {chosen['date']} covers only {pixel_coverage:.0%} of the "
            f"polygon ({FETCH_MIN_COVERAGE:.0%} required)."
        )

    scene_warnings = []
    if aoi_cloud is not None and aoi_cloud > FETCH_WARN_AOI_CLOUD_PCT:
        scene_warnings.append(
            f"sentinel: {aoi_cloud:.0f}% of the polygon is cloud or cloud shadow in the best "
            f"available scene ({chosen['date']}); results there are unreliable."
        )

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
            dst.set_band_description(i + 1, BAND_DESCRIPTIONS[i])
        # Same self-description as the training image, so a later upload
        # check can tell the layouts apart (issue #16).
        dst.update_tags(source="Sentinel-2 L2A (Planetary Computer)",
                        reflectance=f"(DN - {TRAINING_OFFSET_DN}) / 10000", nodata="NaN")

    print(f"[fetcher] saved {save_path} — shape {stack.shape}")

    # -------------------------------------------------
    # 4. Build auxiliary rasters (NDVI, WorldCover, LST, rainfall)
    #    Impact engine will now find them in uploads/ and
    #    prefer them over the Delhi files in data/.
    # -------------------------------------------------

    aux_results = None

    if run_aux:
        from backend.imagery_fetcher.aux_fetcher import build_all_aux

        check_deadline(deadline, "auxiliary layers")

        aux_results = build_all_aux(
            geometry,
            sentinel_path=str(save_path),
            uploads_dir=str(save_path.parent),
            deadline=deadline,
            scene_date=chosen["date"],
        )

    vulnerability = None
    if wards_geojson is not None:
        from backend.imagery_fetcher.vulnerability import build_vulnerability_raster

        check_deadline(deadline, "vulnerability layer")

        vulnerability = build_vulnerability_raster(
            wards_geojson,
            reference_path=save_path,
            output_path=save_path.parent / "vulnerability.tif",
        )

    city_wards = None
    if wards_geojson is not None:
        # The ward engine ranks these instead of Delhi's wards (#30).
        from backend.runtime_layers import WARDS_FILENAME
        from backend.ward_engine.city_wards import save_city_wards

        city_wards = save_city_wards(wards_geojson, save_path.parent / WARDS_FILENAME)

    from backend.imagery_fetcher.aux_fetcher import aux_warnings, placeholder_warnings

    # Scene problems that are not placeholders (cloud, LST date gap, ...);
    # placeholders are reported separately by the pipeline's data check.
    scene_warnings += aux_warnings(aux_results)
    warnings = placeholder_warnings(aux_results) + scene_warnings

    # Record that these layers belong to this exact latest.tif, so a later
    # manual upload can never be scored with them (issue #4).
    from backend.runtime_layers import write_manifest

    manifest = write_manifest(
        save_path.parent,
        scene={
            "scene_id": best.id,
            "scene_ids": [item.id for item, _ in tiles],
            "scene_date": scene_date,
            "coverage": round(pixel_coverage, 4),
            "aoi_cloud_pct": aoi_cloud,
            "lst": {k: v for k, v in ((aux_results or {}).get("lst") or {}).items()
                    if k in ("scene_date", "date_gap_days", "clear_coverage", "scene_ids")},
            "scene_warnings": scene_warnings,
            # Kept so the next pipeline run can record the UVI ranges (#13).
            "vulnerability_normalisation": (vulnerability or {}).get("normalisation"),
            # Layers that carry no real data for this city (#14).
            "placeholder_layers": sorted(
                name for name, info in (aux_results or {}).items()
                if isinstance(info, dict) and info.get("status") == "placeholder"
            ),
            "warnings": warnings,
        },
    )

    return {
        "status": "success",
        "saved_path": str(save_path),
        "runtime_layers": manifest["layers"],
        "warnings": warnings,
        "scene_id": best.id,
        "scene_ids": [item.id for item, _ in tiles],
        "scene_date": scene_date,
        "cloud_cover_pct": cloud,
        "aoi_cloud_pct": aoi_cloud,
        "coverage": round(pixel_coverage, 4),
        "processing_baseline": baseline,
        "scene_offset_dn": offset_dn,
        "band_order": list(FULL_BAND_ORDER),
        "shape": list(stack.shape),
        "bbox": bbox,
        "aux": aux_results,
        "vulnerability": vulnerability,
        "wards": city_wards,
    }
