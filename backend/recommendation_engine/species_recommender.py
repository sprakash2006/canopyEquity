"""Native tree species per ward (improvement #7).

A small catalogue of trees native to, or long established in, the Delhi
region, with coarse traits. Each ward gets a mix for open land and, when it
has street trees, a separate mix for road verges. Selection is a transparent
points system:

  water   species needing more water than the ward can supply are dropped
          (Water_Class LOW -> low-water species only, MEDIUM -> low/medium)
  ridge   wards on the Delhi Ridge (ridge_frac >= RIDGE_SHARE) favour the
          dry-scrub ridge species and drop species that need deep moist soil
  heat    in the hottest third of wards, heat-tolerant species score higher
  shade   large, dense crowns score higher on open land (more cooling);
          streets prefer medium crowns that do not lift pavements
  match   species whose water need matches the ward's supply score higher
          (medium-water species where water is HIGH; moist-soil species
          lose a point anywhere, as Delhi is semi-arid)
  variety at most one species per genus (e.g. one fig) in a mix
  site    each species lists where it suits: open land, street, ridge

The traits are general horticultural guidance, not site surveys. Every
recommendation carries a note to confirm with the Delhi Forest Department
or the civic horticulture wing before planting. Invasive exotics (Vilayati
kikar, Prosopis juliflora) and thirsty exotics (Eucalyptus) are excluded.
"""

from __future__ import annotations

import pandas as pd

WATER_LEVEL = {"low": 1, "medium": 2, "high": 3}
WARD_WATER = {"LOW": 1, "MEDIUM": 2, "HIGH": 3}
RIDGE_SHARE = 0.10
MIX_SIZE = 3

# name, botanical name, water need, heat tolerance (1-3), crown (1 small - 3 large),
# sites, ridge species, note
CATALOGUE = [
    ("Neem", "Azadirachta indica", "low", 3, 3, {"open", "street"}, False, "hardy, dense shade"),
    ("Peepal", "Ficus religiosa", "medium", 3, 3, {"open"}, False, "very large; keep away from buildings and pavements"),
    ("Banyan (Bargad)", "Ficus benghalensis", "medium", 3, 3, {"open"}, False, "very large; parks and open grounds only"),
    ("Pilkhan", "Ficus virens", "medium", 3, 3, {"open", "street"}, False, "wide roads only"),
    ("Jamun", "Syzygium cumini", "medium", 2, 3, {"open", "street"}, False, "evergreen shade, fruit"),
    ("Arjun", "Terminalia arjuna", "medium", 2, 3, {"open", "street"}, False, "does well near water"),
    ("Siris", "Albizia lebbeck", "low", 3, 3, {"open", "street"}, False, "fast-growing, drought hardy"),
    ("Shisham", "Dalbergia sissoo", "medium", 3, 3, {"open"}, False, "fast-growing timber tree"),
    ("Mahua", "Madhuca longifolia", "low", 3, 3, {"open"}, False, "large, drought hardy"),
    ("Amaltas", "Cassia fistula", "low", 3, 2, {"open", "street"}, False, "flowering, medium crown"),
    ("Kachnar", "Bauhinia variegata", "medium", 2, 2, {"street"}, False, "small flowering street tree"),
    ("Bel", "Aegle marmelos", "low", 3, 2, {"open"}, False, "hardy, medicinal fruit"),
    ("Palash (Dhak)", "Butea monosperma", "low", 3, 2, {"open"}, True, "dry soils, flowering"),
    ("Desi babool", "Vachellia nilotica", "low", 3, 2, {"open"}, True, "dry, poor soils"),
    ("Khejri", "Prosopis cineraria", "low", 3, 2, {"open"}, True, "very drought hardy, native to dry plains"),
    ("Dhau", "Anogeissus pendula", "low", 3, 1, {"open"}, True, "native Ridge scrub tree"),
    ("Kadamb", "Neolamarckia cadamba", "high", 2, 3, {"open"}, False, "needs moist soil"),
]
NOTE = ("General guidance from species traits, not a site survey. Confirm with the Delhi Forest "
        "Department or civic horticulture before planting.")


def _catalogue() -> pd.DataFrame:
    return pd.DataFrame(CATALOGUE, columns=["name", "botanical", "water", "heat", "crown", "sites", "ridge", "note"])


def catalogue_records() -> list[dict]:
    """The catalogue as JSON-ready rows (for the API)."""
    return [{**r, "sites": sorted(r["sites"])} for r in _catalogue().to_dict("records")]


def choose(site: str, water_class: str, ridge: bool, hot: bool, k: int = MIX_SIZE) -> list[dict]:
    """Top-k species for one site ('open' or 'street') with the reasons."""
    cat = _catalogue()
    limit = WARD_WATER.get(str(water_class).upper(), 2)
    cat = cat[cat["sites"].apply(lambda s: site in s) & (cat["water"].map(WATER_LEVEL) <= limit)].copy()
    if ridge and site == "open":
        cat = cat[cat["water"] != "high"]
    score = cat["crown"] * (1.0 if site == "open" else 0.5) + (cat["heat"] if hot else 0)
    if site == "street":
        score -= (cat["crown"] - 2).clip(lower=0) * 0.5      # medium crowns suit footpaths
    if ridge and site == "open":
        score += cat["ridge"].astype(int) * 3
    # Species that use the water the ward actually has grow best there. Even
    # where water is plentiful Delhi is semi-arid, so a medium-water species
    # counts as the match there and moist-soil species lose a point.
    level = cat["water"].map(WATER_LEVEL)
    cat["score"] = score + (level == min(limit, 2)).astype(int) - (level == 3).astype(int)
    cat = cat.sort_values(["score", "name"], ascending=[False, True])
    picked, genera = [], set()
    for rec in cat.to_dict("records"):
        genus = rec["botanical"].split()[0]
        if genus in genera:          # one per genus, e.g. one fig, for variety
            continue
        genera.add(genus)
        picked.append({k: rec[k] for k in ("name", "botanical", "note")})
        if len(picked) == k:
            break
    return picked


class SpeciesRecommender:

    def __init__(self, wards):
        self.wards = wards

    def compute(self):
        lst = pd.to_numeric(self.wards.get("Mean_LST_C"), errors="coerce") if "Mean_LST_C" in self.wards else None
        hot_cut = lst.quantile(2 / 3) if lst is not None and lst.notna().any() else None
        ridge = pd.to_numeric(self.wards.get("ridge_frac"), errors="coerce") if "ridge_frac" in self.wards else None

        open_mix, street_mix, reasons = [], [], []
        for i, row in self.wards.iterrows():
            water = str(row.get("Water_Class", "MEDIUM")).upper()
            on_ridge = bool(ridge is not None and pd.notna(ridge[i]) and ridge[i] >= RIDGE_SHARE)
            hot = bool(hot_cut is not None and pd.notna(lst[i]) and lst[i] >= hot_cut)
            open_mix.append(", ".join(s["name"] for s in choose("open", water, on_ridge, hot)))
            streets = pd.to_numeric(row.get("Street_Trees"), errors="coerce")
            street_mix.append(", ".join(s["name"] for s in choose("street", water, on_ridge, hot))
                              if pd.notna(streets) and streets > 0 else "")
            why = [f"{water.lower()} water"]
            if on_ridge:
                why.append("Ridge land")
            if hot:
                why.append("hottest third of wards")
            reasons.append(", ".join(why))

        self.wards["Recommended_Species"] = open_mix
        self.wards["Street_Species"] = street_mix
        self.wards["Species_Reason"] = reasons
        self.wards["Species_Note"] = NOTE
        return self.wards
