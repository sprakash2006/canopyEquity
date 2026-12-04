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

    from backend.settings import OUTPUT_DIR
    from backend.ward_engine.zonal_stats import add_factor_means, add_ward_climate
    ward_stats = add_factor_means(ward_stats, OUTPUT_DIR)
    ward_stats = add_ward_climate(ward_stats, OUTPUT_DIR)

    # Plantable space minus OpenStreetMap roads (#10) and land use that
    # cannot take trees (#6); street verges for street trees (#5).
    from backend.settings import OSM_ROADS
    from backend.ward_engine.zonal_stats import add_plantable_space
    roads = landuse = None
    space_warnings = []
    reference = OUTPUT_DIR / "plantable_land.tif"
    if OSM_ROADS and reference.exists():
        from backend.ward_engine.osm_landuse import landuse_mask
        from backend.ward_engine.osm_roads import road_mask
        roads, road_info = road_mask(reference)
        if roads is None:
            space_warnings.append("plantable space: OpenStreetMap roads could not be fetched "
                                  f"({road_info.get('error')}); roads were not removed and no street trees were planned.")
        else:
            print(f"Road pixels removed from plantable land: {int(roads.sum()):,} ({road_info['source']})")
        landuse, landuse_info = landuse_mask(reference)
        if landuse is None:
            space_warnings.append("plantable space: OpenStreetMap land use could not be fetched "
                                  f"({landuse_info.get('error')}); airports, railways and water were not removed.")
        else:
            print(f"Excluded land-use pixels: {int((landuse & 1).astype(bool).sum()):,}; "
                  f"public open land pixels: {int((landuse & 2).astype(bool).sum()):,} ({landuse_info['source']})")
    ward_stats = add_plantable_space(ward_stats, OUTPUT_DIR, roads, landuse)
    warnings = coverage_warnings(ward_stats, loader.source) + space_warnings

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

    # Fixed-range need score, comparable across runs and cities (#8).
    from backend.ward_engine import absolute_score
    ward_stats, absolute_scale = absolute_score.add(ward_stats)
    if absolute_scale:
        score_scales.add("absolute_need", absolute_scale)
        print(f"Absolute need score (fixed ranges): city mean {absolute_scale['city_mean']}")

    # How stable the top wards are under +-10 % weight shifts (#5).
    from backend.ward_engine import sensitivity
    stability = sensitivity.write(ward_stats, OUTPUT_DIR)
    if stability:
        print(f"Top-{stability['k']} kept under +-10% weight shifts: "
              f"min {stability['summary']['min_top_k_kept_pct']}%, "
              f"mean {stability['summary']['mean_top_k_kept_pct']}%")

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