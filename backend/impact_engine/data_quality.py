"""Say plainly when a run's scores rest on weak inputs (issue #14).

Before this, a failed fetch wrote a constant placeholder layer and the run
reported plain success. Rainfall for fetched cities is always a placeholder.
This record lists, per scored layer, where it came from, whether it carries
any information, and how much of the analysed image it covers, and turns the
problems into short warnings for the API and the run metadata.
"""

from __future__ import annotations

# Below this share of finite pixels after alignment, a layer barely overlaps
# the analysed image (e.g. an upload outside the Delhi baseline grid). The
# Delhi baseline itself covers ~51 % of its grid (the city boundary inside
# its bounding box), so the threshold sits well below that.
LOW_COVERAGE = 0.2
SCORED_LAYERS = ("ndvi", "lst", "rainfall", "vulnerability")


def assess(sources: dict, input_ranges: dict, placeholder_layers: list | None,
           runtime_used: bool, scene_warnings: list | None = None) -> dict:
    placeholder_layers = set(placeholder_layers or [])
    layers, warnings = {}, []
    for name in SCORED_LAYERS:
        info = input_ranges.get(name, {})
        source = sources.get(name, "unknown")
        coverage = info.get("coverage")
        constant = bool(info.get("constant"))
        placeholder = source == "runtime" and name in placeholder_layers
        layers[name] = {"source": source, "placeholder": placeholder,
                        "constant": constant, "coverage": coverage}
        if placeholder:
            warnings.append(f"{name}: no real data was available; a neutral placeholder was used, "
                            f"so it does not influence the ranking.")
        elif constant:
            warnings.append(f"{name}: the layer is constant over this image, so it was treated as neutral (0.5).")
        if coverage is not None and coverage < LOW_COVERAGE:
            warnings.append(f"{name}: only {coverage:.0%} of the image has data after alignment; "
                            f"the image may lie outside this layer's area.")
    if not runtime_used and any(layers[n]["source"] == "baseline" for n in SCORED_LAYERS):
        warnings.append("Auxiliary layers came from the bundled Delhi baseline, not from the uploaded scene. "
                        "Scores are only meaningful if the image is inside Delhi.")
    # Scene problems recorded by the fetcher: cloud over the city, LST far
    # from the Sentinel date, partial cloud-free LST (issue #15).
    if runtime_used:
        warnings.extend(str(w) for w in scene_warnings or [])
    return {"layers": layers, "warnings": warnings, "ok": not warnings}
