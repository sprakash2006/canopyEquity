# Architecture audit

## Current production flow

`POST /upload` validates a 13-band GeoTIFF and writes `uploads/latest.tif`.
`POST /predict` starts a guarded background pipeline: SegFormer inference,
impact scoring, ward aggregation, recommendation export, and auto-zone export.
The React frontend consumes FastAPI JSON endpoints and public output layers.

## Important technical finding

The production pipeline now passes the current SegFormer prediction into the
impact engine. Supporting NDVI, LST, rainfall, vulnerability, and ward layers
remain packaged Delhi layers. Consequently, arbitrary non-Delhi uploads are
not scientifically supported until corresponding auxiliary layers are acquired
or derived for that AOI.

## Legacy / duplicate paths

- `backend/impact_engine/satellite_impact.py` is an alternate impact path and
  is not invoked by the API pipeline.
- `backend/services/optimizer.py` is a standalone legacy optimisation script.
- Several old implementations remain commented in preprocessing/inference
  modules; the API engine directories are the current runtime path.
