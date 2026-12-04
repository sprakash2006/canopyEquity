"""
==========================================================
CanopyAI
Ward Engine
==========================================================
"""

from backend.ward_engine.loader import WardLoader
from backend.ward_engine.zonal_stats import ZonalStatistics
from backend.ward_engine.ranking import WardRanking
from backend.ward_engine.exporter import WardExporter


# Warn when this share of wards has no pixels in the image.
MAX_EMPTY_WARD_SHARE = 0.2


def coverage_warnings(ward_stats, source):
    """Wards outside the image get no score (issue #30)."""
    counts = ward_stats["Pixel_Count"].fillna(0)
    empty = int((counts <= 0).sum())
    total = len(counts)
    if total == 0 or empty / total <= MAX_EMPTY_WARD_SHARE:
        return []
    where = ("Delhi's baseline wards were used, so the image is probably not Delhi"
             if source == "baseline" else "check that the ward file matches the imagery")
    return [f"wards: {empty} of {total} wards have no pixels in the image; {where}."]


def run():

    # ==========================================================
    # HEADER
    # ==========================================================

    print("=" * 70)
    print("CANOPY AI - WARD ENGINE")
    print("=" * 70)

    # ==========================================================
    # LOAD DATA
    # ==========================================================

    loader = WardLoader()

    datasets = loader.load_all()

    # ==========================================================
    # ZONAL STATISTICS
    # ==========================================================

    zonal = ZonalStatistics(

        datasets["wards"],

        datasets["impact"]

    )

    ward_stats = zonal.compute()

    warnings = coverage_warnings(ward_stats, loader.source)

    zonal.summary()

    # ==========================================================
    # WARD RANKING
    # ==========================================================

    ranking = WardRanking(

        ward_stats

    )

    ward_stats = ranking.compute()

    ranking.summary()

    from backend import score_scales
    score_scales.add("ward_composite", ranking.scales)

    # ==========================================================
    # EXPORT RESULTS
    # ==========================================================

    exporter = WardExporter(

        ward_stats

    )

    exporter.export_all()

    # ==========================================================
    # PIPELINE STATUS
    # ==========================================================

    print()

    print("=" * 70)

    print("WARD ENGINE STATUS")

    print("=" * 70)

    print("✔ Load Ward Boundaries")
    print("✔ Load Impact Raster")
    print("✔ CRS Reprojection")
    print("✔ Zonal Statistics")
    print("✔ Ward Ranking")
    print("✔ Export CSV")
    print("✔ Export GeoJSON")
    print("✔ Export Dashboard JSON")
    print("✔ Export Summary Report")

    print()

    print("=" * 70)

    print("WARD ENGINE COMPLETED SUCCESSFULLY")

    print("=" * 70)

    return {

        "status": "success",

        "ward_source": loader.source,

        "wards": int(len(ward_stats)),

        "warnings": warnings,

        "outputs": {

            "ward_rankings_csv": "outputs/ward_rankings.csv",

            "ward_rankings_geojson": "outputs/ward_rankings.geojson",

            "dashboard": "outputs/dashboard_data.json",

            "summary": "outputs/summary_report.json",

            "top25": "outputs/top25_wards.csv"

        }

    }


if __name__ == "__main__":
    run()