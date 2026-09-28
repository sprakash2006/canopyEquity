"""
==========================================================
CanopyAI
Impact Engine
GeoTIFF Loader
==========================================================
"""

from pathlib import Path
import rasterio


class RasterLoader:

    def __init__(self, data_dir, canopy_prediction_path=None):

        self.data_dir = Path(data_dir)

        self.datasets = {}
        self.canopy_prediction_path = (
            Path(canopy_prediction_path) if canopy_prediction_path else None
        )

    # =====================================================
    # LOAD SINGLE RASTER
    # =====================================================

    def load(self, filename):

        path = self.data_dir / filename

        if not path.exists():

            raise FileNotFoundError(
                f"{filename} not found at {path}"
            )

        raster = rasterio.open(path)

        print(f"Loaded : {filename}")
        print(f"Shape  : {raster.height} x {raster.width}")
        print(f"Bands  : {raster.count}")
        print(f"CRS    : {raster.crs}")
        print("-" * 60)

        return raster

    # =====================================================
    # LOAD ALL RASTERS
    # =====================================================

    def load_all(self):

        self.datasets["sentinel"] = self.load(
            "13-band_satellite.tif"
        )

        # The AI prediction is the authoritative canopy/land-cover layer for
        # this run. The bundled WorldCover layer is only a documented fallback
        # for legacy/demo runs without a model prediction.
        if self.canopy_prediction_path and self.canopy_prediction_path.exists():
            self.datasets["landcover"] = rasterio.open(self.canopy_prediction_path)
            print(f"Loaded AI prediction as landcover: {self.canopy_prediction_path}")
        else:
            self.datasets["landcover"] = self.load("mcd_worldcover_4cls.tif")

        self.datasets["ndvi"] = self.load(
            "mcd_ndvi_2022_2023.tif"
        )

        self.datasets["lst"] = self.load(
            "mcd_lst_2022_2023.tif"
        )

        self.datasets["rainfall"] = self.load(
            "mcd_rainfall_2022_2023.tif"
        )

        self.datasets["vulnerability"] = self.load(
            "mcd_vulnerability_score.tif"
        )

        return self.datasets

    # =====================================================
    # PRINT SUMMARY
    # =====================================================

    def summary(self):

        print("\n" + "=" * 70)
        print("LOADED DATASETS")
        print("=" * 70)

        for name, raster in self.datasets.items():

            print(f"{name.upper()}")

            print(f"Shape : {raster.height} x {raster.width}")

            print(f"Bands : {raster.count}")

            print(f"CRS   : {raster.crs}")

            print("-" * 70)
