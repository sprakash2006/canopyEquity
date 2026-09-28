import numpy as np

from backend.impact_engine.impact_score import ImpactScoreEngine


def test_non_plantable_pixels_never_receive_impact():
    rasters = {
        "benefit": np.array([[1.0, 0.0]], dtype=np.float32),
        "plantability": np.array([[0.0, 1.0]], dtype=np.float32),
    }
    result = ImpactScoreEngine().compute(rasters)
    assert result["impact_score"][0, 0] == 0.0
    assert result["impact_score"][0, 1] == 0.0
