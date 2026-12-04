"""
==========================================================
CanopyAI
Normalization Engine
==========================================================
"""

import numpy as np


class Normalizer:

    def __init__(self):
        # Percentile ranges used in the last normalize() call, per layer.
        self.ranges = {}

    # =====================================================
    # Percentile Normalization
    # =====================================================

    # Below this 2-98 % spread a layer is treated as constant.
    CONSTANT_TOLERANCE = 1e-6

    @staticmethod
    def stretch_range(image):
        """The 2nd and 98th percentile of the finite pixels (None if empty)."""
        valid = image[np.isfinite(image)]
        if len(valid) == 0:
            return None
        return float(np.percentile(valid, 2)), float(np.percentile(valid, 98))

    @staticmethod
    def percentile_normalize(image, value_range=None):
        image = image.astype(np.float32)
        if value_range is None:
            value_range = Normalizer.stretch_range(image)
        if value_range is None:
            return np.zeros_like(image)
        p2, p98 = value_range
        if p98 - p2 <= Normalizer.CONSTANT_TOLERANCE:
            # A constant layer (e.g. a placeholder) carries no information.
            # Make it neutral (0.5) rather than letting the stretch collapse
            # it to 0, which would read as "no heat / no water anywhere" (#14).
            return np.where(np.isfinite(image), 0.5, np.nan).astype(np.float32)
        image = np.clip(image, p2, p98)
        normalized = (image - p2) / (p98 - p2 + 1e-8)
        normalized = np.clip(normalized, 0, 1)
        return normalized

    @staticmethod
    def inverse_percentile(image):

        return 1.0 - image

    # =====================================================
    # Normalize All Layers
    # =====================================================

    # Units of the raw layers, for the score_scales.json record (#13).
    UNITS = {"ndvi": "NDVI index (-1..1)", "lst": "land surface temperature, deg C",
             "rainfall": "mm/year for the Delhi baseline (CHIRPS annual total, 2022-23 mean); "
                         "fetched cities use a constant 0.5 placeholder (issue #14)", "vulnerability": "vulnerability index (0..1)"}

    def _normalize_layer(self, name, image):
        value_range = self.stretch_range(image.astype(np.float32))
        self.ranges[name] = {
            "p2": None if value_range is None else value_range[0],
            "p98": None if value_range is None else value_range[1],
            "units": self.UNITS.get(name, ""),
            "maps_to": "p2 -> 0, p98 -> 1 (clipped)",
            "constant": value_range is not None and value_range[1] - value_range[0] <= self.CONSTANT_TOLERANCE,
            "coverage": float(np.isfinite(image).mean()) if image.size else 0.0,
        }
        if self.ranges[name]["constant"]:
            self.ranges[name]["maps_to"] = "constant layer -> 0.5 (neutral, no information)"
        return self.percentile_normalize(image, value_range)

    def normalize(self, rasters):

        normalized = {}

        # NDVI
        normalized["ndvi"] = self._normalize_layer("ndvi", rasters["ndvi"])

        # LST
        normalized["lst"] = self._normalize_layer("lst", rasters["lst"])

        # Rainfall
        normalized["rainfall"] = self._normalize_layer("rainfall", rasters["rainfall"])

        # Vulnerability
        normalized["vulnerability"] = self._normalize_layer("vulnerability", rasters["vulnerability"])

        # Landcover stays categorical
        normalized["landcover"] = rasters["landcover"]

        return normalized

    # =====================================================
    # Statistics
    # =====================================================

    @staticmethod
    def statistics(rasters):

        print("\n" + "=" * 70)
        print("NORMALIZED DATA")
        print("=" * 70)

        for name, img in rasters.items():

            if name == "landcover":

                continue

            print(
                f"{name:15s}"
                f" Min={np.nanmin(img):.3f}"
                f" Max={np.nanmax(img):.3f}"
                f" Mean={np.nanmean(img):.3f}"
            )

        print("=" * 70)