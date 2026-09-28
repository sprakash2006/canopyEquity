from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router
from backend.api.report import router as report_router
from backend.settings import ALLOWED_ORIGINS, OUTPUT_DIR, ensure_runtime_directories


# ==========================================================
# APPLICATION
# ==========================================================

app = FastAPI(
    title="CanopyAI API",
    description="AI Powered Urban Tree Canopy Analysis",
    version="1.0.0"
)


# ==========================================================
# CORS
# ==========================================================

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
