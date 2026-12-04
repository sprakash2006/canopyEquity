"""
==========================================================
CanopyAI
GeoTIFF Exporter
==========================================================
"""

from pathlib import Path
from backend.settings import OUTPUT_DIR

import rasterio
import numpy as np


class GeoTIFFExporter:

    def __init__(self, reference_dataset):

        self.reference = reference_dataset

        self.output_dir = OUTPUT_DIR

        self.output_dir.mkdir(exist_ok=True)

    # =====================================================
    # EXPORT SINGLE BAND
    # =====================================================

    def export(self, image, filename, dtype):

        path = self.output_dir / filename

        profile = self.reference.profile.copy()

        profile.update(

            dtype=dtype,

            count=1,

            compress="lzw"

        )

        with rasterio.open(

            path,

            "w",

            **profile

        ) as dst:

            dst.write(

                image.astype(dtype),

                1

            )

        print(f"Saved : {path}")

    # The four benefit factors, 0..1 (higher = more need), so the ward step
    # can average them per ward and the Planner can re-weight this run's
    # own data (improvement #3). NaN wherever the impact score is NaN.
    FACTOR_FILES = {
        "heat": "factor_heat.tif",
        "canopy": "factor_canopy.tif",
        "vulnerability": "factor_vulnerability.tif",
        "vegetation": "factor_vegetation.tif",
    }

    def export_factors(self, rasters):
        invalid = ~np.isfinite(rasters["impact_score"])
        factors = {
            "heat": rasters["lst"],
            "canopy": rasters["canopy_deficit"],
            "vulnerability": rasters["vulnerability"],
            "vegetation": 1 - np.nan_to_num(rasters["ndvi"], nan=0.5),
        }
        profile = self.reference.profile.copy()
        profile.update(dtype=np.float32, count=1, compress="lzw", nodata=np.nan)
        for name, values in factors.items():
            data = np.clip(np.asarray(values, dtype=np.float32), 0, 1)
            data[invalid] = np.nan
            path = self.output_dir / self.FACTOR_FILES[name]
            with rasterio.open(path, "w", **profile) as dst:
                dst.write(data, 1)
            print(f"Saved : {path}")

    def export_climate_inputs(self, lst_celsius, landcover, tree_class=1, ndvi=None):
        """Surface temperature in deg C and a tree mask (1 tree, 0 other,
        255 no data), so the ward step can fit cooling vs canopy (#7).
        Raw NDVI (x 10000, int16) feeds the fixed-range need score (#8)."""
        profile = self.reference.profile.copy()
        if ndvi is not None:
            raw = np.asarray(ndvi, dtype=np.float32)
            scaled = np.where(np.isfinite(raw), np.clip(raw, -1, 1) * 10000, -32768).astype(np.int16)
            ndvi_profile = profile.copy()
            ndvi_profile.update(dtype=np.int16, count=1, compress="lzw", nodata=-32768)
            with rasterio.open(self.output_dir / "ndvi_x10000.tif", "w", **ndvi_profile) as dst:
                dst.write(scaled, 1)
        profile.update(dtype=np.float32, count=1, compress="lzw", nodata=np.nan)
        with rasterio.open(self.output_dir / "lst_celsius.tif", "w", **profile) as dst:
            dst.write(np.asarray(lst_celsius, dtype=np.float32), 1)
        land = np.asarray(landcover)
        trees = np.where(land == 255, 255, (land == tree_class).astype(np.uint8)).astype(np.uint8)
        profile.update(dtype=np.uint8, nodata=255)
        with rasterio.open(self.output_dir / "tree_cover.tif", "w", **profile) as dst:
            dst.write(trees, 1)
        plantable = np.where(land == 255, 255, np.select([land == 0, land == 3], [1, 2], 0)).astype(np.uint8)
        with rasterio.open(self.output_dir / "plantable_land.tif", "w", **profile) as dst:
            dst.write(plantable, 1)
        print(f"Saved : {self.output_dir / 'lst_celsius.tif'}")
        print(f"Saved : {self.output_dir / 'plantable_land.tif'}")
        print(f"Saved : {self.output_dir / 'tree_cover.tif'}")

    # =====================================================
    # EXPORT EVERYTHING
    # =====================================================

    def export_all(self, rasters):

        print()

        print("=" * 70)

        print("EXPORTING RESULTS")

        print("=" * 70)

        self.export(

            rasters["impact_score"],

            "impact_score.tif",

            np.float32

        )

        self.export(

            rasters["impact_class"],

            "impact_class.tif",

            np.uint8

        )

        self.export(

            rasters["benefit"],

            "benefit.tif",

            np.float32

        )

        self.export(

            rasters["plantability"],

            "plantability.tif",

            np.float32

        )

        self.export(

            rasters["canopy_deficit"],

            "canopy_deficit.tif",

            np.float32

        )

        print()

        print("=" * 70)

        print("ALL FILES EXPORTED")

        print("=" * 70)