import sys

# The pipeline prints symbols such as → and ✓. When output is piped (log file,
# service manager) Windows Python defaults to cp1252 and those prints raise
# UnicodeEncodeError, aborting a fetch or run. Write UTF-8 and never fail on
# an unencodable character.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace")

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router
from backend.api.report import router as report_router
from backend.api.impact_hex import router as impact_router
from backend.api.planner import router as planner_router
from backend.api.insights import router as insights_router
from backend.settings import ALLOWED_ORIGINS, FETCH_MAX_BODY_BYTES, OUTPUT_DIR, ensure_runtime_directories


# ==========================================================
# APPLICATION
# ==========================================================

app = FastAPI(
    title="CanopyAI API",
    description="AI Powered Urban Tree Canopy Analysis",
    version="1.0.0"
)


# ==========================================================
# REQUEST SIZE LIMIT FOR JSON UPLOADS
# ==========================================================

# FastAPI reads a JSON body fully into memory before validation, so cap it
# from the Content-Length header first. /upload streams to disk and has its
# own limit (CANOPY_MAX_UPLOAD_MB).
_BODY_LIMITED_PATHS = ("/fetch-city-imagery", "/api/v1/fetch-city-imagery")


@app.middleware("http")
async def limit_json_body_size(request: Request, call_next):
    if request.method == "POST" and request.url.path in _BODY_LIMITED_PATHS:
        length = request.headers.get("content-length")
        if length is None:
            return JSONResponse(status_code=411, content={"detail": "Content-Length header is required."})
        try:
            too_large = int(length) > FETCH_MAX_BODY_BYTES
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
        if too_large:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Request body exceeds {FETCH_MAX_BODY_BYTES // (1024 * 1024)} MB "
                                   "(CANOPY_FETCH_MAX_BODY_MB). Simplify the ward boundaries."},
            )
    return await call_next(request)


# ==========================================================
# CORS
# ==========================================================
# Registered after the size limit so CORS headers wrap every response,
# including 413s, and the browser can read the error message.

app.add_middleware(
    CORSMiddleware,

    allow_origins=ALLOWED_ORIGINS,
    # Vite chooses the next available local port when 5173 is occupied.
    # Keep this restricted to local development hosts rather than allowing
    # arbitrary websites to call the API.
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",

    allow_credentials=True,

    allow_methods=[
        "*"
    ],

    allow_headers=[
        "*"
    ]
)


# ==========================================================
# DIRECTORIES
# ==========================================================

ensure_runtime_directories()


# ==========================================================
# STATIC FILE SERVING
# ==========================================================

app.mount(
    "/outputs",

    StaticFiles(
        directory=str(OUTPUT_DIR)
    ),

    name="outputs"
)


# ==========================================================
# ROOT
# ==========================================================

@app.get("/")
def root():

    return {
        "project": "CanopyAI",
        "status": "Running",
        "version": "1.0.0"
    }


# ==========================================================
# EXISTING CANOPYAI API ROUTES
# ==========================================================

app.include_router(router)

# Versioned API aliases preserve the existing frontend contract while enabling
# clients to migrate safely to a stable public API namespace.
app.include_router(router, prefix="/api/v1")


# ==========================================================
# FINAL AI REPORT ROUTES
# ==========================================================

app.include_router(report_router)

# Hexagon and pixel-level impact-score views.
app.include_router(impact_router)
app.include_router(impact_router, prefix="/api/v1")

# Interactive planner: adjustable TPIS weights, water filter, 0/1 Knapsack.
app.include_router(planner_router)
app.include_router(planner_router, prefix="/api/v1")

# Model accuracy, weight sensitivity, cooling fit and phased plans.
app.include_router(insights_router)
app.include_router(insights_router, prefix="/api/v1")
