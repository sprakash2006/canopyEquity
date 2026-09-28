import numpy as np
import pytest

from backend.impact_engine.sensitivity import top_k_stability, weighted_score


def test_identical_rankings_are_stable():
    scores = np.array([1, 4, 3, 2])
    assert top_k_stability(scores, scores, k=2) == 1.0


def test_weighted_score_rejects_mismatched_keys():
    with pytest.raises(ValueError):
        weighted_score({"heat": np.array([1])}, {"canopy": 1.0})
