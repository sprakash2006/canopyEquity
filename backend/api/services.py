"""Application service layer for safe, observable pipeline execution."""

from __future__ import annotations

import json
import os
import hashlib
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

import pandas as pd
import numpy as np
import rasterio
from fastapi import HTTPException, UploadFile

from backend.ai_engine.run_engine import run as run_ai
from backend.ai_engine.model_registry import load_model_metadata
from backend.api.pipeline_state import add_pipeline_warnings, fail_pipeline, get_pipeline, reset_pipeline, update_pipeline
from backend.impact_engine.run_engine import run as run_impact
from backend.recommendation_engine.run_engine import run as run_recommendation
from backend.runtime_layers import MANIFEST_FILENAME, SENTINEL_FILENAME, clear_runtime_layers
from backend.settings import (
    FETCH_HTTP_TIMEOUT_S, FETCH_MAX_AREA_KM2, FETCH_MAX_VERTICES, FETCH_MAX_WARDS, FETCH_TIMEOUT_S,
    MAX_UPLOAD_BYTES, OUTPUT_DIR, UPLOAD_DIR, ensure_runtime_directories,
)
from backend.ward_engine.run_engine import run as run_ward
from backend.zone_engine.run_engine import run as run_zone


RUN_IN_PROGRESS = "A pipeline run or city imagery fetch is in progress. Try again when it finishes."


def _start_daemon_thread(target) -> None:
    threading.Thread(target=target, name="canopy-pipeline", daemon=True).start()


class AIService:
    """Coordinates one deterministic local pipeline run at a time.

    Rejecting concurrent runs is safer than corrupting shared GIS outputs. A
    queue/worker service can replace this lock later without changing routes.
    """

    _run_lock = Lock()

    def __init__(self) -> None:
        ensure_runtime_directories()
        self.outputs = OUTPUT_DIR
        self.uploads = UPLOAD_DIR
        self.prediction_file = self.outputs / "canopy_prediction.tif"
        self.dashboard_file = self.outputs / "dashboard_data.json"
        self.statistics_file = self.outputs / "summary_report.json"
        self.final_recommendation_file = self.outputs / "final_recommendations.csv"
        self.ward_file = self.outputs / "ward_rankings.geojson"
        self.runs_dir = self.outputs / "runs"
        self.runs_dir.mkdir(exist_ok=True)
        self.active_run_id = None
        # How the pipeline worker is started; tests replace this.
        self._launch_worker = _start_daemon_thread

    def fetch_city_imagery(self, boundary: dict | None, wards: dict, max_cloud: float) -> dict:
        """Download imagery + layers for a new city into uploads/.

        Holds the run lock for the whole fetch: the fetcher deletes and
        rewrites latest.tif and every runtime layer, so neither a pipeline
        run nor an upload nor a second fetch may overlap it.
        """
        # Cheap checks first: no lock, no network for an oversized request.
        from backend.imagery_fetcher.limits import validate_fetch_request

        # No boundary: the city is the union of its wards (#17 unions features).
        if not boundary:
            boundary = wards

        limits = validate_fetch_request(
            boundary, wards,
            max_area_km2=FETCH_MAX_AREA_KM2,
            max_wards=FETCH_MAX_WARDS,
            max_vertices=FETCH_MAX_VERTICES,
        )

        if not self._run_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail=RUN_IN_PROGRESS)
        # Fetch into a private staging folder; uploads/ is only touched after
        # everything succeeded, so a failed or timed-out fetch leaves the
        # previous latest.tif and its layers intact.
        staging = self.uploads / f".fetch-{uuid4().hex}"
        try:
            from backend.imagery_fetcher.sentinel_fetcher import fetch

            staging.mkdir()
            deadline = time.monotonic() + FETCH_TIMEOUT_S
            with rasterio.Env(
                GDAL_HTTP_TIMEOUT=FETCH_HTTP_TIMEOUT_S,
                GDAL_HTTP_CONNECTTIMEOUT=min(30, FETCH_HTTP_TIMEOUT_S),
                GDAL_HTTP_MAX_RETRY=3,
                GDAL_HTTP_RETRY_DELAY=2,
            ):
                result = fetch(
                    boundary,
                    save_path=staging / SENTINEL_FILENAME,
                    max_cloud=max_cloud,
                    wards_geojson=wards,
                    cleanup=False,
                    deadline=deadline,
                )
            self._promote_staged_fetch(staging)
            result["saved_path"] = str(self.uploads / SENTINEL_FILENAME)
            if result.get("wards"):
                result["wards"]["path"] = str(self.uploads / Path(result["wards"]["path"]).name)
            result["limits"] = limits
            return result
        finally:
            shutil.rmtree(staging, ignore_errors=True)
            self._run_lock.release()

    def _promote_staged_fetch(self, staging: Path) -> None:
        """Move a finished fetch from staging into uploads/ (lock held).

        Old runtime layers go first, then each staged file is moved with
        os.replace (same filesystem). The manifest is moved last, so an
        interruption can never leave a manifest that vouches for layers that
        are not all in place; the loader would just fall back to baseline.
        """
        clear_runtime_layers(self.uploads)
        staged = [path for path in staging.iterdir() if path.name != MANIFEST_FILENAME]
        for path in staged:
            os.replace(path, self.uploads / path.name)
        manifest = staging / MANIFEST_FILENAME
        if manifest.exists():
            os.replace(manifest, self.uploads / MANIFEST_FILENAME)

    @staticmethod
    def _checksum(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _read_json(path: Path):
        if not path.exists():
            return None
        with path.open(encoding="utf-8") as file:
            return json.load(file)

    @staticmethod
    def _check_band_layout(raster) -> None:
        """Reject 13-band files that are not in the training layout (#16).

        The model was trained on B01..B09, B8A, B11, B12, SCL. A common
        alternative (B10 in slot 11, B11/B12 shifted, no SCL) is accepted by
        a band count check but cut agreement to ~8 % on Delhi tiles.
        """
        from backend.imagery_fetcher.sentinel_fetcher import BAND_DESCRIPTIONS, FULL_BAND_ORDER

        expected = ", ".join(FULL_BAND_ORDER)
        names = [d or "" for d in raster.descriptions]
        if all(names):
            codes = [n.split("_")[0].upper() for n in names]
            if codes != [d.split("_")[0].upper() for d in BAND_DESCRIPTIONS]:
                raise ValueError(f"Band order {', '.join(codes)} does not match the model's training order: {expected}.")
        scl = raster.read(13, out_shape=(min(256, raster.height), min(256, raster.width))).astype("float32")
        scl = scl[np.isfinite(scl)]
        if scl.size and (scl.max() > 11 or np.any(scl != np.round(scl))):
            raise ValueError("Band 13 must be the Sentinel-2 scene classification (SCL, codes 0-11), but it holds "
                             f"reflectance-like values. Expected band order: {expected}.")

    @staticmethod
    def _validate_raster(path: Path) -> dict:
        try:
            with rasterio.open(path) as raster:
                if raster.count != 13:
                    raise ValueError(f"Expected a 13-band satellite GeoTIFF, received {raster.count} bands.")
                if raster.crs is None:
                    raise ValueError("The uploaded GeoTIFF has no CRS.")
                if raster.width < 32 or raster.height < 32:
                    raise ValueError("The uploaded raster is too small for tiled inference.")
                if raster.width * raster.height > 250_000_000:
                    raise ValueError("Raster exceeds the configured 250-million-pixel safety limit.")
                if raster.transform.is_degenerate or raster.transform.a == 0 or raster.transform.e == 0:
                    raise ValueError("The uploaded GeoTIFF has an invalid geotransform.")
                resolution = (abs(raster.transform.a), abs(raster.transform.e))
                if max(resolution) > 10_000:
                    raise ValueError("The uploaded GeoTIFF has an implausibly coarse pixel resolution.")
                sample = raster.read(1, out_shape=(min(256, raster.height), min(256, raster.width))).astype("float32")
                if not np.isfinite(sample).any():
                    raise ValueError("The uploaded raster contains no finite numeric pixel values.")
                AIService._check_band_layout(raster)
                return {"width": raster.width, "height": raster.height, "bands": raster.count, "crs": str(raster.crs), "resolution": resolution}
        except rasterio.errors.RasterioError as error:
            raise ValueError("Upload is not a readable GeoTIFF.") from error

    async def upload(self, file: UploadFile) -> dict:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in {".tif", ".tiff"}:
            raise HTTPException(status_code=415, detail="Only .tif and .tiff GeoTIFF files are accepted.")

        temporary = self.uploads / f".{uuid4().hex}{suffix}.uploading"
        total = 0
        try:
            with temporary.open("wb") as target:
                while chunk := await file.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail=f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")
                    target.write(chunk)
            metadata = self._validate_raster(temporary)
            # Swapping latest.tif while a run or a city fetch is using it would
            # mix two images in one result, so the swap takes the run lock.
            if not self._run_lock.acquire(blocking=False):
                raise HTTPException(status_code=409, detail=RUN_IN_PROGRESS)
            try:
                os.replace(temporary, self.uploads / "latest.tif")
                # Layers fetched for a previous city do not describe this image.
                cleared = clear_runtime_layers(self.uploads)
            finally:
                self._run_lock.release()
            update_pipeline("upload", "completed")
            return {"status": "success", "filename": "latest.tif", "size_bytes": total, "raster": metadata,
                    "cleared_runtime_layers": cleared}
        except HTTPException:
            raise
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        finally:
            await file.close()
            if temporary.exists():
                temporary.unlink(missing_ok=True)

    def start_prediction(self) -> dict:
        if not (self.uploads / "latest.tif").exists():
            raise HTTPException(status_code=409, detail="Upload a validated 13-band GeoTIFF before starting prediction.")
        if not self._run_lock.acquire(blocking=False):
            raise HTTPException(status_code=409, detail=RUN_IN_PROGRESS)
        # From here on the lock is held. execute_prediction() releases it once
        # the run finishes; if setup or the worker launch fails, release it
        # here or every later /predict returns 409 until the server restarts.
        # The worker is started here rather than through FastAPI's
        # BackgroundTasks, which are skipped if the client disconnects
        # before the response is sent (that left the lock held forever).
        try:
            reset_pipeline()
            update_pipeline("upload", "completed")
            self.active_run_id = datetime.now(timezone.utc).strftime("run_%Y%m%dT%H%M%SZ_") + uuid4().hex[:8]
            run_dir = self.runs_dir / self.active_run_id
            run_dir.mkdir()
            upload = self.uploads / "latest.tif"
            model = load_model_metadata()
            metadata = {"run_id": self.active_run_id, "status": "running", "created_at": datetime.now(timezone.utc).isoformat(),
                        "input": {"filename": upload.name, "sha256": self._checksum(upload)},
                        "model": model, "pipeline_version": "1.1"}
            (run_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            self._launch_worker(self.execute_prediction)
        except Exception as error:
            fail_pipeline("upload", f"Run setup failed: {error}")
            self.active_run_id = None
            self._run_lock.release()
            raise HTTPException(status_code=500, detail="Could not start the pipeline run. Check the server logs.") from error
        return {"status": "accepted", "run_id": self.active_run_id, "message": "Pipeline started. Poll /pipeline-status for progress."}

    def execute_prediction(self) -> None:
        current_step = "ai_engine"
        self.run_warnings = []
        try:
            update_pipeline(current_step, "running")
            run_ai(raster_path=self.uploads / "latest.tif")
            update_pipeline(current_step, "completed")
            current_step = "impact_engine"
            update_pipeline(current_step, "running")
            impact_result = run_impact(canopy_prediction_path=self.prediction_file) or {}
            self.run_warnings = list(impact_result.get("warnings") or [])
            add_pipeline_warnings(self.run_warnings)
            update_pipeline(current_step, "completed")
            current_step = "ward_engine"
            update_pipeline(current_step, "running")
            self._add_run_warnings(run_ward())
            update_pipeline(current_step, "completed")
            current_step = "recommendation_engine"
            update_pipeline(current_step, "running")
            self._add_run_warnings(run_recommendation())
            update_pipeline(current_step, "completed")
            current_step = "export"
            update_pipeline(current_step, "running")
            run_zone()
            update_pipeline(current_step, "completed")
            self._archive_active_run("completed")
        except Exception as error:
            fail_pipeline(current_step, str(error))
            self._archive_active_run("failed", str(error))
        finally:
            self._run_lock.release()

    def _add_run_warnings(self, result) -> None:
        warnings = list((result or {}).get("warnings") or []) if isinstance(result, dict) else []
        self.run_warnings.extend(warnings)
        add_pipeline_warnings(warnings)

    def _archive_active_run(self, status: str, error: str | None = None) -> None:
        if not self.active_run_id:
            return
        run_dir = self.runs_dir / self.active_run_id
        files = ["canopy_prediction.tif", "confidence.tif", "uncertainty.tif", "impact_score.tif", "ward_rankings.csv", "final_recommendations.csv", "summary_report.json", "recommendation_summary.json", "score_scales.json", "sensitivity.json", "cooling_model.json"]
        archived = []
        for name in files:
            source = self.outputs / name
            if source.exists():
                shutil.copy2(source, run_dir / name)
                archived.append(name)
        metadata_path = run_dir / "metadata.json"
        metadata = self._read_json(metadata_path) or {"run_id": self.active_run_id}
        metadata.update({"status": status, "completed_at": datetime.now(timezone.utc).isoformat(), "files": archived,
                         "warnings": list(getattr(self, "run_warnings", []) or [])})
        if error:
            metadata["error"] = error
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    def runs(self) -> dict:
        history = []
        for directory in sorted(self.runs_dir.glob("run_*"), reverse=True):
            metadata = self._read_json(directory / "metadata.json")
            if metadata:
                # Fixed-range need (#8) lets runs be compared with each other.
                summary = self._read_json(directory / "summary_report.json") or {}
                metadata["absolute_need_mean"] = summary.get("absolute_need_mean")
                history.append(metadata)
        return {"status": "success", "runs": history}

    def health(self) -> dict:
        return {"status": "healthy", "service": "CanopyAI Backend", "api_version": "v1", "pipeline_version": "1.1", "pipeline": get_pipeline()}

    def dashboard(self) -> dict:
        return {"status": "success", "dashboard": self._read_json(self.dashboard_file) or [],
                "summary": self._read_json(self.statistics_file) or {},
                "plan": self._read_json(self.outputs / "recommendation_summary.json") or {}}

    def statistics(self) -> dict:
        return {"status": "success", "statistics": self._read_json(self.statistics_file) or {}}

    def recommendations(self) -> dict:
        if not self.final_recommendation_file.exists():
            raise HTTPException(status_code=404, detail="Recommendations are not available. Run the pipeline first.")
        df = pd.read_csv(self.final_recommendation_file)
        # Empty text (e.g. no street species) stays "", not 0; empty numbers become 0.
        text = df.select_dtypes(include="object").columns
        df[text] = df[text].fillna("")
        return {"status": "success", "recommendations": df.fillna(0).to_dict(orient="records")}

    def ward_rankings(self) -> dict:
        return {"status": "success", "data": self._read_json(self.ward_file) or {}}

    @staticmethod
    def _cost_per_tree(ward) -> float:
        from backend.config import COST_PER_TREE
        try:
            trees, budget = float(ward.get("Recommended_Trees")), float(ward.get("Estimated_Budget"))
        except (TypeError, ValueError):
            return float(COST_PER_TREE)
        if np.isfinite(trees) and np.isfinite(budget) and trees > 0 and budget > 0:
            return budget / trees
        return float(COST_PER_TREE)

    def budget_plan(self, total_budget: float) -> dict:
        if total_budget <= 0:
            raise HTTPException(status_code=422, detail="Budget must be greater than zero.")
        if not self.final_recommendation_file.exists():
            raise HTTPException(status_code=404, detail="Run the pipeline before optimizing a budget.")
        wards = pd.read_csv(self.final_recommendation_file)
        # Unscored wards go last rather than breaking the sort.
        # Same order as every other page: the ward Priority score (#3).
        wards["Composite_Score"] = pd.to_numeric(wards.get("Composite_Score"), errors="coerce")
        wards = wards.sort_values("Composite_Score", ascending=False, na_position="last", kind="stable")
        trees_wanted = pd.to_numeric(wards.get("Recommended_Trees"), errors="coerce")

        remaining = float(total_budget)
        plan = []
        skipped = {"no_trees_recommended": 0, "invalid_tree_count": 0, "not_affordable": 0}
        # Walk every ward (issue #21). It used to stop at the first ward that
        # got 0 trees: a ward recommending 0 trees, or one costlier per tree
        # than what was left, ended the plan even when cheaper wards below
        # still fitted; a missing tree count raised a 500.
        for (_, ward), wanted in zip(wards.iterrows(), trees_wanted):
            if not np.isfinite(wanted) or wanted < 0:
                skipped["invalid_tree_count"] += 1
                continue
            if int(wanted) == 0:
                skipped["no_trees_recommended"] += 1
                continue
            # Same per-tree cost as the ward's pipeline budget (#20).
            per_tree = self._cost_per_tree(ward)
            trees = min(int(wanted), int(remaining // per_tree))
            if trees <= 0:
                skipped["not_affordable"] += 1
                continue
            cost = trees * per_tree
            remaining -= cost
            plan.append({"ward_name": self._text(ward.get("ward_name"), "Unnamed ward"), "trees": trees,
                         "cost": round(cost, 2), "cost_per_tree": round(per_tree, 2),
                         "priority": self._text(ward.get("Priority"), "-"),
                         "species": self._text(ward.get("Recommended_Species"), "Local native species"),
                         "why": self._text(ward.get("Why_This_Ward"), "High expected planting benefit")})
        return {"status": "success", "total_budget": total_budget,
                "allocated_budget": round(total_budget - remaining, 2),
                "remaining_budget": round(remaining, 2), "wards": plan, "skipped_wards": skipped}

    @staticmethod
    def _text(value, default: str) -> str:
        """CSV text cell, or the default for empty/NaN cells."""
        if value is None or (isinstance(value, float) and not np.isfinite(value)) or str(value).strip() == "":
            return default
        return str(value)

    def status(self) -> dict:
        return {"status": "online", "service": "CanopyAI", "api_version": "v1", "pipeline_version": "1.1", "files": {"prediction": self.prediction_file.exists(), "dashboard": self.dashboard_file.exists(), "statistics": self.statistics_file.exists(), "recommendations": self.final_recommendation_file.exists(), "ward_rankings": self.ward_file.exists()}, "pipeline": get_pipeline()}
