"""Issue #17: every feature of a boundary FeatureCollection is used."""

import pytest
from shapely.geometry import shape

from backend.imagery_fetcher.limits import validate_fetch_request
from backend.imagery_fetcher.sentinel_fetcher import _extract_geometry
from tests.test_fetch_limits import LIMITS, WARDS, _square


def _fc(*geometries):
    return {"type": "FeatureCollection",
            "features": [{"type": "Feature", "geometry": g, "properties": {}} for g in geometries]}


def test_all_features_are_unioned():
    west, east = _square(77.20, 28.60, 0.01), _square(77.21, 28.60, 0.01)   # touching squares
    far = _square(77.50, 28.60, 0.01)                                        # separate zone

    merged = shape(_extract_geometry(_fc(west, east, far)))

    assert merged.area == pytest.approx(3 * 0.01 ** 2)
    assert merged.bounds == pytest.approx((77.20, 28.60, 77.51, 28.61))
    assert merged.geom_type == "MultiPolygon"   # west+east joined, far kept separate


def test_single_feature_and_bare_geometry_unchanged():
    square = _square(77.20, 28.60, 0.01)
    assert _extract_geometry(_fc(square)) == square
    assert _extract_geometry(square) == square


def test_area_limit_counts_every_feature():
    """Old code measured only feature 0: 40 small pieces passed a limit
    their union breaks."""
    pieces = [_square(77.0 + 0.1 * i, 28.0, 0.09) for i in range(40)]    # ~80 km² each, ~3,200 km² total
    with pytest.raises(ValueError, match="km² limit"):
        validate_fetch_request(_fc(*pieces), WARDS, **LIMITS)
    summary = validate_fetch_request(_fc(*pieces[:5]), WARDS, **LIMITS)
    assert summary["area_km2"] > 5 * 70


@pytest.mark.parametrize("geometry, message", [
    (None, "feature 1 has no geometry"),
    ({"type": "Point", "coordinates": [77.2, 28.6]}, "feature 1 must be a Polygon"),
    ({"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}, "feature 1 is invalid"),
])
def test_bad_extra_feature_is_named(geometry, message):
    with pytest.raises(ValueError, match=message):
        validate_fetch_request(_fc(_square(77.20, 28.60, 0.01), geometry), WARDS, **LIMITS)
