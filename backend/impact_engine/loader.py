"""
==========================================================
CanopyAI
Impact Engine
GeoTIFF Loader
==========================================================
"""

from pathlib import Path
import rasterio

from backend.runtime_layers import SENTINEL_FILENAME, valid_runtime_layers
from backend.settings import UPLOAD_DIR


class RasterLoader:

    def __init__(self, data_dir, canopy_prediction_path=None, upload_dir=UPLOAD_DIR):

        self.data_dir = Path(data_dir)
        self.upload_dir = Path(upload_dir)
        self._valid_runtime = None
        # Where each layer came from: runtime / baseline / prediction (#14).
        self.sources = {}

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

        self.datasets["sentinel"] = self.load_sentinel()

        # The AI prediction is the authoritative canopy/land-cover layer for
        # this run. The bundled WorldCover layer is only a documented fallback
        # for legacy/demo runs without a model prediction.
        if self.canopy_prediction_path and self.canopy_prediction_path.exists():
            self.datasets["landcover"] = rasterio.open(self.canopy_prediction_path)
            self.sources["landcover"] = "prediction"
            print(f"Loaded AI prediction as landcover: {self.canopy_prediction_path}")
        else:
            self.datasets["landcover"] = self.load("mcd_worldcover_4cls.tif")
            self.sources["landcover"] = "baseline"

        self.datasets["ndvi"] = self.load_runtime_or_baseline(
            "ndvi.tif", "mcd_ndvi_2022_2023.tif"
        )

        self.datasets["lst"] = self.load_runtime_or_baseline(
            "lst.tif", "mcd_lst_2022_2023.tif"
        )

        self.datasets["rainfall"] = self.load_runtime_or_baseline(
            "rainfall.tif", "mcd_rainfall_2022_2023.tif"
        )

        self.datasets["vulnerability"] = self.load_runtime_or_baseline(
            "vulnerability.tif", "mcd_vulnerability_score.tif"
        )

        return self.datasets

    def load_sentinel(self):
        # The current upload is always the image being analysed.
        runtime_path = self.upload_dir / SENTINEL_FILENAME
        if runtime_path.exists():
            print(f"Loaded runtime sentinel: {runtime_path}")
            return rasterio.open(runtime_path)
        return self.load("13-band_satellite.tif")

    def load_runtime_or_baseline(self, runtime_filename, baseline_filename):
        # Use a runtime layer only if the manifest says it was built from the
        # current latest.tif; stale layers from another city are ignored.
        if self._valid_runtime is None:
            self._valid_runtime = valid_runtime_layers(self.upload_dir)
        runtime_path = self.upload_dir / runtime_filename
        if runtime_filename in self._valid_runtime:
            raster = rasterio.open(runtime_path)
            print(f"Loaded runtime layer: {runtime_path}")
            self.sources[Path(runtime_filename).stem] = "runtime"
            return raster
        if runtime_path.exists():
            print(f"Ignoring {runtime_path}: not built from the current latest.tif")
        self.sources[Path(runtime_filename).stem] = "baseline"
        return self.load(baseline_filename)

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
