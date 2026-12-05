"""Spatial split (improvement #1) and the new PDF sections (#11)."""

import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _train_spatial():
    spec = importlib.util.spec_from_file_location("train_spatial", ROOT / "scripts" / "train_spatial.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tiles_never_share_pixels_across_splits():
    ts = _train_spatial()
    # A 4 x 4 block scene with tiles every 128 px.
    rows = [(r, c) for r in range(0, 4 * ts.BLOCK - ts.TILE + 1, 128) for c in range(0, 4 * ts.BLOCK - ts.TILE + 1, 128)]
    meta = pd.DataFrame({"tile_id": range(len(rows)), "row": [r for r, _ in rows], "col": [c for _, c in rows]})
    blocks = ts.assign(meta, seed=3)
    split = ts.tile_split(meta, blocks)
    assert {"train", "test", "val"} <= set(split.dropna())
    import numpy as np
    owner = np.full((4 * ts.BLOCK, 4 * ts.BLOCK), "", dtype=object)
    for (_, t), part in zip(meta.iterrows(), split):
        if pd.isna(part):
            continue
        window = owner[t.row:t.row + ts.TILE, t.col:t.col + ts.TILE]
        assert set(np.unique(window)) <= {"", part}       # no pixel used by two splits
        window[:] = part


def test_tile_crossing_a_split_border_is_dropped():
    ts = _train_spatial()
    meta = pd.DataFrame({"tile_id": [0], "row": [ts.BLOCK - 128], "col": [0]})
    blocks = {(0, 0): "train", (1, 0): "test"}
    assert pd.isna(ts.tile_split(meta, blocks).iloc[0])


def test_report_evaluation_columns_handle_both_layouts():
    from backend.report_engine.report_extras import evaluation_columns
    new = {"test": {"mean_iou": 0.6}, "baseline_test": {"mean_iou": 0.55}}
    assert [c for c, _ in evaluation_columns(new)] == ["Held-out test blocks", "Same split, original recipe"]
    old = {"validation": {"mean_iou": 0.7}, "holdout": {"mean_iou": 0.6}}
    assert evaluation_columns(old)[0][0] == "Holdout pixels only"
    assert evaluation_columns({}) == []


def test_report_plan_tables():
    from backend.report_engine.report_extras import land_rows, top_ward_rows
    df = pd.DataFrame({"ward_name": ["A", "B"], "Final_Rank": [2, 1], "Composite_Score": [50, 90],
                       "Plantable_Area_m2": [1e6, 2e6], "Plantable_Area_Raw_m2": [1.5e6, 2e6],
                       "Ground_Trees": [10, 0], "Street_Trees": [0, 5], "Street_Verge_m": [0, 200],
                       "Recommended_Trees": [10, 5], "Recommended_Species": ["Neem", "Arjun"],
                       "Street_Species": [None, "Amaltas"], "Absolute_Need_Score": [60, 80]})
    labels = [r[0] for r in land_rows(df, {})]
    assert "Street trees" in labels and "Wards with no trees planned" in labels
    land = dict((r[0], r[1]) for r in land_rows(df, {}))
    assert land["Plantable land"] == "3.0 km2"
    top = top_ward_rows(df)
    assert top[1][1] == "B" and top[1][7] == "Amaltas" and top[2][7] == "--"
