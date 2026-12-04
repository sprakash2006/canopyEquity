from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from threading import RLock


pipeline_status = {

    "upload": {
        "name": "Satellite Upload",
        "status": "pending"
    },

    "ai_engine": {
        "name": "AI Segmentation Engine",
        "status": "pending"
    },

    "impact_engine": {
        "name": "Impact Analysis Engine",
        "status": "pending"
    },

    "ward_engine": {
        "name": "Ward Ranking Engine",
        "status": "pending"
    },

    "recommendation_engine": {
        "name": "Recommendation Engine",
        "status": "pending"
    },

    "export": {
        "name": "Export Results",
        "status": "pending"
    }

}

_lock = RLock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def reset_pipeline() -> None:
    with _lock:
        for step in pipeline_status.values():
            if not isinstance(step, dict):
                continue
            step["status"] = "pending"
            step.pop("error", None)
        pipeline_status["warnings"] = []
        pipeline_status["updated_at"] = _now()

def update_pipeline(step, status):
    if step not in pipeline_status:
        raise KeyError(f"Unknown pipeline step: {step}")
    with _lock:
        pipeline_status[step]["status"] = status
        pipeline_status["updated_at"] = _now()


def fail_pipeline(step: str, error: str) -> None:
    with _lock:
        pipeline_status[step]["status"] = "failed"
        pipeline_status[step]["error"] = error
        pipeline_status["updated_at"] = _now()


def add_pipeline_warnings(warnings) -> None:
    """Data-quality warnings for the current run (issue #14). Steps keep
    their normal statuses so clients that only read statuses still work."""
    with _lock:
        pipeline_status.setdefault("warnings", []).extend(str(w) for w in warnings or [])
        pipeline_status["updated_at"] = _now()


def get_pipeline():
    with _lock:
        return deepcopy(pipeline_status)
