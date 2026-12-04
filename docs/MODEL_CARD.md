# CanopyAI Segmentation Model Card

## Verified implementation facts

- Architecture: `CanopySegFormer`, wrapping Hugging Face `SegformerForSemanticSegmentation`.
- Backbone source: `nvidia/mit-b0` loaded by `src/models/segformer.py`.
- Input channels: 13.
- Output classes: 4.
- Training/inference tile size: 256 × 256 pixels.
- Input normalization: input values are divided by `10000.0` in both the dataset and inference tiler.
- Checkpoint: `checkpoints/best_model.pth`.
- Training loss: unweighted cross entropy plus Dice loss.
- Optimizer: AdamW, learning rate `1e-4`, weight decay `1e-4`.
- Scheduler: cosine annealing.
- Configured batch size / epochs / seed: 2 / 50 / 42.

## Not available in the current repository

- Verified class-label semantics and label-generation specification.
- Dataset provenance, licensing, imagery acquisition dates, and geographic split manifest.
- Data augmentation configuration.
- Independent test-set definition and spatial/city/temporal holdout evidence.
- Scientifically validated uncertainty calibration.

## Evaluation statement

`outputs/evaluation_report.txt` contains historic reported metrics. They must
not be treated as an independently reproducible benchmark until the images,
masks, split manifest, and evaluation command are supplied together.
