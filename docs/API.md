# API

Existing frontend-compatible endpoints remain available at the root, for
example `GET /health` and `POST /predict`. Versioned aliases are also available
under `/api/v1`, for example `GET /api/v1/health` and `GET /api/v1/runs`.

`POST /predict` returns `202 Accepted` and a `run_id`; poll
`GET /pipeline-status` or its versioned alias for progress. `GET /runs` returns
archived local-run metadata.

`POST /planting-scenario` accepts `{ "trees": 5000 }` and returns clearly
labelled scenario estimates. It does not claim observed future cooling or carbon outcomes.
