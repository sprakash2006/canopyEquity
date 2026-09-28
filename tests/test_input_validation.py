from backend.api.services import AIService


def test_non_geotiff_is_rejected(tmp_path):
    invalid = tmp_path / "invalid.tif"
    invalid.write_text("not a raster", encoding="utf-8")
    try:
        AIService._validate_raster(invalid)
    except ValueError as error:
        assert "readable GeoTIFF" in str(error)
    else:
        raise AssertionError("Invalid raster was accepted")
