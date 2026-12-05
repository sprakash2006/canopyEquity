"""Write outputs/model_evaluation.json from the spatial-split training results.

Reads outputs/training/result_<recipe>.json (from train_spatial.py) and, when
present, test_best_model.random_split.json (the deployed checkpoint scored on
the same test blocks with --score-checkpoint).

--recipe names the recipe whose spatial test score is the headline: the
recipe the deployed checkpoint was trained with. The other recipe is shown
for comparison.

Usage: .venv311/Scripts/python.exe scripts/write_model_evaluation.py --recipe baseline
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRAIN = ROOT / "outputs" / "training"
CLASSES = ["bare", "tree", "built-up", "cropland"]


def load(name):
    path = TRAIN / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recipe", default="baseline", choices=["improved", "baseline"])
    args = ap.parse_args()

    split = load("spatial_split.json")
    deployed = load(f"result_{args.recipe}.json")
    other = load(f"result_{'baseline' if args.recipe == 'improved' else 'improved'}.json")
    previous = load("test_best_model.random_split.json")
    if not (split and deployed):
        raise SystemExit("Run scripts/train_spatial.py first.")

    recipe = ("class-weighted cross-entropy + Dice, flips and rotations" if args.recipe == "improved"
              else "cross-entropy + Dice, no augmentation")
    result = {
        "model": f"SegFormer-B0, 13 Sentinel-2 bands, 4 classes ({recipe})",
        "classes": CLASSES,
        "split": {"method": "spatial blocks", "block_km": split["block_km"],
                  "train_tiles": split["train"]["tiles"], "val_tiles": split["val"]["tiles"],
                  "test_tiles": split["test"]["tiles"], "dropped_tiles": split["dropped_tiles"]},
        "test": deployed["test"],
        "validation": deployed["validation"],
        "best_epoch": deployed["best_epoch"],
        "epochs": deployed["epochs"],
        "class_weights": deployed.get("class_weights"),
    }
    if other:
        key = "baseline_test" if args.recipe == "improved" else "improved_test"
        result[key] = other["test"]
    if previous:
        result["random_split_model_on_test"] = previous
    result["caveats"] = [
        "Test blocks were never used for training or for choosing the checkpoint.",
        "All blocks come from one Delhi scene and one season, so a new city or year can score lower.",
        "Labels are ESA WorldCover classes, which carry their own errors, so the score measures "
        "agreement with WorldCover rather than with ground survey.",
    ]
    if previous:
        result["caveats"].append("The previous model was trained on a random split that included most test-block "
                                 "pixels, so its column is not a fair test.")
    out = ROOT / "outputs" / "model_evaluation.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("split", "test")}, indent=2))


if __name__ == "__main__":
    main()
