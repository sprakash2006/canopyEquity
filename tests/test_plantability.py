import numpy as np

from backend.impact_engine.plantability import PlantabilityEngine


def test_segformer_classes_use_expected_plantability_rules():
    landcover = np.array([[0, 1, 2, 3]], dtype=np.uint8)
    scores = PlantabilityEngine.landcover_score(landcover)
    assert np.allclose(scores, [[0.8, 0.0, 0.0, 0.4]])
