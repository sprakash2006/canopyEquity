# 🌳 CanopyAI

### AI-Powered Urban Tree Canopy Analysis & Plantation Planning for Delhi

CanopyAI is an end-to-end system that looks at a city from satellite imagery, uses deep learning to map where the trees are (and aren't), scores every municipal ward for how urgently it needs greening, and produces a data-driven, budget-aware tree-plantation plan — all visualised on an interactive GIS dashboard.

> **One-line pitch:** *"Upload a satellite image → get an AI canopy map, ward-by-ward priority ranking, and an optimised tree-plantation plan with cost, CO₂, and cooling estimates."*

---

## 📑 Table of Contents
1. [The Problem](#-the-problem)
2. [Our Solution](#-our-solution)
3. [Key Features](#-key-features)
4. [How It Works — The 4-Stage Pipeline](#-how-it-works--the-4-stage-pipeline)
5. [System Architecture](#-system-architecture)
6. [The AI Model & Results](#-the-ai-model--results)
7. [Tech Stack](#-tech-stack)
8. [Data Inputs](#-data-inputs)
9. [Outputs Produced](#-outputs-produced)
10. [The Dashboard](#-the-dashboard)
11. [Design System](#-design-system)
12. [How to Run](#-how-to-run)
13. [Project Structure](#-project-structure)
14. [Suggested PPT Flow](#-suggested-ppt-flow-for-the-presentation)
15. [Future Scope](#-future-scope)

---

## 🔴 The Problem

Cities like Delhi face a compounding environmental crisis:

- **Urban Heat Islands** — concrete and built-up areas trap heat, pushing local temperatures several degrees above surrounding areas.
- **Canopy Deficit** — tree cover is unevenly distributed; dense, vulnerable neighbourhoods often have the *least* greenery.
- **Blind spending** — plantation drives are often done without data, so money and effort don't go where impact is highest.

Planners lack a fast, objective way to answer: **"Where exactly should we plant trees, how many, and what will it achieve?"**

---

## 🟢 Our Solution

CanopyAI answers that question automatically. It combines:

- **Computer Vision** — a deep-learning segmentation model that classifies every pixel of a satellite image into land-cover types (canopy, built-up, cropland, bare).
- **Geospatial Analysis** — overlays the canopy map with vegetation, temperature, population and vulnerability data, aggregated to **250 Delhi municipal wards**.
- **Decision Science** — a scoring + optimisation layer that ranks wards by need and allocates trees within a budget, estimating cost, carbon capture and cooling benefit.
- **Interactive Visualisation** — a web dashboard with live GIS maps, rankings, charts and downloadable reports.

---

## ⭐ Key Features

| Feature | Description |
|---|---|
| 🛰️ **AI Canopy Mapping** | Pixel-level land-cover segmentation from satellite imagery |
| 🗺️ **Interactive GIS Map** | Leaflet-based map with ward boundaries, canopy overlays & priority colours |
| 📊 **Ward Priority Ranking** | All 250 wards scored & ranked by tree-planting urgency |
| 🌡️ **Impact Scoring** | Combines canopy deficit, heat, vegetation & vulnerability into one index |
| 💰 **Budget Optimisation** | Allocates trees per ward under a cost constraint for maximum impact |
| 📈 **Benefit Estimation** | Projects trees needed, cost (₹), CO₂ captured & temperature reduction |
| 📄 **Reports & Downloads** | Exportable GeoTIFFs, CSVs, GeoJSON & PDF summaries |

---

## ⚙️ How It Works — The 4-Stage Pipeline

When a user uploads a satellite image and clicks **Predict**, the backend runs four engines in sequence:

### 1️⃣ AI Engine — *"What's on the ground?"*
Loads the trained **SegFormer** model, tiles the large satellite raster into patches, runs inference on each, and stitches the results back into a full **canopy/land-cover map** exported as a GeoTIFF.
`backend/ai_engine/` → `loader → tiler → predictor → stitcher → exporter`

### 2️⃣ Impact Engine — *"Where is the need greatest?"*
Aligns the canopy map with supporting layers (NDVI, land-surface temperature, vulnerability) and computes:
- **Plantability** (where trees *can* go)
- **Canopy deficit** (where cover is missing)
- **Benefit** and a combined **Impact Score** per area.
`backend/impact_engine/`

### 3️⃣ Ward Engine — *"Roll it up to decision units."*
Uses **zonal statistics** to aggregate pixel-level scores to each of the **250 municipal wards**, then ranks them.
`backend/ward_engine/` → `zonal_stats → ranking → exporter`

### 4️⃣ Recommendation Engine — *"What's the plan?"*
Computes the **Tree Planting Impact Score (TPIS)** per ward, then allocates trees under a budget and estimates outcomes:
- Trees needed · Cost (₹) · CO₂ absorbed (10-yr) · Temperature reduction
- Models for **carbon**, **cooling**, **water feasibility** and a **budget optimiser**.
`backend/recommendation_engine/`

---

## 🏗 System Architecture

```mermaid
flowchart TD
    A[Satellite Image Upload] --> B[AI Engine<br/>SegFormer Segmentation]
    B --> C[Impact Engine<br/>Plantability + Deficit + Benefit]
    C --> D[Ward Engine<br/>Zonal Stats + Ranking]
    D --> E[Recommendation Engine<br/>TPIS + Budget Optimiser]
    E --> F[(Outputs<br/>GeoTIFF · CSV · GeoJSON · JSON)]
    F --> G[FastAPI REST API]
    G --> H[React Dashboard<br/>Maps · Rankings · Charts · Reports]
```

**Data flow:** Satellite raster → AI segmentation → geospatial scoring → ward aggregation → optimised recommendations → served via REST API → visualised in the browser.

---

## 🧠 The AI Model & Results

- **Model:** SegFormer (transformer-based semantic segmentation) — `CanopySegFormer`
- **Task:** 4-class land-cover segmentation
- **Classes:** `Bare / Other` · `Canopy` · `Built-up` · `Cropland`
- **Checkpoint:** `checkpoints/best_model.pth`
- **Inference:** GPU-accelerated (CUDA) with CPU fallback; tiled + batched for large images

### 📏 Model Performance

Accuracy on land the model has never seen, measured on a **spatial split**
(`scripts/train_spatial.py`): the Delhi scene is cut into 10 km blocks and whole
blocks are used for training (522 tiles), choosing the checkpoint (121) or
testing (205). Tiles that cross a block border are dropped, so no test pixel is
ever seen in training.

| Metric (test blocks) | **Original recipe** | Tree-weighted recipe | Deployed model on the same blocks* |
|---|---|---|---|
| Pixel accuracy | **82.2%** | 81.7% | 88.6% |
| Macro F1 | **0.807** | 0.805 | 0.875 |
| Mean IoU | **0.681** | 0.679 | 0.781 |
| Tree IoU | **0.538** | 0.530 | 0.641 |

The first column is the expected accuracy on new areas. *The deployed
checkpoint (`checkpoints/best_model.pth`) uses the original recipe on a random
split of more tiles, which included most test-block pixels, so its column is
not a fair test. The tree-weighted recipe (class-weighted loss, flips and
rotations) did not beat the original on unseen blocks, so it is not used.
Labels are ESA WorldCover classes, so the scores measure agreement with
WorldCover. All blocks come from one scene and season; another city or year
can score lower.

Reproduce:

```bash
python scripts/train_spatial.py --recipe baseline --epochs 30
python scripts/train_spatial.py --recipe improved --epochs 30
python scripts/train_spatial.py --score-checkpoint checkpoints/best_model.random_split.pth
python scripts/write_model_evaluation.py --recipe baseline   # -> outputs/model_evaluation.json
```

### 🌍 Sample Land-Cover Breakdown (analysed region)

| Class | Coverage |
|---|---|
| Bare / Other | 53.26% |
| Built-up | 21.21% |
| Cropland | 16.76% |
| **Canopy** | **8.77%** ⚠️ |

> The low **8.77% canopy cover** is exactly the gap CanopyAI helps close.

### 📊 Ward Analysis (sample run)
- **Wards analysed:** 250
- **Highest priority score:** 88.52 · **Average:** 58.27
- **Top-ranked ward:** *Bazar Sita Ram*

---

## 🛠 Tech Stack

**AI / Backend**
- Python 3.11 · **PyTorch** (SegFormer) · **FastAPI** (REST API)
- **Rasterio / GeoPandas** (geospatial) · NumPy · Pandas
- Uvicorn (ASGI server)

**Frontend**
- **React 19** + **Vite 8** · **Tailwind CSS 4**
- **Leaflet** + `georaster-layer-for-leaflet` (GIS maps)
- **Recharts** (data viz) · Framer Motion · Axios · jsPDF · Lucide/Material Symbols icons

---

## 🗂 Data Inputs

CanopyAI fuses multiple geospatial layers (Delhi MCD region):

| Layer | Purpose |
|---|---|
| 13-band satellite imagery | Model input for segmentation |
| **NDVI** (vegetation index) | Greenness / vegetation health |
| **LST** (land-surface temperature) | Heat-island detection |
| Rainfall | Water availability context |
| WorldCover (4-class) | Land-cover reference |
| Vulnerability score | Six ward indicators: population and JJ density, JJ area, groundwater depth, illiteracy, no piped water (Census 2011, see `docs/SCORING_METHODOLOGY.md`) |
| MCD ward boundaries (GeoJSON) | 250 wards for aggregation |

### Key Model Assumptions (`backend/config.py`)
- Cost per tree: **₹200**; CO₂ per tree at maturity: **25 kg/yr**
- Cooling: fitted per run from ward **land surface temperature vs canopy share** (20 m² crown per tree, capped at 2 °C); falls back to **0.10 °C per 1,000 trees** when the fit is not usable
- Tree count per ward is capped by **plantable space**: bare land + half of cropland, minus OpenStreetMap roads, airports, railways, water and other land that cannot take trees, at **1 tree per 25 m²**
- What open land cannot hold goes to **street trees** along road verges: 1 per 10 m on 25% of the verge, ₹1,000 guard each
- **Native species** per ward for open land and streets, chosen by water supply, heat, Ridge terrain and site
- **Absolute need score** on fixed ranges (surface temperature 30–50 °C, canopy, NDVI), comparable between runs and cities
- Phased plan: **80%** sapling survival, care **₹60/tree/yr** for **3 years** after planting

**One Priority score.** Every page ranks wards by the same 0–100 Priority score
(`Composite_Score`), built from the impact raster whose benefit weights are
heat 35% · canopy deficit 30% · vulnerability 20% · vegetation deficit 15%.
Priority classes are relative to the run: top 10% of wards **Very high**, next
20% **High**, next 30% **Medium**, the rest **Low**. Each run tests ±10% on every
weight and reports how many of the top 20 wards stay (`outputs/sensitivity.json`,
Reports page). See [docs/SCORING_METHODOLOGY.md](docs/SCORING_METHODOLOGY.md).

---

## 📦 Outputs Produced

Each pipeline run writes to `outputs/`:

- **Rasters (GeoTIFF):** `canopy_prediction.tif`, `canopy_deficit.tif`, `plantability.tif`, `impact_score.tif`, `benefit.tif`
- **Ward data:** `ward_rankings.geojson`, `ward_rankings.csv`, `top25_wards.csv`
- **Recommendations:** `final_recommendations.csv`, `optimized_plan.csv`, `top10_recommendations.json`
- **Reports:** `evaluation_report.txt`, `area_statistics.txt`, `summary_report.json`
- **Visuals:** `prediction_colored.png`, `comparison.png`

---

## 🖥 The Dashboard

A single-page React app with 9 sections (routes in `frontend/src/App.jsx`):

| Page | What it shows |
|---|---|
| **Dashboard** | KPI cards, map preview, AI summary, analytics charts |
| **Upload** | Satellite image upload → triggers the pipeline |
| **Analysis** | Pipeline status & land-cover breakdown |
| **Map Viewer** | Full interactive GIS map with ward + prediction layers |
| **Ranking** | Ward priority ranking table & cards |
| **Recommendations** | Per-ward tree plans (trees, cost, CO₂, priority) |
| **Planner** | Budget optimiser with custom weights and water check, plus a multi-year phased plan with survival and care costs |
| **Reports** | Holdout model accuracy, weight sensitivity, cooling fit, charts, PDF export |
| **Downloads** | Download all generated outputs |
| **Settings** | App configuration |

---

## 🎨 Design System

CanopyAI uses a clean **light, nature-inspired theme** with a centralised token system (`frontend/src/styles/globals.css`):

- **Brand greens:** `#002d1c` / `#07472e` (primary), `#1b4332` / `#3e6752` (secondary)
- **Surfaces:** `#fcf9f8` background, `#ffffff` cards
- **Priority / risk scale:** Very High `#ba1a1a` → High `#f48c24` → Medium `#eab552` → Low `#7fa38f` → Very Low `#3e6752`
- **Typography:** system sans-serif stack + Google **Material Symbols** icons

---

## 🚀 How to Run

### Prerequisites
- Python 3.11 + virtualenv · Node.js 18+ · (GPU optional, CPU works)
- The trained checkpoint at `checkpoints/best_model.pth` (in git)
- The Delhi input rasters in `data/` (not in git, ~315 MB). Download them once:

```powershell
.\.venv311\Scripts\python.exe scripts\download_data.py
```

The script fetches the files from the repository's `data-v1` GitHub Release
and checks each SHA-256; files already present are skipped. To use another
host, pass `--base-url` or set `CANOPY_DATA_URL`.

| File | Size |
|---|---|
| `13-band_satellite.tif` | 244 MB |
| `mcd_ndvi_2022_2023.tif` | 63 MB |
| `mcd_lst_2022_2023.tif` | 5.1 MB |
| `mcd_worldcover_4cls.tif` | 1.2 MB |
| `mcd_vulnerability_score.tif` | 0.1 MB |
| `mcd_rainfall_2022_2023.tif` | 2 KB |

The first pipeline run also downloads OpenStreetMap roads for the map area
and land use (about 60 Overpass requests in all, cached in `data/cache/`). Set
`CANOPY_OSM_ROADS=0` to skip both.

### Original Delhi workflow

Backend terminal:
```powershell
cd "C:\Users\shrav\Documents\ASEP GRP4 PRO\CanopyAI"
.\.venv311\Scripts\Activate.ps1
python -m uvicorn backend.api.main:app --reload --port 8000
```

Frontend terminal:
```powershell
cd "C:\Users\shrav\Documents\ASEP GRP4 PRO\CanopyAI\frontend"
npm install
npm run dev -- --port 5174
```

Open `http://localhost:5174`. This workflow uploads one satellite raster and uses the saved Delhi support layers.

### Separate multi-input workflow

The separate project accepts satellite, NDVI, LST, rainfall, vulnerability, and ward-boundary files for one city at a time.

Backend terminal:
```powershell
cd "C:\Users\shrav\Documents\ASEP GRP4 PRO\CanopyAI_upload_workflow"
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.runtime.txt
python -m uvicorn backend.api.main:app --reload --port 8001
```

Frontend terminal:
```powershell
cd "C:\Users\shrav\Documents\ASEP GRP4 PRO\CanopyAI_upload_workflow\frontend"
npm install
$env:VITE_API_BASE_URL="http://127.0.0.1:8001"
npm run dev -- --port 5175
```

Open `http://localhost:5175/upload`.

### Key API Endpoints
`POST /upload` · `POST /predict` · `GET /dashboard` · `GET /statistics` · `GET /recommendations` · `GET /ward-rankings` · `GET /pipeline-status` · `GET /health`

**Upload format.** The model was trained on `data/13-band_satellite.tif`, so uploads must use the same layout: 13 bands in the order **B01, B02, B03, B04, B05, B06, B07, B08, B8A, B09, B11, B12, SCL**. There is no B10. Values are Sentinel-2 L2A DN *with* the +1000 offset of processing baseline ≥ 04.00 (reflectance = (DN − 1000) / 10000). Band 13 is the scene classification (codes 0–11). `/upload` rejects files whose band names or band 13 show another layout. `/fetch-city-imagery` writes this format itself.

### API access control
`POST /upload`, `POST /predict`, `POST /fetch-city-imagery` and `POST /report/generate` change data or use heavy compute, so they are protected. Read-only endpoints stay open.

- **Local development (default):** leave `CANOPY_API_KEY` unset. The protected endpoints then accept requests from this machine only (`127.0.0.1` / `::1`); nothing else to configure.
- **Anywhere else (LAN, server, behind a reverse proxy):** set a long random key for the backend, in `.env` or the environment:
  ```powershell
  $env:CANOPY_API_KEY = -join ((48..57 + 97..122) | Get-Random -Count 40 | ForEach-Object { [char]$_ })
  ```
  and give the same value to the frontend before `npm run dev` / `npm run build`:
  ```powershell
  $env:VITE_CANOPY_API_KEY = $env:CANOPY_API_KEY
  ```
  Behind a proxy on the same host every request looks like `127.0.0.1`, so always set the key there.

The key is a shared secret, not per-user login: Vite embeds `VITE_*` values in the JavaScript bundle, so anyone who can open the frontend can read it. It keeps strangers on the network from triggering runs; it does not separate users.

### City imagery fetch limits
`POST /fetch-city-imagery` rejects oversized requests before any download, and stops runaway fetches. Defaults (override in `.env`):

| Setting | Default | Delhi uses |
|---|---|---|
| `CANOPY_FETCH_MAX_AREA_KM2` | 2,000 km² | 1,393 km² |
| `CANOPY_FETCH_MAX_BODY_MB` | 25 MB | ~9 MB |
| `CANOPY_FETCH_MAX_WARDS` | 2,000 | 250 |
| `CANOPY_FETCH_MAX_VERTICES` | 1,000,000 | ~320,000 |
| `CANOPY_FETCH_TIMEOUT_S` | 900 s overall (checked between steps) | 24 s for a 1 km² test patch |
| `CANOPY_FETCH_HTTP_TIMEOUT_S` | 60 s per network request | |
| `CANOPY_FETCH_MIN_COVERAGE` | 0.95 — share of the polygon the Sentinel-2 mosaic must cover | |
| `CANOPY_FETCH_SCENE_CANDIDATES` | 3 dates checked for cloud over the polygon | |
| `CANOPY_FETCH_WARN_AOI_CLOUD_PCT` | warn above 10 % cloud/shadow over the polygon | |
| `CANOPY_FETCH_WARN_LST_GAP_DAYS` | warn when Landsat LST is > 30 days from the Sentinel date | |
| `CANOPY_FETCH_MIN_LST_CLEAR` | 0.8 — cloud-free LST share sought before settling | |

Scenes: tiles from one Sentinel-2 pass are mosaicked, the date with least cloud over the polygon is used, and Landsat LST is cloud-masked and taken from the date closest to the Sentinel scene. Problems are returned as `warnings`.

Errors: 413 body too large, 422 invalid or oversized input, 504 timed out. A fetch downloads into a temporary folder and replaces `uploads/latest.tif` and its layers only when it fully succeeds; other files in `uploads/` are left alone.

---

### Running the tests

The test suite needs the dev requirements (runtime plus pytest):

```bash
pip install -r requirements.dev.txt
python -m pytest -q tests
```

Some tests read the latest pipeline outputs and skip themselves when `outputs/` has none.

## 📁 Project Structure

```
CanopyAI/
├── backend/
│   ├── ai_engine/              # SegFormer inference pipeline
│   ├── impact_engine/          # Plantability, deficit, benefit, impact score
│   ├── ward_engine/            # Zonal stats + ward ranking
│   ├── recommendation_engine/  # TPIS, budget optimiser, carbon/cooling models
│   ├── api/                    # FastAPI routes, services, schemas
│   └── config.py               # Cost/CO₂/weights configuration
├── frontend/                   # React + Vite dashboard
│   └── src/{pages,components,services,styles}
├── src/models/segformer.py     # Model architecture
├── checkpoints/                # Trained weights
├── data/                       # Input rasters & ward boundaries
└── outputs/                    # Generated maps, CSVs, reports
```

---

## 🎤 Suggested PPT Flow (for the presentation)

A ready-made slide order — one section ≈ one slide:

1. **Title** — CanopyAI + one-line pitch + team names
2. **The Problem** — urban heat, canopy deficit, blind plantation spending (use the *53% bare vs 8.77% canopy* stat)
3. **Our Solution** — the one-line flow diagram
4. **Live Demo / Screenshots** — dashboard, GIS map, ranking page
5. **How It Works** — the 4-stage pipeline (use the architecture diagram)
6. **The AI Model** — SegFormer + the 4 classes + a before/after prediction image (`comparison.png`)
7. **Results** — accuracy on held-out 10 km blocks (**82.2% accuracy**, F1 0.81, mIoU 0.68, tree IoU 0.54) and why it is lower than the 88.7% random-split validation score
8. **Ward Ranking & Recommendations** — top wards, the one Priority score and its weight sensitivity, cost/CO₂/cooling estimates, the multi-year plan
9. **Tech Stack** — logos: PyTorch, FastAPI, React, Leaflet
10. **Impact & Future Scope** — scalability to other cities, real-time monitoring
11. **Thank You / Q&A**

**💡 Talking-point highlights for slides:**
- *"93% pixel accuracy on pixels the model never trained on"* — headline number, with the caveat.
- *"Only 8.77% canopy cover"* — the shocking stat that frames the problem.
- *"250 wards ranked automatically"* — scale.
- *"₹, CO₂ and °C estimates per ward"* — turns AI into actionable, budgeted decisions.
- *"Upload → Predict → Plan in one click"* — the demo wow-factor.

**📷 Best visuals to drop into slides** (from `outputs/`):
- `prediction_colored.png` / `full_segmentation_visualization.png` — the AI canopy map
- `comparison.png` — satellite vs. prediction side-by-side
- Dashboard & Map Viewer screenshots from the running app

---

## 🔮 Future Scope
- Real-time canopy monitoring with periodic satellite passes
- Extend beyond Delhi to any city with ward boundaries
- Species recommendation & survival modelling
- Integration with municipal GIS & budgeting systems
- Mobile app for on-ground plantation tracking

---

## 👥 Team
*ASEP Group 4 — CanopyAI*
Add team member names, roles, and guide/mentor here.

---

<div align="center">

**CanopyAI** — *Turning satellite pixels into greener, cooler cities.* 🌳

</div>
