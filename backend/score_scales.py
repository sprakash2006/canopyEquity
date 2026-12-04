"""Record how each run's scores were scaled (issue #13).

CanopyAI scores are relative: input layers, the impact score and the ward
composite are each stretched to the range found in *this* run. That is right
for ranking places within one city, but the same number means different
things in two runs or two cities.

Every run therefore writes outputs/score_scales.json with the ranges it used,
in the inputs' own units where possible, so results can be reproduced and
compared by looking at what each 0 and 100 corresponded to. The file is
archived with the run (outputs/runs/<run_id>/score_scales.json).
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

from backend.settings import OUTPUT_DIR

FILENAME = "score_scales.json"

NOTE = (
    "All CanopyAI scores are relative to this run: each input layer, the impact "
    "score and the ward composite are stretched to the range found in this run's "
    "area. Use them to rank places within this run. Do not compare raw score "
    "values across runs or cities without checking the ranges below."
)


def _clean(value):
    """JSON-safe numbers: NaN/inf become None, numpy scalars become floats."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def start(output_dir: Path = OUTPUT_DIR) -> Path:
    """Begin a fresh record for a new run (called by the impact engine)."""
    path = Path(output_dir) / FILENAME
    record = {
        "scale": "relative_to_this_run",
        "note": NOTE,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return path


def add(section: str, data: dict, output_dir: Path = OUTPUT_DIR) -> Path:
    """Add or replace one section, keeping the others."""
    path = Path(output_dir) / FILENAME
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        start(output_dir)
        record = json.loads(path.read_text(encoding="utf-8"))
    record[section] = _clean(data)
    path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return path
