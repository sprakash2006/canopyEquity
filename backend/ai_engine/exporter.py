"""
==========================================================
CanopyAI
AI Engine
GeoTIFF Exporter
==========================================================
"""

from pathlib import Path
from backend.settings import OUTPUT_DIR

import numpy as np
import rasterio

from backend.ai_engine.stitcher import NODATA_CLASS
from rasterio.warp import (
    calculate_default_transform,
    reproject,
    Resampling
)


class GeoTIFFExporter:

    def __init__(
        self,
        mask,
        confidence,
        reference_dataset,
        output_path=OUTPUT_DIR / "canopy_prediction.tif"
    ):

        self.mask = mask
        self.confidence = confidence
        self.reference = reference_dataset
        self.output_path = Path(output_path)

    # =====================================================
    # EXPORT ORIGINAL GEOTIFF
    # =====================================================

    def export(self):

        print()
        print("=" * 70)
        print("EXPORTING GEOTIFF")
        print("=" * 70)

        self.output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        profile = self.reference.profile.copy()

        profile.update(

            dtype=rasterio.uint8,

            count=1,

            compress="lzw",

            # Not inherited from the input image: its nodata 0 is class 0
            # "bare/other", which the impact aligner then dropped (#27).
            nodata=NODATA_CLASS

        )

        with rasterio.open(

            self.output_path,

            "w",

            **profile

        ) as dst:

            dst.write(

                self.mask,

                1

            )

        print("✓ Original GeoTIFF Exported")

        print(self.output_path.resolve())

        # --------------------------------------------
        # Create Web Version Automatically
        # --------------------------------------------

        self.export_web_version()
        self.export_confidence()

        return self.output_path

    def export_confidence(self):
        """Export max-softmax confidence (certainty, not measured accuracy)."""
        if self.confidence is None:
            return
        path = self.output_path.parent / "confidence.tif"
        profile = self.reference.profile.copy()
        profile.update(dtype=rasterio.float32, count=1, compress="lzw", nodata=-9999.0)
        # Pixels without input data are NaN in the confidence map (#27).
        confidence = self.confidence.astype("float32")
        missing = ~np.isfinite(confidence)
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(np.where(missing, -9999.0, confidence).astype("float32"), 1)

        # `1 - confidence` is an uncertainty proxy, not predictive entropy.
        uncertainty_path = self.output_path.parent / "uncertainty.tif"
        with rasterio.open(uncertainty_path, "w", **profile) as dst:
            dst.write(np.where(missing, -9999.0, 1.0 - confidence).astype("float32"), 1)

        self._export_web_float(path, self.output_path.parent / "confidence_web.tif")

    @staticmethod
    def _export_web_float(source_path, destination):
        with rasterio.open(source_path) as src:
            transform, width, height = calculate_default_transform(src.crs, "EPSG:4326", src.width, src.height, *src.bounds)
            kwargs = src.meta.copy()
            kwargs.update(crs="EPSG:4326", transform=transform, width=width, height=height, compress="lzw")
            with rasterio.open(destination, "w", **kwargs) as dst:
                reproject(source=rasterio.band(src, 1), destination=rasterio.band(dst, 1), src_transform=src.transform, src_crs=src.crs, dst_transform=transform, dst_crs="EPSG:4326", resampling=Resampling.bilinear)

    # =====================================================
    # EXPORT WEB VERSION (EPSG:4326)
    # =====================================================

    def export_web_version(self):

        print()
        print("=" * 70)
        print("CREATING WEB GEOTIFF")
        print("=" * 70)

        destination = self.output_path.parent / "canopy_prediction_web.tif"

        dst_crs = "EPSG:4326"

        with rasterio.open(self.output_path) as src:

            transform, width, height = calculate_default_transform(

                src.crs,

                dst_crs,

                src.width,

                src.height,

                *src.bounds

            )

            kwargs = src.meta.copy()

            kwargs.update({

                "crs": dst_crs,

                "transform": transform,

                "width": width,

                "height": height,

                "compress": "lzw"

            })

            with rasterio.open(

                destination,

                "w",

                **kwargs

            ) as dst:

                reproject(

                    source=rasterio.band(src, 1),

                    destination=rasterio.band(dst, 1),

                    src_transform=src.transform,

                    src_crs=src.crs,

                    dst_transform=transform,

                    dst_crs=dst_crs,

                    resampling=Resampling.nearest

                )

        print("✓ Web GeoTIFF Created")

        print(destination.resolve())

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        print()

        print("=" * 70)

        print("EXPORT SUMMARY")

        print("=" * 70)

        print("Original :", self.output_path)

        print("Web      :", self.output_path.parent / "canopy_prediction_web.tif")

        print("CRS      :", self.reference.crs)

        print("Size     :", self.reference.width, "x", self.reference.height)

        print("=" * 70)
