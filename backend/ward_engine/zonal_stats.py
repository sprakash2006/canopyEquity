"""
==========================================================
CanopyAI
Ward Engine
Zonal Statistics
==========================================================
"""

from pathlib import Path

import pandas as pd
from rasterstats import zonal_stats


# Benefit factor rasters written by the impact step (improvement #3).
FACTOR_COLUMNS = {
    "Factor_Heat": "factor_heat.tif",
    "Factor_Canopy": "factor_canopy.tif",
    "Factor_Vulnerability": "factor_vulnerability.tif",
    "Factor_Vegetation": "factor_vegetation.tif",
}


def add_factor_means(wards, output_dir):
    """Mean of each 0..1 benefit factor per ward, from this run's rasters.

    Missing factor files (an older run) leave the columns out.
    """
    output_dir = Path(output_dir)
    for column, filename in FACTOR_COLUMNS.items():
        path = output_dir / filename
        if not path.exists():
            continue
        stats = zonal_stats(wards, str(path), stats=["mean"], nodata=float("nan"))
        wards[column] = [None if s["mean"] is None else round(float(s["mean"]), 4) for s in stats]
    return wards


def add_ward_climate(wards, output_dir):
    """Mean LST (deg C), canopy share, NDVI and area per ward (#7, #8)."""
    output_dir = Path(output_dir)
    lst = output_dir / "lst_celsius.tif"
    trees = output_dir / "tree_cover.tif"
    if lst.exists():
        stats = zonal_stats(wards, str(lst), stats=["mean"], nodata=float("nan"))
        wards["Mean_LST_C"] = [None if s["mean"] is None else round(float(s["mean"]), 3) for s in stats]
    if trees.exists():
        stats = zonal_stats(wards, str(trees), stats=["mean"], nodata=255)
        wards["Canopy_Fraction"] = [None if s["mean"] is None else round(float(s["mean"]), 4) for s in stats]
    ndvi = output_dir / "ndvi_x10000.tif"
    if ndvi.exists():
        stats = zonal_stats(wards, str(ndvi), stats=["mean"], nodata=-32768)
        wards["Mean_NDVI"] = [None if s["mean"] is None else round(float(s["mean"]) / 10000, 4) for s in stats]
    projected = wards if wards.crs is not None and wards.crs.is_projected else wards.to_crs(wards.estimate_utm_crs())
    wards["Ward_Area_m2"] = projected.geometry.area.round(1).to_numpy()
    return wards


def _next_to(mask):
    """Pixels sharing an edge with a True pixel of mask (4-neighbour dilation)."""
    import numpy as np
    out = np.zeros_like(mask)
    out[1:, :] |= mask[:-1, :]
    out[:-1, :] |= mask[1:, :]
    out[:, 1:] |= mask[:, :-1]
    out[:, :-1] |= mask[:, 1:]
    return out


def add_plantable_space(wards, output_dir, road_mask=None, landuse_mask=None):
    """Plantable area and street-verge length per ward (improvements #10, #5, #6).

    Plantable land is bare ground plus CROPLAND_PLANTABLE_SHARE of cropland
    from the land-cover model. Removed from it: OpenStreetMap roads, and land
    use that cannot take trees (airports, railways, water, military land,
    cemeteries; landuse_mask bit 1). Columns:

      Plantable_Area_Raw_m2     before any OpenStreetMap removal
      Plantable_Area_m2         after roads and excluded land use
      Plantable_Public_Area_m2  part of it in parks, forests and campuses (bit 2)
      Street_Verge_m            length of road edge with no tree, water or
                                excluded land next to it (both sides counted)

    Writes outputs/plantable_space.tif (1 bare, 2 cropland, 0 other, 255 no data).
    """
    import numpy as np
    import rasterio
    from backend.config import CROPLAND_PLANTABLE_SHARE

    output_dir = Path(output_dir)
    source = output_dir / "plantable_land.tif"
    if not source.exists():
        return wards
    with rasterio.open(source) as src:
        raw = src.read(1)
        profile = src.profile.copy()
        pixel_m = abs(src.transform.a)
        pixel_m2 = abs(src.transform.a * src.transform.e)
    valid = raw != 255
    roads = road_mask if road_mask is not None and road_mask.shape == raw.shape else None
    landuse = landuse_mask if landuse_mask is not None and landuse_mask.shape == raw.shape else None
    excluded = (landuse & 1).astype(bool) if landuse is not None else np.zeros(raw.shape, bool)
    public = (landuse & 2).astype(bool) & ~excluded if landuse is not None else None

    remove = excluded.copy()
    if roads is not None:
        remove |= roads
    land = np.where(remove & valid, 0, raw).astype(np.uint8)

    def write(name, array):
        with rasterio.open(output_dir / name, "w", **profile) as dst:
            dst.write(array.astype(np.uint8), 1)
        return output_dir / name

    def areas(path):
        stats = zonal_stats(wards, str(path), categorical=True, nodata=255)
        return [round((s.get(1, 0) + CROPLAND_PLANTABLE_SHARE * s.get(2, 0)) * pixel_m2, 1) for s in stats]

    wards["Plantable_Area_m2"] = areas(write("plantable_space.tif", land))
    if roads is not None or landuse is not None:
        wards["Plantable_Area_Raw_m2"] = areas(source)
    if public is not None:
        tmp = write("plantable_public.tif", np.where(valid, np.where(public, land, 0), 255))
        wards["Plantable_Public_Area_m2"] = areas(tmp)
        tmp.unlink(missing_ok=True)
    if roads is not None:
        trees = np.zeros(raw.shape, bool)
        tree_path = output_dir / "tree_cover.tif"
        if tree_path.exists():
            with rasterio.open(tree_path) as src:
                trees = src.read(1) == 1
        verge = _next_to(roads) & ~roads & valid & ~excluded & ~trees
        path = write("street_verge.tif", np.where(valid, verge, 255))
        stats = zonal_stats(wards, str(path), categorical=True, nodata=255)
        wards["Street_Verge_m"] = [round(s.get(1, 0) * pixel_m, 1) for s in stats]
    return wards


class ZonalStatistics:

    def __init__(self, wards, raster):

        self.wards = wards
        self.raster = raster
        self.results = None

    # =====================================================
    # COMPUTE ZONAL STATS
    # =====================================================

    def compute(self):

        print()
        print("=" * 70)
        print("COMPUTING ZONAL STATISTICS")
        print("=" * 70)

        stats = zonal_stats(

            self.wards,
            self.raster.name,

            stats=[
                "min",
                "max",
                "mean",
                "median",
                "std",
                "count"
            ],

            nodata=self.raster.nodata,

            geojson_out=False

        )

        df = self.wards.copy()

        df["Impact_Min"] = [s["min"] for s in stats]
        df["Impact_Max"] = [s["max"] for s in stats]
        df["Impact_Mean"] = [s["mean"] for s in stats]
        df["Impact_Median"] = [s["median"] for s in stats]
        df["Impact_STD"] = [s["std"] for s in stats]
        df["Pixel_Count"] = [s["count"] for s in stats]

        self.results = df

        print("✓ Zonal Statistics Computed")

        return self.results

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        print()
        print("=" * 70)
        print("WARD STATISTICS SUMMARY")
        print("=" * 70)

        print(f"Total Wards : {len(self.results)}")

        print(
            "Average Impact Score :",
            round(
                self.results["Impact_Mean"].mean(),
                2
            )
        )

        print(
            "Highest Impact Score :",
            round(
                self.results["Impact_Max"].max(),
                2
            )
        )

        print(
            "Lowest Impact Score :",
            round(
                self.results["Impact_Min"].min(),
                2
            )
        )

        print("=" * 70)