"""Ground-truth evaluation utilities for the 4-class segmentation model."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def metrics_from_confusion(confusion: np.ndarray) -> dict:
    total = int(confusion.sum())
    precision = np.divide(np.diag(confusion), confusion.sum(axis=0), out=np.zeros(4), where=confusion.sum(axis=0) != 0)
    recall = np.divide(np.diag(confusion), confusion.sum(axis=1), out=np.zeros(4), where=confusion.sum(axis=1) != 0)
    f1 = np.divide(2 * precision * recall, precision + recall, out=np.zeros(4), where=(precision + recall) != 0)
    iou = np.divide(np.diag(confusion), confusion.sum(axis=0) + confusion.sum(axis=1) - np.diag(confusion), out=np.zeros(4), where=(confusion.sum(axis=0) + confusion.sum(axis=1) - np.diag(confusion)) != 0)
    return {"pixel_accuracy": float(np.trace(confusion) / total) if total else 0.0,
            "macro_precision": float(precision.mean()), "macro_recall": float(recall.mean()),
            "macro_f1": float(f1.mean()), "mean_iou": float(iou.mean()),
            "per_class": [{"class_id": i, "precision": float(precision[i]), "recall": float(recall[i]), "f1": float(f1[i]), "iou": float(iou[i]), "pixels": int(confusion[i].sum())} for i in range(4)]}


def export_metrics(confusion: np.ndarray, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    metrics = metrics_from_confusion(confusion)
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    np.savetxt(output / "confusion_matrix.csv", confusion, delimiter=",", fmt="%d")
    rows = ["class_id,precision,recall,f1,iou,pixels"] + ["{class_id},{precision:.6f},{recall:.6f},{f1:.6f},{iou:.6f},{pixels}".format(**row) for row in metrics["per_class"]]
    (output / "per_class_metrics.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return metrics
