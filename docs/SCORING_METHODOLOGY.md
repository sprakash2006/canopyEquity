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
