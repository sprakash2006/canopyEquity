from __future__ import annotations

import json
from pathlib import Path

from backend.settings import PROJECT_ROOT


MODEL_METADATA_PATH = PROJECT_ROOT / "models" / "segformer" / "model_metadata.json"


def load_model_metadata() -> dict:
    """Return model identity metadata without claiming unavailable provenance."""
    with MODEL_METADATA_PATH.open(encoding="utf-8") as source:
        return json.load(source)
