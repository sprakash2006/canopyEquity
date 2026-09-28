"""Explicit, auditable expert-MCDA weighting for the benefit model."""

EXPERT_MCDA_WEIGHTS = {
    "heat": 0.35,
    "canopy": 0.30,
    "vulnerability": 0.20,
    "vegetation": 0.15,
}


def validated_weights(weights=None):
    result = dict(EXPERT_MCDA_WEIGHTS if weights is None else weights)
    if set(result) != set(EXPERT_MCDA_WEIGHTS):
        raise ValueError(f"Weights must contain exactly: {sorted(EXPERT_MCDA_WEIGHTS)}")
    total = sum(result.values())
    if total <= 0:
        raise ValueError("Weight total must be positive.")
    return {key: value / total for key, value in result.items()}
