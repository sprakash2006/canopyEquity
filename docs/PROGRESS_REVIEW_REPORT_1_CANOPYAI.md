# Progress Review Report 1

**Project Title:** CanopyAI – AI-Powered Urban Tree Canopy Analysis and Plantation Planning  
**Group No.:** ASEP Group 4  
**Review No.:** 1  
**Date:** ____________________

## 1. Initial Work

Initially, our team proposed CanopyAI as a system to identify urban tree-canopy gaps and recommend plantation locations in Delhi. The original idea was to use satellite imagery to map green cover, calculate environmental stress, rank wards, and present the result on a dashboard.

We researched satellite imagery, Sentinel-2 bands, NDVI, land-surface temperature, semantic segmentation, municipal ward boundaries, Census indicators, and plantation-planning approaches. The initial technical plan included a canopy segmentation model, geospatial analysis, ward ranking, and a budget-aware recommendation system.

## 2. Approach Refined After Further Research

After studying the problem in greater depth, we refined the approach without changing the main objective. We found that a canopy map alone cannot answer where plantations should be prioritised. A ward with low canopy may not be the most urgent ward if it has lower heat stress or lower social vulnerability.

Therefore, the current system uses a transparent multi-criteria decision framework. The segmentation model identifies land cover and canopy, while the final plantation priority is calculated from four factors:

- heat stress from land-surface temperature;
- canopy deficit from AI land-cover prediction;
- vegetation deficit from NDVI; and
- ward-level urban vulnerability from Census-derived indicators.

This refinement makes the output explainable. Instead of only saying that an area lacks trees, the system can explain whether a ward is prioritised because of heat, low canopy, low vegetation, social vulnerability, or a combination of these factors.

## 3. Current Architecture

![CanopyAI horizontal workflow](assets/canopyai_workflow.svg)

```mermaid
flowchart LR
    A[13-band Sentinel-2<br/>satellite raster] --> B[SegFormer<br/>land-cover segmentation]
    B --> C[Canopy prediction<br/>confidence and uncertainty]
    D[NDVI, LST, rainfall<br/>and vulnerability layers] --> E[Plantability, canopy deficit<br/>and TPIS generation]
    C --> E
    E --> F[Ward-wise zonal statistics<br/>and priority ranking]
    F --> G[Plantation recommendations<br/>dashboard and reports]
```

The system uses a FastAPI backend for the analysis pipeline and a React dashboard for maps, rankings, recommendations, downloads, and reports.

## 4. Work Completed

1. Prepared the Sentinel-2 satellite input workflow using 13 spectral bands.
2. Implemented a SegFormer semantic-segmentation pipeline for four classes: bare/other, canopy, built-up, and cropland.
3. Adapted the SegFormer input layer from standard RGB input to 13-band Sentinel-2 imagery.
4. Prepared weak training labels by remapping ESA WorldCover, reducing the need for manual pixel annotation.
5. Implemented large-raster tiling, batched model inference, overlap-weighted stitching, and GeoTIFF export.
6. Generated NDVI vegetation layers and integrated land-surface-temperature, rainfall, and vulnerability layers.
7. Implemented plantability, canopy-deficit, benefit, and impact-score layers.
8. Implemented ward-wise zonal statistics, ward ranking, GeoJSON/CSV exports, and dashboard data generation.
9. Implemented the transparent Tree Planting Impact Score (TPIS):

   ```text
   TPIS = 0.35 × Heat Stress
        + 0.30 × Canopy Deficit
        + 0.20 × Urban Vulnerability
        + 0.15 × Vegetation Deficit
   ```

10. Implemented tree-planting recommendations with estimated trees, budget, carbon benefit, and cooling benefit.
11. Developed the interactive React dashboard with GIS map layers, ward rankings, recommendations, reports, downloads, and pipeline status.
12. Developed a separate multi-input workflow where satellite imagery, NDVI, LST, rainfall, vulnerability, and ward boundaries are uploaded together. This prevents a new city analysis from accidentally using saved Delhi support layers.

## 5. Current Progress

The main CanopyAI pipeline is functional for the Delhi study area. It accepts a 13-band satellite raster, produces a land-cover/canopy prediction, generates impact layers, aggregates results to wards, and produces recommendations in the dashboard.

The trained SegFormer model has achieved the following recorded evaluation results on the project data:

- Pixel accuracy: **88.71%**
- Precision: **87.33%**
- Recall: **87.04%**
- F1 score: **0.8717**
- Mean IoU: **0.7772**

The project has completed the core AI, geospatial analysis, ward ranking, recommendation, backend, and dashboard components. The current system demonstrates the full path from satellite input to ward-level plantation planning.

## 6. Future Work

The next phase will focus on:

1. Adding complete ward-level Census indicators for literacy, total households, and piped-water access to calculate the full four-indicator Urban Vulnerability Index.
2. Validating the segmentation model with additional local ground-truth data and imagery from other cities.
3. Testing the multi-input workflow on Pune and other city datasets.
4. Strengthening water/irrigation feasibility checks using verified municipal infrastructure data.
5. Comparing budget optimisation with simple ranking under the same budget.
6. Performing sensitivity analysis on TPIS weights and documenting the effect on ward rankings.
7. Improving performance, expanding data coverage, and conducting field-level validation before real deployment.

## 7. Overall Status

CanopyAI has progressed from an initial canopy-mapping concept to a working AI and geospatial decision-support system. The project now combines multi-spectral satellite segmentation, environmental indicators, ward-level social vulnerability, and transparent scoring to prioritise plantation locations.

The main objective remains unchanged: to support data-driven urban greening. The remaining work is focused on broader validation, complete social-data integration, cross-city testing, and refinement of the final recommendation workflow.

**Signature of Guide:** ______________________________
