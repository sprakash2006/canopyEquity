import pytest

from backend.impact_engine.weighting import validated_weights


def test_default_expert_weights_sum_to_one():
    assert sum(validated_weights().values()) == pytest.approx(1.0)


def test_invalid_weight_keys_are_rejected():
    with pytest.raises(ValueError):
        validated_weights({"heat": 1.0})
