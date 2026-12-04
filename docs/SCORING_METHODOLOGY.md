# Scoring methodology

The benefit model currently combines normalized heat (0.35), canopy deficit
(0.30), vulnerability (0.20), and vegetation deficit (0.15). Plantability is
derived from categorical land cover and rainfall-based water scoring. Impact
uses a spatially smoothed geometric combination of benefit and plantability,
then is displayed on a 0–100 scale.

These are expert-guided implementation weights, not learned AI weights. Weight
sensitivity analysis and externally validated coefficients are not available
yet and must be completed before policy use. The repository now includes a
utility to calculate top-k ranking stability when real factor arrays and
alternative weights are supplied; it intentionally writes no result until such
inputs exist.

## Scores are relative to each run

Every score CanopyAI shows is relative to the area analysed in that run:

| Stage | Scaling | Where |
|---|---|---|
| Input layers (NDVI, LST, rainfall, vulnerability) | 2nd–98th percentile of this run → 0–1 | `backend/impact_engine/normalize.py` |
| Impact score | 2nd–98th percentile over plantable pixels → 0–100 | `backend/impact_engine/impact_score.py` |
| Ward composite | min–max across this run's wards → 0–100 | `backend/ward_engine/ranking.py` |
| Fetched vulnerability index (UVI) | min–max across the supplied wards → 0–1 | `backend/imagery_fetcher/vulnerability.py` |

This is appropriate for the intended use, ranking places within one city. It
means a ward score of 80 in one run and 80 in another are not the same
amount of need, and two cities cannot be compared by their scores.

Each run writes `outputs/score_scales.json` (archived in
`outputs/runs/<run_id>/`) with the ranges used at every stage, in the inputs'
own units where possible (for example the LST range in °C that became 0 and
1). `summary_report.json` carries `"score_scale": "relative_to_this_run"`.

Making scores comparable across runs would need fixed reference ranges per
input (for example LST 20–50 °C) instead of per-run percentiles. That changes
every ranking and is a methodology decision that has not been taken.
