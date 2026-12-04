"""Honest accuracy on validation pixels no training tile covers (improvement #4).

The dataset was cut into 256 px tiles every 128 px and split at random, so
97 % of validation pixels also appear in a training tile, and the checkpoint
was chosen on the validation loss. The reported validation accuracy is
therefore close to a training score. This script scores only the validation
pixels outside every training tile and writes outputs/model_evaluation.json
with both figures.

Usage: .venv311/Scripts/python.exe scripts/evaluate_holdout.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.ai_engine.evaluation import metrics_from_confusion  # noqa: E402
from src.models.segformer import CanopySegFormer  # noqa: E402

DATASET = ROOT / "dataset"
TILE = 256
CLASSES = ["bare", "tree", "built-up", "cropland"]


def _ids(folder: Path) -> dict[int, Path]:
    out = {}
    for path in folder.glob("*.tif"):
        digits = re.sub(r"\D", "", path.stem)
        if digits:
            out[int(digits)] = path
    return out


def _train_cover(meta: pd.DataFrame, train_ids: set, row: int, col: int) -> np.ndarray:
    """Mask of this tile's pixels that also lie inside any training tile."""
    cover = np.zeros((TILE, TILE), dtype=bool)
    near = meta[meta.tile_id.isin(train_ids) & ((meta.row - row).abs() < TILE) & ((meta.col - col).abs() < TILE)]
    for _, t in near.iterrows():
        r0, c0 = max(t.row - row, 0), max(t.col - col, 0)
        r1, c1 = min(t.row - row + TILE, TILE), min(t.col - col + TILE, TILE)
        cover[r0:r1, c0:c1] = True
    return cover


def _report_metrics(m: dict) -> dict:
    return {
        "pixel_accuracy": round(m["pixel_accuracy"], 4),
        "macro_f1": round(m["macro_f1"], 4),
        "mean_iou": round(m["mean_iou"], 4),
        "per_class_iou": {CLASSES[r["class_id"]]: round(r["iou"], 4) for r in m["per_class"]},
        "pixels": int(sum(r["pixels"] for r in m["per_class"])),
    }


def main() -> None:
    meta = pd.read_csv(DATASET / "tile_metadata.csv")
    val = _ids(DATASET / "val" / "images")
    masks = _ids(DATASET / "val" / "masks")
    train_ids = set(_ids(DATASET / "train" / "images"))

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = CanopySegFormer(num_classes=4).to(device)
    state = torch.load(ROOT / "checkpoints" / "best_model.pth", map_location=device, weights_only=True)
    model.load_state_dict(state, strict=True)
    model.eval()

    all_px = np.zeros((4, 4), dtype=np.int64)
    holdout = np.zeros((4, 4), dtype=np.int64)
    overlap_shares = []
    with torch.no_grad():
        for tile_id, image_path in sorted(val.items()):
            if tile_id not in masks:
                continue
            info = meta[meta.tile_id == tile_id]
            if info.empty:
                continue
            row, col = int(info.row.iloc[0]), int(info.col.iloc[0])
            with rasterio.open(image_path) as src:
                image = src.read().astype("float32") / 10000.0
            with rasterio.open(masks[tile_id]) as src:
                target = src.read(1).astype("int64")
            logits = model(torch.from_numpy(image).unsqueeze(0).to(device))
            pred = F.interpolate(logits, size=target.shape, mode="bilinear", align_corners=False).argmax(1).cpu().numpy()[0]
            valid = (target >= 0) & (target < 4)
            seen = _train_cover(meta, train_ids, row, col)
            overlap_shares.append(float(seen.mean()))
            np.add.at(all_px, (target[valid], pred[valid]), 1)
            free = valid & ~seen
            np.add.at(holdout, (target[free], pred[free]), 1)

    result = {
        "model": "SegFormer-B0, 13 Sentinel-2 bands, 4 classes",
        "classes": CLASSES,
        "validation": {**_report_metrics(metrics_from_confusion(all_px)), "tiles": len(overlap_shares)},
        "holdout": _report_metrics(metrics_from_confusion(holdout)),
        "train_overlap_share": round(float(np.mean(overlap_shares)), 4),
        "caveats": [
            f"{np.mean(overlap_shares):.0%} of validation pixels also lie in a training tile "
            "(256 px tiles every 128 px, split at random).",
            "The checkpoint was chosen on validation loss.",
            "Holdout pixels sit next to training tiles in the same scene, so even the holdout "
            "figure is optimistic for a new city.",
        ],
    }
    out = ROOT / "outputs" / "model_evaluation.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("validation", "holdout", "train_overlap_share")}, indent=2))


if __name__ == "__main__":
    main()
