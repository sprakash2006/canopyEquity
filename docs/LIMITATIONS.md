# Limitations and scientific-use notes

- Plantation priority is a decision-support score, not a measured environmental outcome.
- Carbon and cooling values are scenario assumptions from `backend/config.py`; they are not guarantees.
- Rainfall-based water feasibility is not proof of irrigation availability or maintenance capacity.
- No verified road, ownership, utility, airport, protected-area, or private-land exclusion dataset is currently wired into the production pipeline.
- `ExclusionLayerManager` is available for future verified, grid-aligned exclusion rasters; it intentionally applies no fabricated exclusions by default.
- A model confidence score represents model certainty, not agreement with ground truth and not accuracy.
- The current outputs directory is shared by one guarded local run at a time. Full multi-run history requires versioned run directories and persistent storage.
