# CanopyAI — Review Issues Tracker

Review date: 2026-12-04. Work through these one at a time; tick each box when fixed and verified.

Severity: 🔴 Critical · 🟠 High · 🟡 Medium · 🔵 Low

## 🔴 Critical — wrong results or a stuck API

- [x] **#1 Fetched Sentinel stack is 60 m, not 10 m** — `backend/imagery_fetcher/sentinel_fetcher.py:200`. The first loaded band (B01, 60 m) becomes the reference grid, so all bands are downsampled. Fix: use a 10 m band (B02) as the reference grid.
  - ✅ Fixed: new `_stack_to_reference()` always resamples onto the B02 10 m grid (bilinear for 20/60 m bands, nearest for 10 m, matching `data_scripts/fetch_aoi_13band.py`). Tests: `tests/test_sentinel_fetcher.py`.
- [ ] **#2 L2A +1000 offset not removed** — `sentinel_fetcher.py`, `aux_fetcher.py:64`. Scenes with processing baseline ≥ 04.00 store reflectance×10000 + 1000; model input and NDVI are biased. Fix: read the scene's offset and subtract it.
  - ✅ Fixed: `_boa_offset_dn()` reads `s2:processing_baseline` (Planetary Computer has no per-asset offset); `_remove_boa_offset()` subtracts 1000 DN from real bands for baseline ≥ 04.00, keeps NaN nodata and the zero B10, clips at 0. NDVI is fixed too since it is derived from the saved stack. Result now reports `processing_baseline` and `boa_offset_removed_dn`. Verified on a real Delhi scene (baseline 05.11, raw B04 min 1276 DN). Tests: `tests/test_sentinel_fetcher.py`.
- [x] **#3 Run lock can stay held forever** — `backend/api/services.py:120`. If anything after the lock is acquired in `start_prediction` fails, the lock is never released and every `/predict` returns 409 until restart.
  - ✅ Fixed: run setup is wrapped in try/except; on failure the lock is released, `active_run_id` cleared, the pipeline marked failed, and `/predict` returns 500 with a generic message. Tests: `tests/test_run_lock.py` (2 of 4 fail on the old code).
  - Remaining edge case: if the client disconnects before FastAPI starts the background task, `execute_prediction` never runs and the lock stays held. Cover it in #5/#7 by running the pipeline in a worker thread started from `start_prediction`.
- [x] **#4 Stale runtime layers leak into new runs** — `backend/impact_engine/loader.py:87`. `uploads/ndvi.tif`, `lst.tif`, `rainfall.tif`, `vulnerability.tif` from a previous city fetch are used for a later manual upload.
  - ✅ Fixed: new `backend/runtime_layers.py`. The fetcher writes `uploads/runtime_layers.json` with the SHA-256 of `latest.tif`; the loader uses a runtime layer only when that hash matches the current `latest.tif`, else falls back to baseline. `/upload` and the fetcher's cleanup delete old layers + manifest. Tests: `tests/test_runtime_layers.py`.
  - Found live on 2026-12-04: `uploads/latest.tif` was Delhi (Sep 29 upload) while `ndvi.tif`/`lst.tif`/`rainfall.tif`/`worldcover.tif` were Pune from an Aug 9 fetch. They are now ignored (no manifest).
- [x] **#5 Upload / fetch can replace input mid-run** — `services.py` upload, `sentinel_fetcher.py` cleanup. Neither checks the run lock; the fetcher deletes every `*.tif` in `uploads/`.
  - ✅ Fixed: `/upload` takes the run lock only for the `latest.tif` swap (streaming/validation stay outside) and returns 409 if busy. `/fetch-city-imagery` now goes through `AIService.fetch_city_imagery()`, which holds the lock for the whole fetch (blocks predict, upload and a second fetch) and writes to the absolute `uploads/` path. Tests: `tests/test_run_lock.py`.
  - Also closes the #3 edge case: `start_prediction()` launches its own worker thread instead of FastAPI `BackgroundTasks`; a failed launch releases the lock.
  - Known limit: a fetch that fails halfway leaves `uploads/` without `latest.tif`; `/predict` then says to upload first. Staging to a temp folder belongs with #7.

## 🟠 High — security and robustness

- [ ] **#6 No authentication on any endpoint** — `/predict`, `/report/generate`, `/fetch-city-imagery` are expensive and open to anyone who reaches the port.
- [ ] **#7 `/fetch-city-imagery` has no limits** — no polygon-area cap, request-size cap or timeout; also blocks a worker thread.
- [ ] **#8 `/report/generate` unbounded** — `backend/api/report.py:79`. No subprocess timeout, no concurrency guard, returns up to 4,000 chars of stderr to the client.
- [ ] **#9 Paths depend on the working directory** — `"uploads/latest.tif"`, `"checkpoints/best_model.pth"`, `"outputs/canopy_prediction.tif"` are relative while the loader uses absolute `UPLOAD_DIR`.
- [ ] **#10 `torch.load` without `weights_only=True`** — `backend/ai_engine/loader.py:58`, `src/evaluation/evaluate.py`, `src/inference/full_map_predict.py`, `src/inference/predict.py`.
- [ ] **#11 npm audit: 26 vulnerabilities (15 high)** — axios, react-router, dompurify, follow-redirects; webpack chain via `georaster`.

## 🟡 Medium — model and science gaps

- [ ] **#12 Failing test `test_non_plantable_pixels_never_receive_impact`** — `tests/test_impact_score.py`. v2 smoothing gives 70.7 to a pixel with zero own benefit. Decide intended behaviour; fix test or formula.
- [ ] **#13 Scores are relative per run/city** — per-run 2–98 percentile stretch in `impact_score.py`; UVI min-max normalised per city in `vulnerability.py:43`.
- [ ] **#14 Placeholders used silently** — rainfall is always constant 0.5 (reported "ok"); failed LST/NDVI/WorldCover fall back to constants and the run still reports "completed".
- [ ] **#15 Single scene, no coverage check** — least-cloudy Sentinel/Landsat scene touching the bbox; no polygon coverage check, no mosaicking, no Landsat cloud mask, dates up to 120 days apart.
- [ ] **#16 B10 filled with zeros** — mismatch if the model was trained on L1C data with a real B10.
- [ ] **#17 Only the first feature of a FeatureCollection is used** — `sentinel_fetcher.py:61`.
- [ ] **#18 Vulnerability input checks are weak** — `backend/imagery_fetcher/vulnerability.py`. Negative values and invalid/None geometries not rejected; equal 25 % weights disagree with `UVS_WEIGHTS` in `backend/config.py`.

## 🔵 Low — consistency and housekeeping

- [ ] **#19 CO₂ mislabelled as annual** — `backend/api/routes.py:522` uses the 10-year per-tree figure as "estimated_annual_co2_kg".
- [ ] **#20 Hard-coded ₹200 per tree** — `routes.py` and `services.py` instead of `COST_PER_TREE` in `backend/config.py`.
- [ ] **#21 Budget plan bugs** — `services.py:218` stops at the first ward recommending 0 trees; NaN `Recommended_Trees` causes a 500.
- [ ] **#22 Env var name mismatch** — `.env.example` has `GEMINI_MODEL`, code reads `GEMINI_REPORT_MODEL`.
- [ ] **#23 `/fetch-city-imagery` not wired into the frontend.**
- [ ] **#24 Stale code** — "MODIS" comments in LST code; deprecated `datetime.utcnow`.
- [ ] **#25 Repo hygiene** — 354 MB git pack (checkpoint, `outputs/` committed), three virtualenvs, ~370 MB of zips and a 9 MB `structure.txt` in the root, pytest missing from the environments.
