"""Impact score (v2) behaviour, as documented in docs/SCORING_METHODOLOGY.md:
"a spatially smoothed geometric combination of benefit and plantability,
displayed on a 0–100 scale".

    benefit_spatial = gaussian(benefit, sigma = 50 px ≈ 500 m at 10 m)
    impact = stretch_2..98%( sqrt(benefit_spatial * plantability) ) * 100
    impact = 0 where plantability == 0;  NaN where inputs are NaN

Issue #12: the old test also required a *plantable* pixel with zero own
benefit to score 0. That was the v1 rule. v2 deliberately lets plantable
pixels inherit need from their ~500 m neighbourhood ("a bare lot beside a
slum should score high"), so that assertion was removed and these tests
describe the intended behaviour instead.
"""

import numpy as np
import pytest

from backend.impact_engine.impact_score import ImpactScoreEngine

SIGMA = ImpactScoreEngine.NEIGHBOURHOOD_SIGMA_PX


def _score(benefit, plantability, ndvi=None):
    rasters = {"benefit": np.asarray(benefit, dtype=np.float32),
               "plantability": np.asarray(plantability, dtype=np.float32)}
    if ndvi is not None:
        rasters["ndvi"] = np.asarray(ndvi, dtype=np.float32)
    return ImpactScoreEngine().compute(rasters)["impact_score"]


def _hotspot_scene(size=400):
    """High need in a small block on the left; plantable everywhere."""
    benefit = np.zeros((size, size), dtype=np.float32)
    benefit[190:210, 0:20] = 1.0
    return benefit, np.ones_like(benefit)


def test_non_plantable_pixels_never_receive_impact():
    rng = np.random.default_rng(0)
    benefit = rng.random((200, 200), dtype=np.float32)
    plantability = rng.random((200, 200), dtype=np.float32)
    plantability[rng.random((200, 200)) < 0.3] = 0.0  # ~30 % built-up / water

    impact = _score(benefit, plantability)

    assert np.all(impact[plantability == 0] == 0.0)
    assert np.all(impact[plantability > 0] >= 0.0)


def test_original_v1_case_non_plantable_pixel_is_zero():
    # The first half of the original test, still required.
    impact = _score([[1.0, 0.0]], [[0.0, 1.0]])
    assert impact[0, 0] == 0.0


def test_plantable_pixel_inherits_need_from_its_neighbourhood():
    benefit, plantability = _hotspot_scene()
    impact = _score(benefit, plantability)

    near = impact[200, 40]    # ~200 m from the hotspot, own benefit 0
    far = impact[200, 380]    # ~3.6 km away (> 7 sigma), own benefit 0

    assert benefit[200, 40] == 0 and benefit[200, 380] == 0
    assert near > 50          # inherits need: the "bare lot beside a slum"
    assert far == pytest.approx(0.0, abs=1e-3)  # beyond the halo: both factors still required


def test_score_falls_with_distance_from_need():
    benefit, plantability = _hotspot_scene()
    impact = _score(benefit, plantability)
    profile = impact[200, 20:300:20]
    assert np.all(np.diff(profile) <= 1e-4), profile


def test_more_plantable_land_scores_higher_for_the_same_need():
    benefit = np.full((60, 60), 0.6, dtype=np.float32)
    plantability = np.tile(np.linspace(0.1, 1.0, 60, dtype=np.float32), (60, 1))
    impact = _score(benefit, plantability)
    row = impact[30]
    assert np.all(np.diff(row) >= -1e-4)
    assert row[-1] > row[0]


def test_output_is_on_a_0_to_100_scale():
    rng = np.random.default_rng(1)
    impact = _score(rng.random((150, 150)), rng.random((150, 150)))
    assert np.nanmin(impact) >= 0.0
    assert np.nanmax(impact) == pytest.approx(100.0)  # stretch reaches the top
    assert impact.dtype == np.float32


def test_missing_inputs_stay_missing_instead_of_scoring():
    benefit = np.full((50, 50), 0.5, dtype=np.float32)
    plantability = np.ones((50, 50), dtype=np.float32)
    ndvi = np.zeros((50, 50), dtype=np.float32)
    benefit[0, 0] = np.nan
    plantability[1, 1] = np.nan
    ndvi[2, 2] = np.nan

    impact = _score(benefit, plantability, ndvi)

    assert np.isnan(impact[0, 0]) and np.isnan(impact[1, 1]) and np.isnan(impact[2, 2])
    assert np.isfinite(impact[10, 10])


def test_halo_width_matches_the_documented_500_m():
    # 50 px at 10 m. Changing it changes every ranking; update the docs too.
    assert SIGMA == 50
