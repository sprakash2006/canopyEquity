"""
==========================================================
CanopyAI
Ward Engine
Loader
==========================================================
"""

from pathlib import Path
from backend.runtime_layers import WARDS_FILENAME, valid_runtime_layers
from backend.settings import DATA_DIR, OUTPUT_DIR, UPLOAD_DIR

import geopandas as gpd
import rasterio


class WardLoader:

    # Delhi's wards; used unless a fetched city's wards match latest.tif.
    BASELINE_WARDS = "mcd_wards_master.geojson"

    def __init__(self, data_dir=None, upload_dir=None, output_dir=None):

        self.data_dir = Path(data_dir or DATA_DIR)

        self.upload_dir = Path(upload_dir or UPLOAD_DIR)

        self.output_dir = Path(output_dir or OUTPUT_DIR)

        # "fetched" or "baseline" (issue #30).
        self.source = None

        self.wards = None

        self.impact = None

    # =====================================================
    # LOAD WARD BOUNDARIES
    # =====================================================

    def load_wards(self):

        # A fetched city's own wards, only if they belong to the current
        # latest.tif (same manifest check as the other runtime layers).
        if WARDS_FILENAME in valid_runtime_layers(self.upload_dir):
            path = self.upload_dir / WARDS_FILENAME
            self.source = "fetched"
        else:
            path = self.data_dir / self.BASELINE_WARDS
            self.source = "baseline"

        if not path.exists():

            raise FileNotFoundError(
                f"Ward GeoJSON not found: {path}"
            )

        self.wards = gpd.read_file(path)

        print()
        print("=" * 70)
        print("WARD BOUNDARIES LOADED")
        print("=" * 70)
        print(f"File   : {path.name} ({self.source})")
        print(f"Wards  : {len(self.wards)}")
        print(f"CRS    : {self.wards.crs}")

        return self.wards

    # =====================================================
    # LOAD IMPACT SCORE
    # =====================================================

    def load_impact(self):

        path = self.output_dir / "impact_score.tif"

        if not path.exists():

            raise FileNotFoundError(
                "impact_score.tif not found."
            )

        self.impact = rasterio.open(path)

        print()
        print("=" * 70)
        print("IMPACT SCORE LOADED")
        print("=" * 70)
        print(f"Width  : {self.impact.width}")
        print(f"Height : {self.impact.height}")
        print(f"CRS    : {self.impact.crs}")

        return self.impact

    # =====================================================
    # REPROJECT WARDS
    # =====================================================

    def reproject_wards(self):

        if self.wards.crs != self.impact.crs:

            print()
            print("=" * 70)
            print("REPROJECTING WARD BOUNDARIES")
            print("=" * 70)

            print(f"From : {self.wards.crs}")
            print(f"To   : {self.impact.crs}")

            self.wards = self.wards.to_crs(
                self.impact.crs
            )

            print("✓ Reprojection Successful")

        else:

            print()
            print("Ward CRS already matches raster CRS.")

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        print()
        print("=" * 70)
        print("WARD ENGINE DATA READY")
        print("=" * 70)

        print(f"Total Wards : {len(self.wards)}")
        print(f"Raster Size : {self.impact.width} x {self.impact.height}")
        print(f"Raster CRS  : {self.impact.crs}")
        print(f"Ward CRS    : {self.wards.crs}")

    # =====================================================
    # LOAD EVERYTHING
    # =====================================================

    def load_all(self):

        self.load_wards()

        self.load_impact()

        self.reproject_wards()

        self.summary()

        return {

            "wards": self.wards,

            "impact": self.impact

        }