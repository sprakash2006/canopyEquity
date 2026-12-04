"""Central runtime settings for CanopyAI.

All paths are resolved from the repository root so that the API behaves the
same when it is started from an IDE, a service manager, or a container.
"""

from __future__ import annotations

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Read the project .env so CANOPY_* settings in it actually apply to the API
# (before this only the report generator loaded it). Real environment
# variables still win over .env values.
try:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env", override=False)
except ImportError:  # python-dotenv is in requirements; tolerate its absence
    pass
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
UPLOAD_DIR = PROJECT_ROOT / "uploads"
CHECKPOINT_PATH = PROJECT_ROOT / "checkpoints" / "best_model.pth"

MAX_UPLOAD_BYTES = int(os.getenv("CANOPY_MAX_UPLOAD_MB", "1024")) * 1024 * 1024
# Shared secret for /upload, /predict, /fetch-city-imagery, /report/generate.
# Unset = those endpoints accept localhost only (see backend/api/auth.py).
API_KEY = os.getenv("CANOPY_API_KEY", "").strip() or None

# /fetch-city-imagery limits. Delhi (250 wards, 1,393 km², ~320k vertices,
# 9 MB ward GeoJSON) fits comfortably. 2,000 km² at 10 m is ~20 M pixels,
# about 1 GB as a 13-band float32 stack in memory.
FETCH_MAX_AREA_KM2 = float(os.getenv("CANOPY_FETCH_MAX_AREA_KM2", "2000"))
FETCH_MAX_BODY_BYTES = int(float(os.getenv("CANOPY_FETCH_MAX_BODY_MB", "25")) * 1024 * 1024)
FETCH_MAX_WARDS = int(os.getenv("CANOPY_FETCH_MAX_WARDS", "2000"))
FETCH_MAX_VERTICES = int(os.getenv("CANOPY_FETCH_MAX_VERTICES", "1000000"))
FETCH_TIMEOUT_S = float(os.getenv("CANOPY_FETCH_TIMEOUT_S", "900"))
# Per-request network timeout for STAC searches and raster reads.
FETCH_HTTP_TIMEOUT_S = int(os.getenv("CANOPY_FETCH_HTTP_TIMEOUT_S", "60"))

# Scene quality for /fetch-city-imagery (issue #15).
# Share of the polygon the Sentinel-2 mosaic must cover, else the fetch fails.
FETCH_MIN_COVERAGE = float(os.getenv("CANOPY_FETCH_MIN_COVERAGE", "0.95"))
# Candidate Sentinel-2 dates whose in-polygon cloud (SCL) is checked.
FETCH_SCENE_CANDIDATES = int(os.getenv("CANOPY_FETCH_SCENE_CANDIDATES", "3"))
# Warn when more than this % of the polygon is cloud/shadow in the chosen scene.
FETCH_WARN_AOI_CLOUD_PCT = float(os.getenv("CANOPY_FETCH_WARN_AOI_CLOUD_PCT", "10"))
# Landsat LST: warn when the scene is further than this from the Sentinel date,
# or when less than this share of the polygon is cloud-free.
FETCH_WARN_LST_GAP_DAYS = int(os.getenv("CANOPY_FETCH_WARN_LST_GAP_DAYS", "30"))
FETCH_MIN_LST_CLEAR = float(os.getenv("CANOPY_FETCH_MIN_LST_CLEAR", "0.8"))

# PDF report generation limit. Kept below the frontend's 10-minute request
# timeout so the user gets a clear 504 rather than a dropped connection.
REPORT_TIMEOUT_S = float(os.getenv("CANOPY_REPORT_TIMEOUT_S", "300"))

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CANOPY_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]


def ensure_runtime_directories() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "reports").mkdir(parents=True, exist_ok=True)

# Use OpenStreetMap roads and land use for plantable space: remove roads,
# airports, railways and water; plan street trees along road verges. Both
# masks are fetched once per area from the Overpass API and cached in
# data/cache/; set to 0 to skip (no network).
OSM_ROADS = os.getenv("CANOPY_OSM_ROADS", "1").strip().lower() not in ("0", "false", "no")
