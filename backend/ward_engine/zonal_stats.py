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
    """Mean LST (deg C), canopy share and area per ward (improvement #7)."""
    output_dir = Path(output_dir)
    lst = output_dir / "lst_celsius.tif"
    trees = output_dir / "tree_cover.tif"
    if lst.exists():
        stats = zonal_stats(wards, str(lst), stats=["mean"], nodata=float("nan"))
        wards["Mean_LST_C"] = [None if s["mean"] is None else round(float(s["mean"]), 3) for s in stats]
    if trees.exists():
        stats = zonal_stats(wards, str(trees), stats=["mean"], nodata=255)
        wards["Canopy_Fraction"] = [None if s["mean"] is None else round(float(s["mean"]), 4) for s in stats]
    projected = wards if wards.crs is not None and wards.crs.is_projected else wards.to_crs(wards.estimate_utm_crs())
    wards["Ward_Area_m2"] = projected.geometry.area.round(1).to_numpy()
    return wards


def add_plantable_space(wards, output_dir, road_mask=None):
    """Plantable area per ward in m² (improvement #10).

    Bare land counts in full, cropland at CROPLAND_PLANTABLE_SHARE. Road
    pixels (OpenStreetMap mask on the same grid) are removed. Writes
    outputs/plantable_space.tif (1 bare, 2 cropland, 0 other, 255 no data).
    """
    import numpy as np
    import rasterio
    from backend.config import CROPLAND_PLANTABLE_SHARE

    output_dir = Path(output_dir)
    source = output_dir / "plantable_land.tif"
    if not source.exists():
        return wards
    with rasterio.open(source) as src:
        land = src.read(1)
        profile = src.profile.copy()
        pixel_m2 = abs(src.transform.a * src.transform.e)
    before = land.copy()
    if road_mask is not None and road_mask.shape == land.shape:
        land = np.where(road_mask & (land != 255), 0, land).astype(np.uint8)
    space = output_dir / "plantable_space.tif"
    with rasterio.open(space, "w", **profile) as dst:
        dst.write(land, 1)

    def areas(path):
        stats = zonal_stats(wards, str(path), categorical=True, nodata=255)
        return [round((s.get(1, 0) + CROPLAND_PLANTABLE_SHARE * s.get(2, 0)) * pixel_m2, 1) for s in stats]

    wards["Plantable_Area_m2"] = areas(space)
    if road_mask is not None:
        tmp = output_dir / "plantable_land_before_roads.tif"
        with rasterio.open(tmp, "w", **profile) as dst:
            dst.write(before, 1)
        wards["Plantable_Area_Before_Roads_m2"] = areas(tmp)
        tmp.unlink(missing_ok=True)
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