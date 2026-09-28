import numpy as np

from backend.impact_engine.exclusions import ExclusionLayerManager


def test_exclusions_force_plantability_to_zero():
    plantability = np.ones((2, 2), dtype=np.float32)
    excluded = np.array([[1, 0], [0, 1]], dtype=np.uint8)
    result = ExclusionLayerManager({"verified_roads": excluded}).apply(plantability)
    assert np.array_equal(result, [[0, 1], [1, 0]])
