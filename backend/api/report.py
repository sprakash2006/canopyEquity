import logging
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from backend import settings
from backend.api.auth import require_api_key
from backend.api.services import RUN_IN_PROGRESS, AIService

logger = logging.getLogger("canopyai.report")


router = APIRouter(
    prefix="/report",
    tags=["Report"]
)


# ============================================================
# PROJECT PATHS
# ============================================================

# report.py is:
#
# CanopyAI/
#   backend/
#       api/
#           report.py
#
# parents[0] = api
# parents[1] = backend
# parents[2] = CanopyAI

PROJECT_ROOT = Path(__file__).resolve().parents[2]

REPORT_ENGINE = (
    PROJECT_ROOT
    / "backend"
    / "report_engine"
    / "report_generator.py"
)

REPORT_DIR = (
    PROJECT_ROOT
    / "outputs"
    / "reports"
)

REPORT_FILE = (
    REPORT_DIR
    / "CanopyAI_Final_Report.pdf"
)


# ============================================================
# GENERATE REPORT
# ============================================================

def _run_generator(output_path: Path) -> subprocess.CompletedProcess:
    """Run the PDF generator in a child process writing to output_path.

    Separate function so tests can replace it without starting Python.
    """
    env = {**os.environ, "CANOPY_REPORT_PDF_PATH": str(output_path),
           "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(
        [sys.executable, str(REPORT_ENGINE)],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=settings.REPORT_TIMEOUT_S,  # child is killed when exceeded
    )


@router.post("/generate", dependencies=[Depends(require_api_key)])
def generate_report():
    """Build the final PDF.

    - Shares the pipeline run lock: a report built while a run or city fetch
      is rewriting outputs/ would mix old and new results (409 if busy).
    - Times out after CANOPY_REPORT_TIMEOUT_S (504); the child is killed.
    - Writes to a temporary file and replaces the served PDF only on
      success, so a failure keeps the previous report intact.
    - Generator output is logged on the server only; clients get a generic
      message plus an error id to find the log entry (no paths or tracebacks).
    """
    if not REPORT_ENGINE.exists():
        logger.error("Report generator not found at %s", REPORT_ENGINE)
        raise HTTPException(status_code=500, detail="Report generator is not installed on the server.")

    if not AIService._run_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail=RUN_IN_PROGRESS)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    temporary = REPORT_DIR / f".{uuid4().hex}.pdf.partial"
    error_id = uuid4().hex[:8]
    try:
        logger.info("Report generation started")
        try:
            result = _run_generator(temporary)
        except subprocess.TimeoutExpired as error:
            logger.error("Report generation %s timed out after %ss; output tail:\n%s",
                         error_id, settings.REPORT_TIMEOUT_S, _tail(error.stderr or error.stdout))
            raise HTTPException(
                status_code=504,
                detail=f"Report generation timed out after {settings.REPORT_TIMEOUT_S:.0f} s "
                       f"(error id {error_id}).",
            ) from error

        if result.returncode != 0:
            logger.error("Report generation %s failed (exit %s):\n%s",
                         error_id, result.returncode, _tail(result.stderr))
            raise HTTPException(
                status_code=500,
                detail=f"Report generation failed. See the server log for error id {error_id}.",
            )

        if not temporary.exists() or temporary.stat().st_size == 0:
            logger.error("Report generation %s exited 0 but wrote no PDF. stdout tail:\n%s",
                         error_id, _tail(result.stdout))
            raise HTTPException(
                status_code=500,
                detail=f"Report generator finished but produced no PDF (error id {error_id}).",
            )

        os.replace(temporary, REPORT_FILE)
        logger.info("Report generation finished: %s bytes", REPORT_FILE.stat().st_size)
        return {
            "success": True,
            "message": "CanopyAI final report generated successfully.",
            "filename": REPORT_FILE.name,
            "size_bytes": REPORT_FILE.stat().st_size,
            "download_url": "/report/download",
        }
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Report generation %s: unexpected error", error_id)
        raise HTTPException(
            status_code=500,
            detail=f"Report generation failed unexpectedly (error id {error_id}).",
        ) from error
    finally:
        temporary.unlink(missing_ok=True)
        AIService._run_lock.release()


def _tail(text, limit=4000):
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    return (text or "")[-limit:]


# ============================================================
# DOWNLOAD REPORT
# ============================================================

@router.get("/download")
def download_report():

    if not REPORT_FILE.exists():

        raise HTTPException(
            status_code=404,
            detail=(
                "Final report does not exist. "
                "Generate the report first."
            )
        )

    return FileResponse(

        path=str(
            REPORT_FILE
        ),

        media_type="application/pdf",

        filename=(
            "CanopyAI_Final_Report.pdf"
        )
    )


# ============================================================
# REPORT STATUS
# ============================================================

@router.get("/status")
def report_status():

    exists = REPORT_FILE.exists()

    if not exists:

        return {

            "ready": False,

            "filename":
                "CanopyAI_Final_Report.pdf",

            "size_bytes": 0

        }

    return {

        "ready": True,

        "filename":
            REPORT_FILE.name,

        "size_bytes":
            REPORT_FILE.stat().st_size

    }