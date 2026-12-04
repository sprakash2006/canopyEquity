"""Tie runtime auxiliary layers to the satellite image they were built from.

/fetch-city-imagery writes uploads/latest.tif plus derived layers (NDVI, LST,
rainfall, vulnerability, WorldCover). A later manual /upload replaces
latest.tif but used to leave those layers behind, so the impact engine scored
the new image with another city's data.

The fetcher now records the SHA-256 of latest.tif in a manifest next to the
layers. The impact loader uses a runtime layer only when the manifest matches
the current latest.tif; otherwise it falls back to the baseline data.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

SENTINEL_FILENAME = "latest.tif"
MANIFEST_FILENAME = "runtime_layers.json"
WARDS_FILENAME = "wards.geojson"  # the fetched city's wards (#30)
RUNTIME_LAYERS = ("ndvi.tif", "lst.tif", "rainfall.tif", "vulnerability.tif", "worldcover.tif", WARDS_FILENAME)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(upload_dir: Path, scene: dict | None = None) -> dict:
    """Record which runtime layers belong to the current latest.tif."""
    upload_dir = Path(upload_dir)
    manifest = {
        "sentinel_sha256": file_sha256(upload_dir / SENTINEL_FILENAME),
        "layers": [name for name in RUNTIME_LAYERS if (upload_dir / name).exists()],
        "scene": scene or {},
    }
    (upload_dir / MANIFEST_FILENAME).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def clear_runtime_layers(upload_dir: Path) -> list[str]:
    """Delete runtime layers and the manifest. Returns the names removed."""
    upload_dir = Path(upload_dir)
    removed = []
    for name in (*RUNTIME_LAYERS, MANIFEST_FILENAME):
        path = upload_dir / name
        if path.exists():
            path.unlink()
            removed.append(name)
    return removed


def runtime_scene(upload_dir: Path) -> dict:
    """Scene details from the manifest, only if it matches latest.tif."""
    upload_dir = Path(upload_dir)
    if not valid_runtime_layers(upload_dir):
        return {}
    try:
        manifest = json.loads((upload_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return manifest.get("scene") or {}


def valid_runtime_layers(upload_dir: Path) -> set[str]:
    """Runtime layers that were built from the current latest.tif.

    Returns an empty set when there is no manifest, the manifest is
    unreadable, or it was written for a different latest.tif.
    """
    upload_dir = Path(upload_dir)
    sentinel = upload_dir / SENTINEL_FILENAME
    manifest_path = upload_dir / MANIFEST_FILENAME
    if not sentinel.exists() or not manifest_path.exists():
        return set()
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if manifest.get("sentinel_sha256") != file_sha256(sentinel):
        return set()
    return {name for name in manifest.get("layers", []) if (upload_dir / name).exists()}
