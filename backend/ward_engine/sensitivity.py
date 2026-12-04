"""Ward ranking sensitivity to the benefit weights (improvement #5).

The official ward Priority score (Composite_Score) comes from the impact
raster, which uses the expert weights heat 0.35, canopy 0.30,
vulnerability 0.20, vegetation 0.15. This shifts each weight by +-10 %
(the others rescaled so the weights still sum to 1), re-scores every ward
from this run's per-ward factor means, and measures how much the top
wards change. Result: outputs/sensitivity.json.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

DEFAULT_WEIGHTS = {"heat": 0.35, "canopy": 0.30, "vulnerability": 0.20, "vegetation": 0.15}
FACTOR_COLUMNS = {"heat": "Factor_Heat", "canopy": "Factor_Canopy",
                  "vulnerability": "Factor_Vulnerability", "vegetation": "Factor_Vegetation"}
STEP = 0.10
TOP_K = 20
FILENAME = "sensitivity.json"


def factor_table(df: pd.DataFrame) -> pd.DataFrame | None:
    """This run's per-ward factor means, or None if the run has none."""
    if not all(c in df for c in FACTOR_COLUMNS.values()):
        return None
    table = pd.DataFrame({k: pd.to_numeric(df[c], errors="coerce") for k, c in FACTOR_COLUMNS.items()},
                         index=df.index)
    return table if table.notna().any().any() else None


def reweighted_scores(base, table: pd.DataFrame, weights: dict,
                      default: dict = DEFAULT_WEIGHTS) -> pd.Series:
    """Priority score x (factor mix with new weights / mix with default weights).

    Equals the Priority score at the default weights.
    """
    base = pd.to_numeric(pd.Series(base, index=table.index), errors="coerce").fillna(0)
    keys = [k for k in weights if k in table and table[k].notna().any()]
    if not keys:
        return base
    filled = table[keys].fillna(table[keys].median())

    def mix(w):
        total = sum(w[k] for k in keys)
        if total <= 0:
            return pd.Series(0.0, index=table.index)
        return sum(w[k] * filled[k] for k in keys) / total

    d, c = mix(default), mix(weights)
    ratio = (c / d.where(d > 0)).fillna(1.0)
    return (base * ratio).clip(0, 100)


def shifted(weights: dict, key: str, factor: float) -> dict:
    """Scale one weight by `factor` and rescale the rest so the sum stays 1."""
    new = {key: weights[key] * factor}
    others = sum(v for k, v in weights.items() if k != key)
    for k, v in weights.items():
        if k != key:
            new[k] = v / others * (1 - new[key]) if others > 0 else 0.0
    return new


def _order(scores: pd.Series) -> list:
    return list(scores.sort_values(ascending=False, kind="stable").index)


def analyse(df: pd.DataFrame, k: int = TOP_K, step: float = STEP) -> dict | None:
    """Top-k stability for every +-step weight shift. None without factors."""
    table = factor_table(df)
    if table is None or "Composite_Score" not in df:
        return None
    base = pd.to_numeric(df["Composite_Score"], errors="coerce").fillna(0)
    names = df["ward_name"].astype(str) if "ward_name" in df else pd.Series(df.index.astype(str), index=df.index)
    k = max(1, min(k, int((base > 0).sum()) or len(df)))
    base_order = _order(base)
    base_top = base_order[:k]
    base_rank = {idx: r for r, idx in enumerate(base_order, 1)}

    scenarios = []
    for key in DEFAULT_WEIGHTS:
        for sign in (+1, -1):
            weights = shifted(DEFAULT_WEIGHTS, key, 1 + sign * step)
            scores = reweighted_scores(base, table, weights)
            order = _order(scores)
            top = order[:k]
            rank = {idx: r for r, idx in enumerate(order, 1)}
            kept = len(set(top) & set(base_top))
            shifts = [abs(rank[i] - base_rank[i]) for i in base_top]
            scenarios.append({
                "factor": key,
                "change_pct": round(sign * step * 100),
                "weights": {w: round(v, 4) for w, v in weights.items()},
                "top_k_kept": kept,
                "top_k_kept_pct": round(100 * kept / k, 1),
                "rank_correlation": round(float(base.corr(scores, method="spearman")), 4),
                "max_rank_shift_in_top_k": int(max(shifts)) if shifts else 0,
                "entered_top_k": [names[i] for i in top if i not in base_top],
                "left_top_k": [names[i] for i in base_top if i not in top],
            })

    kept = [s["top_k_kept_pct"] for s in scenarios]
    corr = [s["rank_correlation"] for s in scenarios]
    worst = min(scenarios, key=lambda s: (s["top_k_kept_pct"], s["rank_correlation"]))
    return {
        "method": f"each weight x (1 +- {step:.0%}), others rescaled to sum 1; wards re-scored "
                  "from this run's per-ward factor means",
        "base_weights": DEFAULT_WEIGHTS,
        "k": k,
        "wards": int(len(df)),
        "summary": {
            "min_top_k_kept_pct": min(kept),
            "mean_top_k_kept_pct": round(sum(kept) / len(kept), 1),
            "min_rank_correlation": min(corr),
            "most_sensitive": f"{worst['factor']} {worst['change_pct']:+d}%",
        },
        "scenarios": scenarios,
    }


def write(df: pd.DataFrame, output_dir) -> dict | None:
    result = analyse(df)
    path = Path(output_dir) / FILENAME
    if result is None:
        path.unlink(missing_ok=True)
        return None
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
