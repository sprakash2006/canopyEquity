# Literature Review: CanopyAI

**Project:** CanopyAI — AI-Powered Urban Tree Canopy Analysis and Plantation Planning  
**Scope:** Objectives 1–4 for Mid-Semester Review

## Abstract

Urban tree planting is most useful when it is guided by both environmental need and social need. Satellite data can show vegetation and heat patterns across a city, but a vegetation map by itself does not identify which wards should receive priority. This literature review examines methods relevant to CanopyAI: satellite-derived vegetation and temperature indicators, multispectral tree-canopy segmentation, vulnerability-aware planning, and transparent multi-criteria prioritisation. The review is deliberately a **focused narrative review**, rather than a PRISMA systematic review: it discusses the papers that directly justify the current four objectives and avoids claims of a full database search or a formal meta-analysis. The literature supports an integrated workflow, but it also shows the need to state the limits of labels, spatial resolution, and local validation clearly.

## 1. Background and research need

Urbanisation replaces permeable and vegetated surfaces with built-up land. This can reduce tree cover and contribute to local heat exposure. Municipal planting programmes therefore need answers to two related questions: where is vegetation deficient, and where would additional canopy benefit people most?

Existing studies often address these questions separately. Remote-sensing studies map vegetation or land cover; urban-planning studies use social and environmental indicators to identify priority areas. CanopyAI combines these directions in one ward-level decision-support workflow. Its contribution is the integration of interpretable satellite, AI, and Census-derived indicators for a city dashboard. It does **not** claim to introduce a new foundation model or to replace field-based planning.

## 2. Satellite indicators for vegetation and heat (Objective 1)

### 2.1 Vegetation condition from Sentinel-2 NDVI

The Normalized Difference Vegetation Index (NDVI) is one of the most established satellite indicators of green vegetation. It is calculated as:

\[
NDVI = \frac{NIR - Red}{NIR + Red}
\]

where *NIR* is near-infrared reflectance and *Red* is red-band reflectance. Healthy vegetation generally reflects more near-infrared energy and absorbs red light, resulting in a higher NDVI value. Sentinel-2 is suitable for city-scale vegetation mapping because its visible, red-edge, and near-infrared bands are available at 10–20 m resolution. Helber *et al.* demonstrate the value of all 13 Sentinel-2 bands, although their EuroSAT work is a land-use/land-cover **scene-classification** benchmark rather than a canopy-segmentation study [1].

In CanopyAI, NDVI is used as a vegetation-deficit signal. It is not treated as direct proof of tree canopy: grass, crops, and other green cover can also have high NDVI. This is why the project combines NDVI with a separate canopy segmentation output.

### 2.2 Land-surface temperature

Land-surface temperature (LST) is a satellite estimate of the thermal state of the land surface, distinct from air temperature measured at a weather station. Thermal Landsat products are commonly used for urban heat studies because they offer a 30 m thermal grid. Onačillová *et al.* show that combining Landsat thermal information with Sentinel data can improve the spatial detail of LST products [2].

For CanopyAI, higher ward-level LST contributes to higher planting priority after values are normalised within the study area. The project should describe LST as a **heat-exposure proxy**, not a clinical or street-level air-temperature measurement. Cloud cover, acquisition date, season, emissivity assumptions, and the mismatch between satellite overpass time and daily heat exposure all affect interpretation.

## 3. Tree-canopy segmentation from multispectral imagery (Objective 2)

### 3.1 Why semantic segmentation is needed

NDVI identifies vegetation but cannot consistently distinguish trees from cropland, grass, or other vegetation. Semantic segmentation assigns a land-cover class to every pixel, allowing canopy percentage to be calculated by ward. Ulku *et al.* show that deep semantic segmentation can extract tree classes from multispectral imagery and provide a basis for tree-cover mapping [3]. Their work supports the use of multispectral information for this task; it does not guarantee that the same accuracy will transfer to every city or sensor condition.

### 3.2 SegFormer and CanopyAI's implementation

CanopyAI uses a SegFormer-based segmentation pipeline. SegFormer combines a hierarchical transformer encoder with a lightweight MLP decoder, an architecture designed for semantic segmentation [4]. The research contribution of this project is not the invention of SegFormer. It is the project-specific adaptation and reproducible pipeline around it:

- Sentinel-2's multi-band raster is prepared as model input rather than relying only on RGB imagery.
- ESA WorldCover labels are remapped to the project classes: canopy, built-up, bare/other, and cropland.
- Large rasters are tiled into 256 × 256 patches, predicted in batches, and stitched back to a georeferenced output.
- The predicted canopy class is aggregated to ward boundaries for decision-making.

ESA WorldCover is useful because it provides a global 10 m land-cover product [5]. However, when its classes are used as training labels, this is **weak supervision**: the model is trained to approximate the mapped label product and its errors may be learned as well. Therefore, CanopyAI's reported validation scores must be described as agreement with held-out WorldCover-derived masks, not as independently field-verified tree-canopy accuracy. A later phase should use local reference imagery, manually checked samples, and spatially separated validation areas.

## 4. Vulnerability-aware urban greening (Objective 3)

Tree planting decisions should consider distributional equity as well as biophysical conditions. Locke *et al.* proposed a framework that combines the need for urban tree canopy with the suitability of places for planting [6]. This is relevant to CanopyAI because a ward with low canopy is not automatically the most urgent or feasible planting location.

At a city-planning scale, Casisirano *et al.* combined remotely sensed and socio-environmental indicators in a GIS and Analytical Hierarchy Process approach to identify urban-tree planting priorities in the Philippines [7]. Their study illustrates the broader principle that temperature, existing tree cover, land cover, and population-related factors can be evaluated together.

CanopyAI defines an Urban Vulnerability Index (UVI) from ward-level Census indicators:

- population density;
- share of slum households;
- illiteracy rate; and
- households without piped-water access.

Each indicator is normalised to a comparable range and combined into a ward score. The exact choice of indicators and weights is a project design decision that must be documented and approved by the stakeholders; the cited literature supports vulnerability-aware prioritisation in principle, rather than proving that one universal UVI formula is correct. For the current Delhi demonstration, availability of all four input fields must be checked. If a field is missing, the dashboard should label the vulnerability layer as prepared/demo data rather than claim a fully live Census calculation.

## 5. Transparent tree-planting impact score (Objective 4)

The literature supports multi-criteria urban-greening decisions, but opaque composite indices are hard for planners to trust. CanopyAI therefore uses an explicit, adjustable Tree Planting Impact Score (TPIS):

\[
TPIS = 0.35H + 0.30C + 0.20V + 0.15G
\]

where:

- \(H\) = normalised heat stress from LST;
- \(C\) = canopy deficit from segmentation;
- \(V\) = ward vulnerability; and
- \(G\) = vegetation deficit derived from NDVI.

The default weights make heat and canopy deficit the largest components while retaining social vulnerability and vegetation condition. This is a transparent planning rule, not a claim that the weights are universally optimal. The dashboard must show the component scores and allow a user to change the weights, so that a planning authority can see why a ward is ranked highly and test policy preferences.

This approach connects the mapping work in Sections 2 and 3 to an actionable output. It also avoids treating model output as an automatic planting order: field feasibility, land ownership, utilities, water availability, and community consultation remain necessary before implementation.

## 6. Research gap and CanopyAI's contribution

The reviewed work establishes four connected ideas: multispectral data can measure vegetation and surface heat; semantic segmentation can distinguish tree canopy from other cover; equity-related indicators should influence urban greening; and GIS-based multi-criteria methods can rank candidate locations. The gap addressed by CanopyAI is the practical integration of these ideas into one transparent ward-level workflow.

CanopyAI contributes:

1. a repeatable pipeline from satellite raster to georeferenced canopy map;
2. separation of canopy deficit from general vegetation deficit;
3. integration of heat, canopy, vegetation, and vulnerability in an explainable ward score; and
4. a dashboard that exposes the component values rather than only a final rank.

The project should not claim the following at this stage unless new evidence is produced: field-validated canopy accuracy, a universally valid UVI, causal cooling benefits per planted tree, full uncertainty propagation into rankings, or a completed systematic review of a fixed paper corpus.

## 7. Alignment with the four objectives

| Objective | Literature support | CanopyAI implementation and honest scope |
|---|---|---|
| 1. Generate NDVI at 10 m and LST at 30 m | Sentinel-2 vegetation bands and Landsat thermal products support city-scale indicators [1], [2]. | NDVI is calculated from Sentinel bands. LST is used as a 30 m raster layer where Landsat processing is available. Both are environmental proxies. |
| 2. Train canopy segmentation without manual labels | Multispectral semantic segmentation supports pixel-level tree mapping [3], [4]. WorldCover offers 10 m land-cover labels [5]. | SegFormer is trained using remapped WorldCover masks. This avoids manual annotation but remains weakly supervised. |
| 3. Build ward vulnerability index | Need-and-suitability and equity-aware planning frameworks support combining social and environmental need [6], [7]. | UVI uses density, slum households, illiteracy, and piped-water access where the corresponding Census fields are available. |
| 4. Create weighted planting impact score | GIS multi-criteria prioritisation supports transparent combination of factors [6], [7]. | TPIS combines heat, canopy deficit, vulnerability, and vegetation deficit with visible, editable weights. |

## 8. Conclusion

The literature supports CanopyAI as a decision-support system that links urban tree-canopy mapping with heat and social-vulnerability considerations. The strongest presentation claim is that the project builds an explainable end-to-end workflow from satellite data to ward-level planting priorities. The system should be presented as a research prototype: its segmentation labels need local validation, its vulnerability calculation depends on complete Census inputs, and final planting decisions require on-ground feasibility checks.

## 9. Sustainable Development Goal (SDG) alignment

CanopyAI contributes most directly to the following UN Sustainable Development Goals. These alignments describe the intended planning value of the prototype; they do not demonstrate that the system alone delivers the SDG targets.

| SDG | Relevance to CanopyAI |
|---|---|
| **SDG 3: Good Health and Well-being** | By identifying wards with high surface-heat exposure and low canopy, the system can help planners target greening measures that may support healthier, more comfortable urban environments. It does not measure individual health outcomes. |
| **SDG 9: Industry, Innovation and Infrastructure** | The project applies satellite remote sensing, AI-based segmentation, and an explainable decision-support dashboard as an innovative digital infrastructure for evidence-informed municipal planning. |
| **SDG 11: Sustainable Cities and Communities** | This is the primary alignment. Ward-level canopy, heat, and vulnerability analysis supports more inclusive, resilient, and sustainable urban-greening decisions. |
| **SDG 13: Climate Action** | Mapping vegetation deficit and heat exposure helps cities prioritise nature-based adaptation to urban heat. Any climate-mitigation benefit from planting should be assessed separately and over time. |
| **SDG 15: Life on Land** | Protecting and expanding urban tree canopy can support urban biodiversity, ecosystem services, and restoration of terrestrial green spaces. Species selection and ecological monitoring remain necessary for this benefit. |

## References

[1] P. Helber, B. Bischke, A. Dengel, and D. Borth, “EuroSAT: A Novel Dataset and Deep Learning Benchmark for Land Use and Land Cover Classification,” *IEEE Journal of Selected Topics in Applied Earth Observations and Remote Sensing*, vol. 12, no. 7, pp. 2217–2226, 2019. doi: [10.1109/JSTARS.2019.2918242](https://doi.org/10.1109/JSTARS.2019.2918242).

[2] K. Onačillová, T. L. V. Vinh, and T. V. Phan, “Land Surface Temperature Retrieval and Spatial Downscaling Based on Landsat and Sentinel-2 Imagery: Case Study over the City of Ostrava, Czech Republic,” *Remote Sensing*, vol. 14, no. 16, 4076, 2022. doi: [10.3390/rs14164076](https://doi.org/10.3390/rs14164076).

[3] I. Ulku, E. Akagunduz, and M. A. Aydin, “Deep Semantic Segmentation of Trees Using Multispectral Images,” *IEEE Journal of Selected Topics in Applied Earth Observations and Remote Sensing*, vol. 15, pp. 7589–7604, 2022. doi: [10.1109/JSTARS.2022.3203145](https://doi.org/10.1109/JSTARS.2022.3203145).

[4] E. Xie *et al.*, “SegFormer: Simple and Efficient Design for Semantic Segmentation with Transformers,” in *Advances in Neural Information Processing Systems*, 2021. [Paper](https://arxiv.org/abs/2105.15203).

[5] ESA WorldCover Consortium, *ESA WorldCover 10 m 2021 v200: Product User Manual*, 2022. [Official manual](https://esa-worldcover.org/en/data-access).

[6] D. H. Locke *et al.*, “Prioritizing Preferable Locations for Increasing Urban Tree Canopy in New York City,” *Cities and the Environment*, vol. 3, no. 1, 2010. [Article](https://digitalcommons.lmu.edu/cate/vol3/iss1/4/).

[7] G. M. A. Casisirano, A. B. Garcia, J. R. C. Tan, and M. M. B. L. L. Robles, “Prioritizing Urban Tree Planting Sites Using GIS and Analytical Hierarchy Process,” *International Archives of the Photogrammetry, Remote Sensing and Spatial Information Sciences*, vol. XLVIII-4/W8-2024, pp. 159–166, 2024. doi: [10.5194/isprs-archives-XLVIII-4-W8-2024-159-2024](https://doi.org/10.5194/isprs-archives-XLVIII-4-W8-2024-159-2024).
