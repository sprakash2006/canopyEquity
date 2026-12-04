"""Issue #28: the map ward panel gets trees, budget, carbon and cooling."""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from backend.recommendation_engine.exporter import RecommendationExporter

PANEL = Path(__file__).resolve().parents[1] / "frontend/src/components/WardInfoPanel/WardInfoPanel.jsx"


def _exporter(tmp_path, wards):
    exporter = RecommendationExporter.__new__(RecommendationExporter)
    exporter.wards = wards
    exporter.output_dir = tmp_path
    return exporter


def _map(tmp_path, names):
    geo = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"ward_name": n, "Rank": i + 1}, "geometry": None}
        for i, n in enumerate(names)]}
    (tmp_path / "ward_rankings_web.geojson").write_text(json.dumps(geo))


def test_recommendation_fields_are_joined_by_ward_name(tmp_path):
    _map(tmp_path, ["A", "B", "Not recommended"])
    wards = pd.DataFrame({"ward_name": ["B", "A"], "Recommended_Trees": [10, 20],
                          "Estimated_Budget": [2000.0, 4000.0], "Annual_CO2_Tons": [0.25, np.nan],
                          "Estimated_Cooling_C": [0.1, 0.2], "Water_Class": ["HIGH", "LOW"]})
    assert _exporter(tmp_path, wards).add_to_map_geojson() == 2
    props = [f["properties"] for f in json.loads((tmp_path / "ward_rankings_web.geojson").read_text())["features"]]
    assert props[0] == {"ward_name": "A", "Rank": 1, "Recommended_Trees": 20, "Estimated_Budget": 4000.0,
                        "Annual_CO2_Tons": None, "Estimated_Cooling_C": 0.2, "Water_Class": "LOW"}
    assert props[1]["Recommended_Trees"] == 10
    assert "Recommended_Trees" not in props[2]


def test_no_map_file_is_not_an_error(tmp_path):
    assert _exporter(tmp_path, pd.DataFrame({"ward_name": ["A"]})).add_to_map_geojson() == 0


def test_panel_reads_fields_the_exporter_writes():
    read = set(re.findall(r"ward\.([A-Za-z_0-9]+)", PANEL.read_text(encoding="utf-8")))
    for field in ("Recommended_Trees", "Estimated_Budget", "Annual_CO2_Tons", "Estimated_Cooling_C"):
        assert field in read and field in RecommendationExporter.MAP_FIELDS
