"""Evaluate a checkpoint with paired GeoTIFF images and masks."""
import argparse
from pathlib import Path

import numpy as np
import rasterio
import torch
import torch.nn.functional as F

from backend.ai_engine.evaluation import export_metrics
from src.models.segformer import CanopySegFormer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", required=True)
    parser.add_argument("--masks", required=True)
    parser.add_argument("--checkpoint", default="checkpoints/best_model.pth")
    parser.add_argument("--output", default="outputs/evaluation")
    args = parser.parse_args()
    images, masks = Path(args.images), Path(args.masks)
    mask_by_name = {path.stem: path for path in masks.glob("*.tif")}
    pairs = [(path, mask_by_name[path.stem]) for path in images.glob("*.tif") if path.stem in mask_by_name]
    if not pairs:
        print("Ground truth masks unavailable; quantitative evaluation skipped.")
        return
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = CanopySegFormer(num_classes=4).to(device)
    model.load_state_dict(torch.load(args.checkpoint, map_location=device, weights_only=True), strict=True)
    model.eval(); confusion = np.zeros((4, 4), dtype=np.int64)
    with torch.no_grad():
        for image_path, mask_path in pairs:
            with rasterio.open(image_path) as src: image = src.read().astype("float32") / 10000.0
            with rasterio.open(mask_path) as src: target = src.read(1).astype("int64")
            logits = model(torch.from_numpy(image).unsqueeze(0).to(device))
            prediction = F.interpolate(logits, size=target.shape, mode="bilinear", align_corners=False).argmax(1).cpu().numpy()[0]
            valid = (target >= 0) & (target < 4)
            np.add.at(confusion, (target[valid], prediction[valid]), 1)
    metrics = export_metrics(confusion, Path(args.output))
    print(f"Evaluated {len(pairs)} paired tiles. mIoU: {metrics['mean_iou']:.4f}")

if __name__ == "__main__": main()
