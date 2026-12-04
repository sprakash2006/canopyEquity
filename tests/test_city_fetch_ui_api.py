"""Issue #23: the frontend's /fetch-city-imagery call (boundary optional)."""

import re
from pathlib import Path

import backend.imagery_fetcher.sentinel_fetcher as sentinel_fetcher
from backend.imagery_fetcher.vulnerability import REQUIRED_FIELDS
from backend.runtime_layers import write_manifest
from tests.test_fetch_limits import SMALL, WARDS, service  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]


def test_missing_boundary_defaults_to_the_wards(service, monkeypatch):  # noqa: F811
    seen = {}

    def good_fetch(boundary, save_path, **_kwargs):
        seen["boundary"] = boundary
        save_path.write_bytes(b"city")
        write_manifest(save_path.parent)
        return {"status": "success"}

    monkeypatch.setattr(sentinel_fetcher, "fetch", good_fetch)
    service.fetch_city_imagery(None, WARDS, max_cloud=30)
    assert seen["boundary"] is WARDS


def test_route_accepts_requests_without_boundary():
    from backend.api.routes import CityImageryRequest
    request = CityImageryRequest(wards=WARDS)
    assert request.boundary is None and request.max_cloud == 30


def test_frontend_ward_check_uses_the_backend_field_names():
    """cityInputs.js mirrors REQUIRED_FIELDS; keep them in step."""
    js = (ROOT / "frontend/src/pages/Upload/cityInputs.js").read_text(encoding="utf-8")
    js_groups = [set(re.findall(r'"([a-z_]+)"', group)) for group in re.findall(r"names: \[([^\]]*)\]", js)]
    assert sorted(map(sorted, js_groups)) == sorted(map(sorted, (set(v) for v in REQUIRED_FIELDS.values())))


def test_frontend_calls_the_endpoint_with_a_long_timeout():
    js = (ROOT / "frontend/src/services/api.js").read_text(encoding="utf-8")
    assert '"/fetch-city-imagery"' in js and "max_cloud: maxCloud" in js
    minutes = int(re.search(r"FETCH_CITY_TIMEOUT_MS = (\d+) \* 60 \* 1000", js).group(1))
    from backend.settings import FETCH_TIMEOUT_S
    assert minutes * 60 > FETCH_TIMEOUT_S
