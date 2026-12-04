"""Issue #14: placeholder layers are neutral and reported, not silent zeros."""

import json

import numpy as np

from backend.api import pipeline_state
from backend.imagery_fetcher.aux_fetcher import placeholder_warnings
from backend.impact_engine import data_quality
from backend.impact_engine.normalize import Normalizer
from backend.impact_engine.plantability import PlantabilityEngine


def _rasters(**overrides):
    rng = np.random.default_rng(5)
    rasters = {name: rng.random((50, 50)).astype(np.float32) for name in ("ndvi", "lst", "rainfall", "vulnerability")}
    rasters["landcover"] = np.zeros((50, 50))
    rasters.update(overrides)
    return rasters


def test_constant_layer_normalises_to_neutral_not_zero():
    constant = np.full((50, 50), 0.5, np.float32)
    constant[0, 0] = np.nan
    normalizer = Normalizer()
    out = normalizer.normalize(_rasters(rainfall=constant))

    assert np.isnan(out["rainfall"][0, 0])
    assert np.all(out["rainfall"][1:, 1:] == 0.5)
    assert normalizer.ranges["rainfall"]["constant"] is True
    assert normalizer.ranges["lst"]["constant"] is False
    assert normalizer.ranges["rainfall"]["coverage"] < 1.0


def test_varying_layer_is_unchanged():
    lst = np.linspace(20, 45, 2500, dtype=np.float32).reshape(50, 50)
    out = Normalizer().normalize(_rasters(lst=lst))
    p2, p98 = np.percentile(lst, [2, 98])
    expected = np.clip((np.clip(lst, p2, p98) - p2) / (p98 - p2 + 1e-8), 0, 1)
    np.testing.assert_allclose(out["lst"], expected, atol=1e-6)


def test_constant_rainfall_gives_neutral_water_score():
    score = PlantabilityEngine.water_score(np.full((10, 10), 0.5, np.float32))
    assert np.all(score == 0.5)
    varying = PlantabilityEngine.water_score(np.arange(100, dtype=np.float32).reshape(10, 10))
    assert varying.min() == 0 and varying.max() > 0.99


def test_assess_flags_placeholders_constant_and_low_coverage():
    ranges = {
        "ndvi": {"constant": False, "coverage": 1.0},
        "lst": {"constant": True, "coverage": 1.0},
        "rainfall": {"constant": True, "coverage": 1.0},
        "vulnerability": {"constant": False, "coverage": 0.1},
    }
    sources = {"ndvi": "runtime", "lst": "runtime", "rainfall": "runtime", "vulnerability": "runtime"}
    quality = data_quality.assess(sources, ranges, ["rainfall"], runtime_used=True)

    text = " ".join(quality["warnings"])
    assert quality["ok"] is False
    assert quality["layers"]["rainfall"]["placeholder"] is True
    assert "rainfall: no real data" in text
    assert "lst: the layer is constant" in text
    assert "vulnerability: only 10%" in text
    assert "Delhi baseline" not in text


def test_assess_warns_when_baseline_used_for_an_upload():
    ranges = {n: {"constant": False, "coverage": 1.0} for n in data_quality.SCORED_LAYERS}
    sources = {n: "baseline" for n in data_quality.SCORED_LAYERS}
    quality = data_quality.assess(sources, ranges, None, runtime_used=False)
    assert any("Delhi baseline" in w for w in quality["warnings"])


def test_clean_run_has_no_warnings():
    ranges = {n: {"constant": False, "coverage": 1.0} for n in data_quality.SCORED_LAYERS}
    sources = {n: "runtime" for n in data_quality.SCORED_LAYERS}
    assert data_quality.assess(sources, ranges, [], runtime_used=True) == {
        "layers": {n: {"source": "runtime", "placeholder": False, "constant": False, "coverage": 1.0}
                   for n in data_quality.SCORED_LAYERS},
        "warnings": [], "ok": True}


def test_aux_placeholder_warnings_name_the_layer():
    results = {
        "ndvi": {"status": "derived", "source": "Sentinel-2", "detail": ""},
        "rainfall": {"status": "placeholder", "source": "constant 0.5", "detail": "No rainfall source"},
    }
    warnings = placeholder_warnings(results)
    assert len(warnings) == 1 and "rainfall" in warnings[0]


def test_pipeline_warnings_reset_each_run_and_keep_step_statuses():
    pipeline_state.reset_pipeline()
    pipeline_state.add_pipeline_warnings(["rainfall: placeholder"])
    pipeline_state.update_pipeline("impact_engine", "completed")
    state = pipeline_state.get_pipeline()
    assert state["warnings"] == ["rainfall: placeholder"]
    assert state["impact_engine"]["status"] == "completed"

    pipeline_state.reset_pipeline()
    assert pipeline_state.get_pipeline()["warnings"] == []


def test_run_warnings_are_archived_in_metadata(tmp_path):
    from backend.api.services import AIService
    service = AIService.__new__(AIService)
    service.runs_dir, service.outputs = tmp_path / "runs", tmp_path / "out"
    service.outputs.mkdir()
    service.active_run_id = "run_x"
    (service.runs_dir / "run_x").mkdir(parents=True)
    service.run_warnings = ["rainfall: placeholder"]

    service._archive_active_run("completed")

    metadata = json.loads((service.runs_dir / "run_x" / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["warnings"] == ["rainfall: placeholder"]
