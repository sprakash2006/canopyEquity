"""The map heatmap, its legend and the Impact pages share one palette ramp."""

import re
from pathlib import Path

import numpy as np

from backend.impact_engine.web_export import COLOR_STOPS, LANDCOVER_TINT, WebTileExporter

ROOT = Path(__file__).resolve().parents[1]
RAMP_JS = ROOT / "frontend/src/components/Charts/impactRamp.jsx"
LEGEND = ROOT / "frontend/src/components/GISMap/Legend.jsx"

PALETTE = {(252, 241, 208), (154, 122, 38), (122, 34, 48), (34, 57, 111), (56, 58, 63), (169, 178, 199)}
# Priority ramp: green (low need) -> yellow -> red (plant first).
PRIORITY_RAMP = [(26, 152, 80), (145, 207, 96), (242, 201, 76), (252, 141, 89), (215, 48, 39)]


def _js_stops():
    text = RAMP_JS.read_text(encoding="utf-8")
    block = text[text.index("const STOPS"):text.index("];", text.index("const STOPS"))]
    return [(float(p) * 100, tuple(int(c) for c in rgb.split(",")))
            for p, rgb in re.findall(r"\[([\d.]+),\s*\[([\d,\s]+)\]\]", block)]


def test_backend_ramp_matches_the_frontend_ramp():
    assert [(float(p), c) for p, c in COLOR_STOPS] == _js_stops()


def test_ramp_runs_green_to_red_and_land_cover_uses_the_palette():
    assert [c for _, c in COLOR_STOPS] == PRIORITY_RAMP
    assert set(LANDCOVER_TINT.values()) <= PALETTE


def test_legend_draws_from_the_shared_ramp():
    text = LEGEND.read_text(encoding="utf-8")
    assert "rampColor" in text and not re.search(r"#[0-9a-fA-F]{6}\"\s*,\s*\"#", text.split("LAND_COVER")[0])


def test_colorize_low_is_green_high_is_red_zero_is_land_cover():
    exporter = WebTileExporter.__new__(WebTileExporter)
    score = np.array([[1.0, 50.0, 100.0, 0.0, np.nan]], dtype=np.float32)
    land = np.array([[0, 0, 0, 1, 0]], dtype=np.uint8)
    rgba = exporter._colorize(score, land)
    assert tuple(rgba[0, 2, :3]) == (215, 48, 39)    # red
    assert tuple(rgba[0, 1, :3]) == (242, 201, 76)   # yellow
    r, g, b = rgba[0, 0, :3]
    assert g > r and g > b                          # green
    assert tuple(rgba[0, 3, :3]) == (34, 57, 111)   # existing tree -> navy
    assert rgba[0, 4, 3] == 0                       # NaN transparent
