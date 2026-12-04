# Scoring methodology

The benefit model currently combines normalized heat (0.35), canopy deficit
(0.30), vulnerability (0.20), and vegetation deficit (0.15). Plantability is
derived from categorical land cover and rainfall-based water scoring. Impact
uses a spatially smoothed geometric combination of benefit and plantability,
then is displayed on a 0–100 scale.

These are expert-guided implementation weights, not learned AI weights, and
no externally validated coefficients exist yet. Each run measures how much the
ranking depends on them (see *Weight sensitivity* below).

## One Priority score

Every page and export ranks wards by one number, the **Priority score**
(`Composite_Score`, 0–100). Per ward it combines the impact raster's
mean (60%), max (20%), median (10%) and plantable pixel count (10%), then
scales across this run's wards. The Recommendations order (`Final_Rank`),
the budget plan and the phased plan all follow it. The earlier blended
`Final_Score` and the separate TPIS ranking are gone; the Planner still lets
a user move the four benefit weights, and at the default weights its score is
exactly the Priority score.

## Priority classes are relative

Classes come from each run's own ranking, not fixed cut-offs, so a city whose
scores are all low still gets a usable split:

| Class | Wards |
|---|---|
| Very high | top 10% |
| High | next 20% |
| Medium | next 30% |
| Low | the rest, and every ward scoring 0 |

Tied wards share a class (`WardRanking.priority_classes`).

## Weight sensitivity

`backend/ward_engine/sensitivity.py` moves each of the four weights by ±10%
(the other three rescaled so the weights still sum to 1), re-scores every ward
from its mean factor values for this run (`Factor_Heat` …), and compares the new top
20 with the original. `outputs/sensitivity.json` holds, for all eight
scenarios, how many top-20 wards stay, the Spearman rank correlation over all
wards, the largest rank shift inside the top 20 and which wards enter or
leave. The Reports page shows it.

A re-scored ward is its Priority score × (factor mix at new weights ÷ mix at
default weights). This keeps the ward-level aggregation (mean/max/median/
coverage) and only changes the factor balance; it is not a full re-run of the
pixel model.

## Cooling estimate

`backend/recommendation_engine/cooling_model.py` fits ward mean land surface
temperature (°C) against ward canopy share by least squares. Planting adds
canopy share = trees × 20 m² crown ÷ ward area (no more than the ward's
non-canopy share), and cooling = −slope × added share, capped at 2 °C. The fit
is used only with at least 10 wards, varying canopy and a negative slope;
otherwise the fixed 0.10 °C per 1,000 trees is used and the run reports a
warning. `outputs/cooling_model.json` holds slope, intercept, r² and n.

This is a cross-sectional association between wards, not a causal effect,
and LST is surface temperature, not air temperature.

## Plantable space

At 10 m, roads, airport aprons and railway yards often look like bare
ground. When `CANOPY_OSM_ROADS=1` (the default) the ward engine downloads two
OpenStreetMap layers for the map area (cached in `data/cache/`):

- **Roads** (`osm_roads.py`): drivable highways, buffered by a typical width
  for their class (7–20 m), removed from plantable land.
- **Land use** (`osm_landuse.py`): airports, railways, water, military
  land, cemeteries, landfills and reservoirs are removed. Parks, gardens,
  playgrounds, forests and school, college, university and hospital grounds
  are flagged as public land, where planting is easiest to arrange.

Plantable area = bare land + 50% of cropland (`CROPLAND_PLANTABLE_SHARE`)
after those removals. Columns: `Plantable_Area_Raw_m2` (before),
`Plantable_Area_m2` (after), `Plantable_Public_Area_m2`. Open land holds one
tree per 25 m² (`Tree_Capacity`). Buildings are not downloaded: at 10 m they
are already the built-up class. If OpenStreetMap cannot be reached the run
continues without the masks and says so.

## Street trees

Wards whose open land cannot hold the trees the allocation formula asks for
plant the rest along road verges. The verge is the strip of pixels beside a
road that is not already tree, water or excluded land (`Street_Verge_m`, both
sides counted). Capacity = verge length × 25% usable (driveways, shopfronts,
utilities) ÷ 10 m spacing (`Street_Tree_Capacity`). `Ground_Trees` +
`Street_Trees` = `Recommended_Trees`. Each street tree also costs a ₹1,000
guard. All three values are assumptions in `backend/config.py`.

## Species

`backend/recommendation_engine/species_recommender.py` holds a catalogue of
17 trees native to, or long established in, the Delhi region, with coarse
traits (water need, heat tolerance, crown size, sites). Per ward it picks
three for open land and, when the ward has street trees, three for streets:
species needing more water than the ward's `Water_Class` allows are dropped;
Ridge wards (`ridge_frac` ≥ 0.10) favour dry-scrub Ridge species; the hottest
third of wards favour heat-tolerant species; large crowns score higher on
open land, medium crowns on streets; species whose water need matches the
supply score higher (medium-water species where water is plentiful, as Delhi
is semi-arid; moist-soil species such as Kadamb lose a point); at most one
species per genus. Invasive Vilayati kikar
and thirsty Eucalyptus are excluded. This is guidance from traits, not a site
survey: confirm with the Delhi Forest Department or civic horticulture.

## Absolute need score

The Priority score is relative to each run, so it cannot compare cities or
years. `Absolute_Need_Score` (0–100, `backend/ward_engine/absolute_score.py`)
uses fixed ranges instead: land surface temperature 30 °C → 0 and 50 °C → 1,
canopy deficit 1 − canopy share, NDVI 0.6 → 0 and 0 → 1, with the benefit
weights (heat 0.35, canopy 0.30, vegetation 0.15, rescaled to sum 1).
Vulnerability is left out because the Census index is relative to each
city's wards. The city mean is in `summary_report.json` and on the Run
history page. It is comparable when the inputs are: the same season of
temperature data and the same land-cover model.

## Multi-year phased plan

`backend/recommendation_engine/phasing.py` spreads planting over years with
one budget per year. Each year first pays care (₹60 per surviving tree per
year, for the 3 years after planting), then plants wards in Priority-score
order at each ward's own cost per tree. 80% of saplings survive; losses are
not replanted. All four values are inputs on the Planner page.

## Scores are relative to each run

Every score CanopyAI shows is relative to the area analysed in that run:

| Stage | Scaling | Where |
|---|---|---|
| Input layers (NDVI, LST, rainfall, vulnerability) | 2nd–98th percentile of this run → 0–1 | `backend/impact_engine/normalize.py` |
| Impact score | 2nd–98th percentile over plantable pixels → 0–100 | `backend/impact_engine/impact_score.py` |
| Ward composite | min–max across this run's wards → 0–100 | `backend/ward_engine/ranking.py` |
| Fetched vulnerability index (UVI) | min–max across the supplied wards → 0–1 | `backend/imagery_fetcher/vulnerability.py` |

This is appropriate for the intended use, ranking places within one city. It
means a ward score of 80 in one run and 80 in another are not the same
amount of need, and two cities cannot be compared by their scores.

Each run writes `outputs/score_scales.json` (archived in
`outputs/runs/<run_id>/`) with the ranges used at every stage, in the inputs'
own units where possible (for example the LST range in °C that became 0 and
1). `summary_report.json` carries `"score_scale": "relative_to_this_run"`.

Making scores comparable across runs would need fixed reference ranges per
input (for example LST 20–50 °C) instead of per-run percentiles. That changes
every ranking and is a methodology decision that has not been taken.

## Census fields and the vulnerability index

`total_households`, `literate_population` and `households_piped_water_premises`
in `data/mcd_wards_master.geojson` come from the 2011 Census
(`data_scripts/24_census_2011_wards.py`; raw files in `data/census_2011/raw/`):

- **PCA TV** ward tables (NADA catalog 6281–6289): households, population,
  literates for the 272 DMC wards of 2011 (217 have urban population; the rest
  lay in census towns and villages).
- **HL-14** ward tables (NADA catalog 9388–9396): share of households with tap
  water and with a source within the premises. They are not crossed, so piped
  water at premises is taken as the smaller of the two shares (an upper bound;
  mean 76% of households). The lower bound, max(0, tap + premises − 1), is in
  the CSV as `piped_premises_share_low` (mean 64%).
- **2011 ward boundaries**: DataMeet `Municipal_Spatial_Data/Delhi`
  (CC BY-SA 2.5 India).

Counts are split onto the 2022 wards by area share, rates (persons per
household, literacy, piped share) are rebuilt from those counts, and the rates
are applied to each 2022 ward's population. 41 outer wards with under 1,000
DMC residents in 2011 use the Delhi-wide rates of all census towns and rural
areas (`census_rate_source` in `data/census_2011/ward_census_2022.csv`).
The DMC (11,034,555) and outside-DMC (5,385,232) populations add up exactly
to the 2022 wards' total. Census slum tables are published only at town
level, so `slum_households` is set to `jj_households`, the DUSIB count of
households in jhuggi-jhopri clusters (a lower bound on slum housing;
`slum_households_source` in the CSV).

`data_scripts/25_vulnerability_add_census.py` adds illiteracy and no piped
water to `data/mcd_vulnerability_score.tif`. Band 1 (the index) is now the
equal-weight mean of six percentile-ranked ward indicators: population
density, JJ household density, JJ area share, groundwater depth, illiteracy,
no piped water. It correlates 0.785 with the previous four-indicator index.
