# CanopyAI: Team Presentation Brief

## One-minute project explanation

CanopyAI is an urban tree-canopy analysis and plantation-planning system. It takes multi-spectral satellite imagery, identifies canopy and other land-cover classes, combines environmental stress with social vulnerability, and ranks municipal wards for tree planting.

The key result is not only a canopy map. The system answers: **which wards should be prioritised for planting, and why?**

## Our contribution

We do not claim to invent the SegFormer foundation architecture. Our contribution is the complete, explainable methodology built around it:

1. We adapt SegFormer from ordinary three-channel RGB input to 13-band Sentinel-2 imagery.
2. We create training masks from ESA WorldCover, avoiding manual pixel annotation.
3. We tile and stitch large georeferenced images so the model can create a full city-scale canopy map.
4. We combine canopy, vegetation, heat, and social vulnerability into a transparent ward-level Tree Planting Impact Score (TPIS).
5. We turn the score into maps, ward rankings, plantation recommendations, and downloadable reports.

Use this sentence in the presentation:

> A ready-made segmentation model only creates a land-cover map. Our contribution converts that map into an explainable, equity-aware plantation decision system.

## Objective 1: vegetation and temperature pipeline

### What it does

- Sentinel-2 imagery provides the vegetation layer at 10 m resolution.
- NDVI is calculated using:

  `NDVI = (NIR - Red) / (NIR + Red)`

- Landsat surface-temperature data provides the land-surface-temperature layer at 30 m resolution.
- The layers are clipped and spatially aligned before scoring.

### Why it matters

Low vegetation alone does not always mean the highest plantation need. A location with low vegetation **and** high surface temperature has a stronger cooling need.

### What to say

> We use vegetation and heat together. NDVI identifies green deficit, while LST identifies urban heat stress. Combining them makes the recommendation more meaningful than a canopy-only map.

## Objective 2: canopy segmentation without manual annotation

### What it does

- The model classifies each pixel into four classes: bare/other, canopy, built-up, and cropland.
- The model uses 13 Sentinel-2 bands, including NIR, red-edge, and SWIR information.
- ESA WorldCover is remapped into four project classes and used as weak supervision for model training.
- Large GeoTIFFs are split into overlapping 256 x 256 tiles.
- Tile predictions are stitched using overlap weighting to reduce seams.
- The pipeline exports canopy/land-cover, confidence, and uncertainty rasters.

### Why 13 bands matter

Trees, soil, roads, roofs, and cropland can look similar in a normal RGB image. NIR, red-edge, and SWIR bands carry spectral information that improves separation of vegetation from built-up and bare surfaces.

### What to say

> We did not simply call a ready-made model on an image. We adapted SegFormer for 13-band satellite input, created weak labels from WorldCover, and built the geospatial tiling and stitching pipeline needed for city-scale inference.

## Objective 3: Urban Vulnerability Index (UVI)

### Intended indicators

- population density
- slum-household density
- illiteracy rate
- households without piped-water access

### Method

Each indicator is normalised to a 0-1 range. Protective indicators are reversed: lower literacy and lower piped-water access imply greater vulnerability. Indicators are then combined into a ward-level UVI.

Ward-level social data is rasterised across the ward for use with satellite layers. This is deliberate: the Census data is ward-level, so the project does not claim false household-level precision.

### Current-data limitation

The available Delhi demo contains population and slum information, but complete ward-level literacy, total-household, and piped-water values are needed to compute the full four-indicator UVI for Delhi. The code and multi-input workflow support a vulnerability raster when this complete data is available.

### What to say

> Our framework is equity-aware. It does not prioritise only hot or bare wards; it also considers which communities are more vulnerable to environmental stress.

## Objective 4: Tree Planting Impact Score (TPIS)

### Formula

```text
TPIS = 0.35 x Heat Stress
     + 0.30 x Canopy Deficit
     + 0.20 x Urban Vulnerability
     + 0.15 x Vegetation Deficit
```

All inputs are normalised before combination. Higher TPIS means greater expected benefit and urgency for plantation.

### Why the score is useful

- It is transparent: every score has visible components.
- It is spatial: pixel-level layers are aggregated to wards.
- It is actionable: wards can be ranked and linked to tree/cost recommendations.

### What to say

> TPIS is not a black box. For each high-priority ward, we can explain whether the reason is heat, missing canopy, low vegetation, social vulnerability, or a combination of these factors.

## End-to-end flow

```text
13-band satellite raster
        -> SegFormer canopy prediction
        -> NDVI + LST + vulnerability layers
        -> plantability and canopy deficit
        -> TPIS raster
        -> ward-level zonal statistics and ranking
        -> plantation recommendations and dashboard
```

## What to demo tomorrow

Use the original Delhi dashboard as the main live demo because it is the established workflow.

1. Open the dashboard and state the problem: heat, uneven canopy, and limited plantation budgets.
2. Open the Upload page and show a 13-band satellite raster input.
3. Show the canopy map and explain the four land-cover classes.
4. Show the impact/priority map and ward ranking.
5. Open recommendations and explain that top wards are selected because of their combined TPIS factors.
6. Show the separate six-input upload page as the extension for another city. It explicitly accepts satellite, NDVI, LST, rainfall, vulnerability, and ward boundaries, preventing Delhi support layers from being reused for a different city.

## Important distinction: old and new workflows

| Workflow | Purpose | Inputs |
|---|---|---|
| Original Delhi workflow | Stable live demonstration | Satellite raster; saved Delhi support layers are used in the background |
| Multi-input workflow | General city scenario workflow | Satellite, NDVI, LST, rainfall, vulnerability, and ward GeoJSON uploaded together |

## Likely viva questions

### Did you create SegFormer?

No. SegFormer is a pretrained/open-source architecture. Our work adapts it for 13-band Sentinel-2 data and integrates it into an urban plantation-planning pipeline.

### Why not use only NDVI?

NDVI measures vegetation condition, but it does not directly identify built-up, bare, cropland, and canopy classes. Segmentation gives land-cover context; LST and UVI add heat and social need.

### Why use WorldCover labels?

Manual annotation of satellite pixels is expensive and slow. WorldCover provides global land-cover labels that can be remapped into the project classes, making training scalable. They are weak labels, so model predictions should still be validated against local reference data when available.

### Why are weights 0.35, 0.30, 0.20, and 0.15?

They are explicit expert-MCDA weights. Heat and canopy deficit receive the largest weight because the project targets cooling and canopy improvement. The weights are visible, auditable, and can be tested through sensitivity analysis.

### Can it work for Pune or another city?

Yes, if matching local inputs are supplied: 13-band satellite raster, NDVI, LST, rainfall, vulnerability, and ward boundaries. The multi-input workflow prevents a new city from using Delhi background layers.

### What are the main limitations?

- Model accuracy can vary outside the training area.
- WorldCover labels are weak labels, not manual ground truth.
- Complete Census indicators are needed for the full UVI.
- Recommendations are decision-support outputs and should be validated with local field, water, and infrastructure data before implementation.

## Closing statement

> CanopyAI transforms satellite imagery into a transparent planning workflow: it identifies canopy gaps, measures environmental and social need, and prioritises wards where tree planting can create the greatest benefit.
