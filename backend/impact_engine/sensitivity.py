"""Weight sensitivity utilities for real, supplied normalized factor arrays."""
from __future__ import annotations

import numpy as np


def weighted_score(factors: dict[str, np.ndarray], weights: dict[str, float]) -> np.ndarray:
    if set(factors) != set(weights):
        raise ValueError("Factors and weights must have identical keys.")
    return sum(np.asarray(factors[key], dtype=float) * weight for key, weight in weights.items())


def top_k_stability(baseline: np.ndarray, alternative: np.ndarray, k: int = 10) -> float:
    """Jaccard overlap of top-k indices; returns 1 for identical top-k sets."""
    if len(baseline) != len(alternative) or k <= 0:
        raise ValueError("Scores must share length and k must be positive.")
    k = min(k, len(baseline))
    base = set(np.argsort(baseline)[-k:])
    alt = set(np.argsort(alternative)[-k:])
    return len(base & alt) / len(base | alt) if base | alt else 1.0
