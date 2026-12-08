"""Leak-free test-block confusion matrix for a checkpoint; writes JSON to argv[2]."""
import sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT))
import torch, pandas as pd
import train_spatial as ts
torch.set_num_threads(8)
meta = pd.read_csv(ts.DATASET / "tile_metadata.csv")
paths = ts.tile_paths()
meta = meta[meta.tile_id.isin(paths)].reset_index(drop=True)
counts = ts.class_shares(meta, paths)
error, seed, blocks, split = ts.choose_split(meta, counts)
ids = meta.tile_id[split == "test"].tolist()
items = [paths[t] for t in ids]
rows = [tuple(meta.loc[meta.tile_id == t, ["row", "col"]].iloc[0]) for t in ids]
shape = (int(meta.row.max()) + ts.TILE, int(meta.col.max()) + ts.TILE)
out = {"seed": seed, "mix_error": round(error, 4)}
for ck in sys.argv[1].split(","):
    m = ts.CanopySegFormer(num_classes=4)
    m.load_state_dict(torch.load(ROOT / "checkpoints" / ck, map_location="cpu", weights_only=True))
    conf = ts.confusion(m, items, rows, shape)
    out[ck] = {"confusion": conf.tolist(), "summary": ts.summary(conf)}
    print(ck, out[ck]["summary"], flush=True)
Path(sys.argv[2]).write_text(json.dumps(out, indent=2))
