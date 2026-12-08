"""Fig. 4: row-normalised confusion matrix of the spatial baseline on the unseen test blocks.

Input: spatial_test_confusion.json (written by spatial_test_confusion.py:
  python paper/figures/src/spatial_test_confusion.py spatial_baseline.pth,best_model.random_split.pth paper/figures/src/spatial_test_confusion.json)
"""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
conf = np.array(json.loads((HERE / "spatial_test_confusion.json").read_text())["spatial_baseline.pth"]["confusion"])
names = ["Bare / Other", "Tree Canopy", "Built-up", "Cropland"]
share = conf / conf.sum(1, keepdims=True) * 100

plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"], "font.size": 13})
fig, ax = plt.subplots(figsize=(6.4, 5.1), dpi=150)
im = ax.imshow(share, cmap="viridis", vmin=0, vmax=100)
for i in range(4):
    for j in range(4):
        diag = i == j
        ax.text(j, i, f"{share[i, j]:.1f}%\n({conf[i, j] / 1e6:.2f}M)", ha="center", va="center",
                color="black" if share[i, j] > 60 else "white", fontsize=11.5,
                fontweight="bold" if diag else "normal")
ax.set_xticks(range(4), names, rotation=25, ha="right")
ax.set_yticks(range(4), names)
ax.set_xlabel("Predicted Class")
ax.set_ylabel("Reference Class (ESA WorldCover)")
ax.set_title(f"Spatial Test Blocks, Deduplicated ({conf.sum() / 1e6:.2f}M px)")
cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
cb.set_label("Row Share (%)")
fig.tight_layout()
fig.savefig(HERE.parent / "fig4_confusion_spatial.png", dpi=300)
print("saved")
