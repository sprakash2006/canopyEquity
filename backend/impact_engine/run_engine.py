"""
==========================================================
CanopyAI
Impact Engine Runner
==========================================================
"""

from pathlib import Path
from backend.settings import DATA_DIR as SETTINGS_DATA_DIR

from backend import score_scales
from backend.runtime_layers import runtime_scene
from backend.impact_engine.loader import RasterLoader
from backend.impact_engine import data_quality
from backend.impact_engine.align import RasterAligner
from backend.impact_engine.normalize import Normalizer
from backend.impact_engine.canopy import CanopyAnalyzer
from backend.impact_engine.plantability import PlantabilityEngine
from backend.impact_engine.benefit import BenefitEngine
from backend.impact_engine.impact_score import ImpactScoreEngine
from backend.impact_engine.exporter import GeoTIFFExporter
from backend.impact_engine.web_export import WebTileExporter


def run(canopy_prediction_path=None):

    # ==========================================================
    # HEADER
    # ==========================================================

    print("=" * 70)
    print("CANOPY AI - IMPACT ENGINE")
    print("=" * 70)

    # ==========================================================
    # DATA DIRECTORY
    # ==========================================================

    DATA_DIR = SETTINGS_DATA_DIR

    # ==========================================================
    # LOAD RASTERS
    # ==========================================================

    loader = RasterLoader(DATA_DIR, canopy_prediction_path=canopy_prediction_path)

    datasets = loader.load_all()

    loader.summary()

    # ==========================================================
    # ALIGNMENT
    # ==========================================================

    aligner = RasterAligner(datasets)

    aligned = aligner.align()

    aligner.validate()

    print("\n" + "=" * 70)
    print("ALIGNMENT COMPLETED SUCCESSFULLY")
    print("=" * 70)

    # ==========================================================
    # NORMALIZATION
    # ==========================================================

    normalizer = Normalizer()

    normalized = normalizer.normalize(aligned)

    normalizer.statistics(normalized)

    print("\n" + "=" * 70)
    print("NORMALIZATION COMPLETED SUCCESSFULLY")
    print("=" * 70)

    # ==========================================================
    # CANOPY ANALYSIS
    # ==========================================================

    canopy = CanopyAnalyzer()

    normalized = canopy.compute(normalized)

    canopy.statistics(normalized)

    print("\n" + "=" * 70)
    print("CANOPY ANALYSIS COMPLETED SUCCESSFULLY")
    print("=" * 70)

    # ==========================================================
    # PLANTABILITY
    # ==========================================================

    plantability = PlantabilityEngine()

    normalized = plantability.compute(normalized)

    plantability.statistics(normalized)

    print("\n" + "=" * 70)
    print("PLANTABILITY COMPLETED SUCCESSFULLY")
    print("=" * 70)

    # ==========================================================
    # BENEFIT ENGINE
    # ==========================================================

    benefit = BenefitEngine()

    normalized = benefit.compute(normalized)

    benefit.statistics(normalized)

    print("\n" + "=" * 70)
    print("BENEFIT ENGINE COMPLETED SUCCESSFULLY")
    print("=" * 70)

    # ==========================================================
    # IMPACT SCORE
    # ==========================================================

    impact = ImpactScoreEngine()

    normalized = impact.generate(normalized)

    impact.statistics(normalized)

    # Record what every 0..1 / 0..100 meant in this run (issue #13).
    score_scales.start()
    score_scales.add("inputs", normalizer.ranges)
    score_scales.add("impact_score", impact.stretch)
    scene = runtime_scene(loader.upload_dir)
    # Only when the fetched vulnerability layer is the one actually used.
    if "vulnerability.tif" in (loader._valid_runtime or set()):
        uvi_ranges = scene.get("vulnerability_normalisation")
        if uvi_ranges:
            score_scales.add("vulnerability_census", {
                "scale": "relative_to_these_wards",
                "maps_to": "least vulnerable ward -> 0, most -> 1 per indicator, equal weights",
                "indicators": uvi_ranges,
            })

    # Flag placeholder / constant / barely-overlapping inputs (issue #14).
    quality = data_quality.assess(
        loader.sources, normalizer.ranges,
        scene.get("placeholder_layers"), bool(loader._valid_runtime),
        scene_warnings=scene.get("scene_warnings"),
    )
    score_scales.add("data_quality", quality)
    for warning in quality["warnings"]:
        print(f"DATA WARNING: {warning}")

    print("\n" + "=" * 70)
    print("IMPACT SCORE GENERATED SUCCESSFULLY")
    print("=" * 70)

    # ==========================================================
    # EXPORT RESULTS
    # ==========================================================

    exporter = GeoTIFFExporter(datasets["ndvi"])

    exporter.export_all(normalized)
    exporter.export_factors(normalized)
    exporter.export_climate_inputs(aligned["lst"], normalized["landcover"], ndvi=aligned.get("ndvi"))

    # Keep the browser overlay in sync with the raster generated in this run.
    WebTileExporter(datasets["ndvi"]).export(
        normalized["impact_score"],
        normalized["landcover"],
    )

    print("\n" + "=" * 70)
    print("EXPORT COMPLETED SUCCESSFULLY")
    print("=" * 70)

    # ==========================================================
    # FINAL STATUS
    # ==========================================================

    print("\nPIPELINE STATUS")

    print("✔ Raster Loading")
    print("✔ Raster Alignment")
    print("✔ Data Normalization")
    print("✔ Canopy Analysis")
    print("✔ Plantability")
    print("✔ Benefit Layer")
    print("✔ Impact Score")
    print("✔ Export GeoTIFF")

    print("\n" + "=" * 70)
    print("CANOPY AI IMPACT ENGINE COMPLETED SUCCESSFULLY")
    print("=" * 70)

    return {
        "status": "success",
        "warnings": quality["warnings"],
        "data_quality": quality,
        "outputs": {
            "impact_score": "outputs/impact_score.tif",
            "benefit": "outputs/benefit.tif",
            "plantability": "outputs/plantability.tif",
            "canopy_deficit": "outputs/canopy_deficit.tif",
            "impact_class": "outputs/impact_class.tif"
        }
    }


if __name__ == "__main__":
    run()
