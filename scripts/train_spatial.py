"""Retrain the land-cover model on a spatial split (improvements #1 and #2).

The original split put 256 px tiles, cut every 128 px, into train and
validation at random, so 97 % of validation pixels were also training pixels.
Here the scene is cut into BLOCK x BLOCK pixel blocks (about 10 km). Whole
blocks go to train, validation or test, and a tile is used only when every
block it touches is in the same split, so no test or validation pixel is ever
seen in training. The block assignment is chosen (from fixed seeds) so that
the test and validation blocks have about the city's share of each class.

Two recipes can be trained on the same split:

  baseline  the original recipe: cross-entropy + Dice, no augmentation
  improved  class-weighted cross-entropy + Dice (trees are 8 % of pixels),
            random flips and 90 degree rotations

Both keep the checkpoint with the best validation mean IoU. The test blocks
are scored once, at the end, each scene pixel counted once.

Usage:
  .venv311/Scripts/python.exe scripts/train_spatial.py --recipe improved --epochs 30 --threads 6
  .venv311/Scripts/python.exe scripts/train_spatial.py --split-only
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.ai_engine.evaluation import metrics_from_confusion  # noqa: E402
from src.models.segformer import CanopySegFormer  # noqa: E402
from src.training.losses import DiceLoss  # noqa: E402

DATASET = ROOT / "dataset"
OUT = ROOT / "outputs" / "training"
TILE = 256
BLOCK = 1024
CLASSES = ["bare", "tree", "built-up", "cropland"]
TEST_SHARE, VAL_SHARE = 0.20, 0.15
SEEDS = range(200)


# ---------------------------------------------------------------- split

def tile_paths() -> dict[int, tuple[Path, Path]]:
    out = {}
    for part in ("train", "val"):
        for img in (DATASET / part / "images").glob("*.tif"):
            digits = re.sub(r"\D", "", img.stem)
            mask = DATASET / part / "masks" / img.name
            if digits and mask.exists():
                out[int(digits)] = (img, mask)
    return out


def blocks_of(row: int, col: int) -> set[tuple[int, int]]:
    return {(r, c) for r in range(row // BLOCK, (row + TILE - 1) // BLOCK + 1)
            for c in range(col // BLOCK, (col + TILE - 1) // BLOCK + 1)}


def class_shares(meta: pd.DataFrame, paths: dict) -> pd.DataFrame:
    """Per-tile pixel count of each class (cached in dataset/tile_class_counts.csv)."""
    cache = DATASET / "tile_class_counts.csv"
    if cache.exists():
        return pd.read_csv(cache)
    rows = []
    for tid in meta.tile_id:
        with rasterio.open(paths[tid][1]) as src:
            m = src.read(1)
        counts = np.bincount(m[(m >= 0) & (m < 4)].ravel(), minlength=4)[:4]
        rows.append({"tile_id": tid, **{c: int(n) for c, n in zip(CLASSES, counts)}})
    df = pd.DataFrame(rows)
    df.to_csv(cache, index=False)
    return df


def assign(meta: pd.DataFrame, seed: int) -> dict[tuple[int, int], str]:
    """Shuffle the blocks that hold tiles; fill test, then validation, by tile count."""
    home = meta.apply(lambda t: (t.row // BLOCK, t.col // BLOCK), axis=1)
    per_block = home.value_counts()
    blocks = sorted(per_block.index)
    random.Random(seed).shuffle(blocks)
    total, split, filled = len(meta), {}, {"test": 0, "val": 0}
    for b in blocks:
        if filled["test"] < TEST_SHARE * total:
            split[b] = "test"
        elif filled["val"] < VAL_SHARE * total:
            split[b] = "val"
        else:
            split[b] = "train"
        if split[b] != "train":
            filled[split[b]] += per_block[b]
    return split


def tile_split(meta: pd.DataFrame, blocks: dict) -> pd.Series:
    """train / val / test for tiles wholly inside one split's blocks, else None (dropped)."""
    def one(t):
        kinds = {blocks.get(b, "train") for b in blocks_of(t.row, t.col)}
        return kinds.pop() if len(kinds) == 1 else None
    return meta.apply(one, axis=1)


def choose_split(meta: pd.DataFrame, counts: pd.DataFrame):
    """Seed whose test and validation class mix is closest to the whole scene's."""
    c = meta.merge(counts, on="tile_id")
    city = c[CLASSES].sum() / c[CLASSES].sum().sum()
    best = None
    for seed in SEEDS:
        blocks = assign(meta, seed)
        split = tile_split(meta, blocks)
        c["split"] = split.values
        error = 0.0
        for part, share in (("test", TEST_SHARE), ("val", VAL_SHARE)):
            sub = c[c.split == part]
            if sub.empty:
                error = float("inf")
                break
            mix = sub[CLASSES].sum() / sub[CLASSES].sum().sum()
            error += float((mix - city).abs().sum()) + abs(len(sub) / len(c) - share)
        if best is None or error < best[0]:
            best = (error, seed, blocks, split)
    return best


def describe(meta, counts, split) -> dict:
    c = meta.merge(counts, on="tile_id")
    c["split"] = split.values
    out = {}
    for part in ("train", "val", "test"):
        sub = c[c.split == part]
        mix = sub[CLASSES].sum() / max(sub[CLASSES].sum().sum(), 1)
        out[part] = {"tiles": int(len(sub)), "class_share": {k: round(float(v), 3) for k, v in mix.items()}}
    out["dropped_tiles"] = int(split.isna().sum())
    return out


# ---------------------------------------------------------------- data

class Tiles(Dataset):
    def __init__(self, items, augment=False):
        self.items, self.augment = items, augment

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        img_path, mask_path = self.items[i]
        with rasterio.open(img_path) as src:
            image = src.read().astype(np.float32) / 10000.0     # same scaling as the backend tiler
        with rasterio.open(mask_path) as src:
            mask = src.read(1).astype(np.int64)
        if self.augment:
            k = random.randint(0, 3)
            image, mask = np.rot90(image, k, axes=(1, 2)), np.rot90(mask, k)
            if random.random() < 0.5:
                image, mask = image[:, :, ::-1], mask[:, ::-1]
        return torch.from_numpy(image.copy()), torch.from_numpy(mask.copy())


class WeightedLoss(nn.Module):
    def __init__(self, weights=None):
        super().__init__()
        self.ce = nn.CrossEntropyLoss(weight=weights)
        self.dice = DiceLoss()

    def forward(self, logits, target):
        return self.ce(logits, target) + self.dice(logits, target)


def class_weights(counts: pd.DataFrame, ids) -> torch.Tensor:
    """1/sqrt(class share), scaled to mean 1: trees get about twice the weight of built-up."""
    total = counts[counts.tile_id.isin(ids)][CLASSES].sum().to_numpy(dtype=float)
    w = 1 / np.sqrt(total / total.sum())
    return torch.tensor(w / w.mean(), dtype=torch.float32)


# ---------------------------------------------------------------- train / score

def predict(model, image):
    logits = model(image)
    return F.interpolate(logits, size=image.shape[-2:], mode="bilinear", align_corners=False)


@torch.no_grad()
def confusion(model, items, meta_rows=None, shape=None):
    """4x4 confusion. With meta_rows/shape, each scene pixel is counted once."""
    model.eval()
    conf = np.zeros((4, 4), dtype=np.int64)
    seen = np.zeros(shape, dtype=bool) if shape else None
    for i, (img_path, mask_path) in enumerate(items):
        with rasterio.open(img_path) as src:
            image = torch.from_numpy(src.read().astype(np.float32) / 10000.0).unsqueeze(0)
        with rasterio.open(mask_path) as src:
            target = src.read(1).astype(np.int64)
        pred = predict(model, image).argmax(1).numpy()[0]
        valid = (target >= 0) & (target < 4)
        if seen is not None:
            r, c = meta_rows[i]
            window = seen[r:r + TILE, c:c + TILE]
            valid &= ~window
            window[:] = True
        np.add.at(conf, (target[valid], pred[valid]), 1)
    return conf


def summary(conf) -> dict:
    m = metrics_from_confusion(conf)
    return {"pixel_accuracy": round(m["pixel_accuracy"], 4), "macro_f1": round(m["macro_f1"], 4),
            "mean_iou": round(m["mean_iou"], 4),
            "per_class_iou": {CLASSES[r["class_id"]]: round(r["iou"], 4) for r in m["per_class"]},
            "per_class_f1": {CLASSES[r["class_id"]]: round(r["f1"], 4) for r in m["per_class"]},
            "pixels": int(conf.sum())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recipe", choices=["baseline", "improved"], default="improved")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--split-only", action="store_true")
    ap.add_argument("--score-checkpoint", help="only score this checkpoint on the test blocks")
    args = ap.parse_args()
    if args.threads:
        torch.set_num_threads(args.threads)
    OUT.mkdir(parents=True, exist_ok=True)

    meta = pd.read_csv(DATASET / "tile_metadata.csv")
    paths = tile_paths()
    meta = meta[meta.tile_id.isin(paths)].reset_index(drop=True)
    counts = class_shares(meta, paths)
    error, seed, blocks, split = choose_split(meta, counts)
    info = {"block_px": BLOCK, "block_km": BLOCK * 10 / 1000, "seed": seed, "mix_error": round(error, 4),
            "blocks": {f"{r},{c}": s for (r, c), s in sorted(blocks.items())},
            **describe(meta, counts, split)}
    (OUT / "spatial_split.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in info.items() if k != "blocks"}, indent=2), flush=True)
    if args.split_only:
        return

    ids = {part: meta.tile_id[split == part].tolist() for part in ("train", "val", "test")}
    items = {part: [paths[t] for t in ids[part]] for part in ids}
    test_rows = [tuple(meta.loc[meta.tile_id == t, ["row", "col"]].iloc[0]) for t in ids["test"]]
    shape = (int(meta.row.max()) + TILE, int(meta.col.max()) + TILE)

    if args.score_checkpoint:
        model = CanopySegFormer(num_classes=4)
        model.load_state_dict(torch.load(args.score_checkpoint, map_location="cpu", weights_only=True))
        result = summary(confusion(model, items["test"], test_rows, shape))
        name = Path(args.score_checkpoint).stem
        (OUT / f"test_{name}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2))
        return

    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    improved = args.recipe == "improved"
    weights = class_weights(counts, ids["train"]) if improved else None
    loader = DataLoader(Tiles(items["train"], augment=improved), batch_size=args.batch, shuffle=True, num_workers=0)
    model = CanopySegFormer(num_classes=4)
    loss_fn = WeightedLoss(weights)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)
    ckpt = ROOT / "checkpoints" / f"spatial_{args.recipe}.pth"
    history, best = [], -1.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, total = time.time(), 0.0
        for image, mask in loader:
            opt.zero_grad()
            loss = loss_fn(predict(model, image), mask)
            loss.backward()
            opt.step()
            total += loss.item()
        sched.step()
        val = summary(confusion(model, items["val"]))
        history.append({"epoch": epoch, "train_loss": round(total / len(loader), 4), "val": val,
                        "seconds": round(time.time() - t0)})
        if val["mean_iou"] > best:
            best = val["mean_iou"]
            torch.save(model.state_dict(), ckpt)
        print(f"[{args.recipe}] epoch {epoch}/{args.epochs} loss {total / len(loader):.4f} "
              f"val mIoU {val['mean_iou']:.4f} tree IoU {val['per_class_iou']['tree']:.4f} "
              f"({time.time() - t0:.0f}s){' *' if val['mean_iou'] == best else ''}", flush=True)
        (OUT / f"history_{args.recipe}.json").write_text(json.dumps(history, indent=2), encoding="utf-8")

    model.load_state_dict(torch.load(ckpt, map_location="cpu", weights_only=True))
    best_epoch = max(history, key=lambda h: h["val"]["mean_iou"])
    result = {"recipe": args.recipe, "epochs": args.epochs, "best_epoch": best_epoch["epoch"],
              "class_weights": None if weights is None else [round(float(w), 3) for w in weights],
              "validation": best_epoch["val"],
              "test": summary(confusion(model, items["test"], test_rows, shape)),
              "checkpoint": str(ckpt.relative_to(ROOT))}
    (OUT / f"result_{args.recipe}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["test"], indent=2))


if __name__ == "__main__":
    main()
