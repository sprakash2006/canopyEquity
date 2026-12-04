"""Hard-constraint interface for verified exclusion rasters.

An exclusion raster must be aligned to the impact grid and use values greater
than zero for pixels where planting is prohibited. No exclusion data is bundled
with the current project, so this class defaults to no additional exclusions.
"""
from __future__ import annotations

import numpy as np


class ExclusionLayerManager:
    def __init__(self, exclusion_layers=None):
        self.exclusion_layers = exclusion_layers or {}

    def combined_mask(self, shape):
        mask = np.zeros(shape, dtype=bool)
        for name, layer in self.exclusion_layers.items():
            if layer.shape != shape:
                raise ValueError(f"Exclusion layer '{name}' does not match the analysis grid.")
            mask |= np.nan_to_num(layer, nan=0) > 0
        return mask

    def apply(self, plantability):
        result = plantability.copy()
        result[self.combined_mask(result.shape)] = 0.0
        return result
