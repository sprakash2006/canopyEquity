# Input data specification

CanopyAI accepts a readable GeoTIFF with exactly 13 bands, a CRS, and at least
32 × 32 pixels. It rejects invalid geotransforms, entirely non-finite sampled
data, and implausibly coarse (>10 km) pixel resolution. Values are currently expected to use the same band order and
scaling as the training imagery and are normalized by division by `10000.0`.

Band names/order, physical units, nodata convention, and required pixel
resolution are **not available in the current repository**. Uploads with
ambiguous band metadata should therefore be treated as compatible only when
they were produced by the established project imagery workflow.
