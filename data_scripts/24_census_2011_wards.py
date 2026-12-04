"""Fill the ward Census fields that were empty (improvement #6).

Fills, for the 250 MCD 2022 wards in data/mcd_wards_master.geojson:
  total_households, literate_population, households_piped_water_premises

Sources (Census of India 2011, NADA catalog, one workbook per district):
  PCA TV  "Primary census abstract at town, village and ward level",
          NCT of Delhi districts, catalog 6281-6289      -> No_HH, TOT_P, P_LIT
  HL-14   "Percentage of households to total households by amenities and
          assets", NCT of Delhi districts, catalog 9388-9396
                                                        -> drinking-water source and location
2011 ward boundaries (272 DMC wards, the delimitation the 2011 Census used):
  DataMeet Municipal_Spatial_Data, Delhi/Delhi_Wards.geojson
  (CC BY-SA 2.5 India; scraped from an ArcGIS Online map).

Method
  1. Sum each DMC ward's "Part" rows across districts (counts; HL-14 shares
     weighted by the part's households).
  2. Areal interpolation 2011 -> 2022 in EPSG:32643: each 2011 ward's counts
     are split by the share of its area inside each 2022 ward.
  3. Rates per 2022 ward come from the apportioned counts (never by
     area-weighting a rate): persons per household, literacy rate, piped share.
  4. The rates are applied to the master's total_population, which already
     covers the whole 2022 ward (census towns and villages included; the
     DMC ward tables do not).
  5. 2022 wards with under 1,000 apportioned DMC residents (outer wards whose
     2011 population lived in census towns and villages) get the Delhi-wide
     rates of all census towns and rural areas instead. census_rate_source
     in the output CSV says which applied.

Piped water at premises: HL-14 gives the tap-water share and the
within-premises share separately, not crossed. The joint share is taken as
min(tap share, within-premises share), the upper bound; in urban Delhi most
in-premises sources are taps. The lower bound, max(0, tap + premises - 1),
is written to the CSV as piped_premises_share_low so the range is visible.

Slum households: Census slum tables are published only at town level, so
slum_households is set to jj_households, the DUSIB count of households in
jhuggi-jhopri clusters (Delhi's listed slums), and slum_households_source
in the CSV says so. JJ clusters are a subset of all slum-like housing, so
this is a lower bound.

Usage: .venv311/Scripts/python.exe data_scripts/24_census_2011_wards.py
"""
from __future__ import annotations

import csv
import io
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
CENSUS = ROOT / "data" / "census_2011"
RAW = CENSUS / "raw"
WARDS_2011 = CENSUS / "delhi_wards_2011_datameet.geojson"
MASTER = ROOT / "data" / "mcd_wards_master.geojson"
OUT_CSV = CENSUS / "ward_census_2022.csv"
CRS = "EPSG:32643"
DMC_TOWN = "800441"

NADA = "https://censusindia.gov.in/nada/index.php/catalog"
PCA = {6281 + i: 9358 + i for i in range(9)}      # catalog id -> download id
HL14 = {9388 + i: 12500 + i for i in range(9)}
DATAMEET = "https://raw.githubusercontent.com/datameet/Municipal_Spatial_Data/master/Delhi/Delhi_Wards.geojson"

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


# ---- input files ------------------------------------------------------------------

def _get(url: str, target: Path) -> None:
    if target.exists():
        return
    print(f"download {url}")
    r = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0 (CanopyAI data script)"})
    r.raise_for_status()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(r.content)


def fetch_inputs() -> None:
    for cat, dl in PCA.items():
        _get(f"{NADA}/{cat}/download/{dl}", RAW / f"pca_{cat}.xlsx")
    for cat, dl in HL14.items():
        _get(f"{NADA}/{cat}/download/{dl}", RAW / f"hl_{cat}.xlsx")
    _get(DATAMEET, WARDS_2011)


def read_xlsx(path: Path) -> list[list[str]]:
    """First worksheet as rows of strings (stdlib only; no openpyxl needed)."""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{NS}si"):
            shared.append("".join(t.text or "" for t in si.iter(f"{NS}t")))
    rows = []
    for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(f"{NS}row"):
        cells = {}
        for c in row.iter(f"{NS}c"):
            col = 0
            for ch in re.match(r"[A-Z]+", c.get("r")).group():
                col = col * 26 + ord(ch) - 64
            kind, v = c.get("t"), c.find(f"{NS}v")
            if kind == "inlineStr":
                cells[col - 1] = "".join(t.text or "" for t in c.iter(f"{NS}t"))
            elif v is not None:
                cells[col - 1] = shared[int(v.text)] if kind == "s" else v.text
        if cells:
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


# ---- 2011 DMC ward tables ------------------------------------------------------------

def pca_wards() -> pd.DataFrame:
    frames = []
    for path in sorted(RAW.glob("pca_*.xlsx")):
        rows = read_xlsx(path)
        frames.append(pd.DataFrame(rows[1:], columns=rows[0]))
    p = pd.concat(frames, ignore_index=True)
    p = p[(p["Level"] == "WARD") & (p["Town/Village"] == DMC_TOWN) & (p["TRU"] == "Urban")].copy()
    for c in ("No_HH", "TOT_P", "P_LIT"):
        p[c] = pd.to_numeric(p[c])
    p["ward"] = p["Ward"].astype(int)
    return p[["District", "Subdistt", "ward", "No_HH", "TOT_P", "P_LIT"]]


def hl14_wards(parts: pd.DataFrame) -> pd.DataFrame:
    """Tap-water and within-premises shares per DMC ward part (0-1)."""
    frames = []
    for path in sorted(RAW.glob("hl_*.xlsx")):
        rows = read_xlsx(path)
        h = next(i for i, r in enumerate(rows) if any(c.startswith("Main Source of Drinking Water") for c in r))
        head, sub = rows[h], rows[h + 1]
        tap = next(i for i, c in enumerate(head) if c.startswith("Main Source of Drinking Water"))
        loc = next(i for i, c in enumerate(head) if c.startswith("Location of drinking water source"))
        assert sub[tap].startswith("Tapwater from treated") and sub[loc].strip() == "Within premises", path
        for r in rows[h + 2:]:
            if len(r) <= loc or r[6] != DMC_TOWN or r[7] in ("", "0000") or r[9].strip() != "Urban":
                continue
            frames.append({"District": r[2], "Subdistt": r[4], "ward": int(r[7]),
                           "tap_share": (float(r[tap]) + float(r[tap + 1])) / 100,
                           "premises_share": float(r[loc]) / 100})
    hl = pd.DataFrame(frames)
    hl["piped_premises_share"] = np.minimum(hl["tap_share"], hl["premises_share"])
    hl["piped_premises_low"] = np.maximum(0.0, hl["tap_share"] + hl["premises_share"] - 1)
    merged = parts.merge(hl, on=["District", "Subdistt", "ward"], how="left", validate="one_to_one")
    merged["Piped_HH"] = merged["No_HH"] * merged["piped_premises_share"]
    merged["Piped_low_HH"] = merged["No_HH"] * merged["piped_premises_low"]
    # Households whose water source is known: the piped share's denominator.
    merged["HL_HH"] = merged["No_HH"].where(merged["Piped_HH"].notna())
    return merged


def wards_2011() -> pd.DataFrame:
    parts = hl14_wards(pca_wards())
    missing = parts["Piped_HH"].isna().sum()
    if missing:
        print(f"  {missing} ward parts have no HL-14 row; they are left out of the piped-water share")
    w = parts.groupby("ward").agg(No_HH=("No_HH", "sum"), TOT_P=("TOT_P", "sum"), P_LIT=("P_LIT", "sum"),
                                  Piped_HH=("Piped_HH", "sum"), Piped_low_HH=("Piped_low_HH", "sum"),
                                  HL_HH=("HL_HH", "sum"))
    return w


def outside_dmc_rates() -> dict:
    """Delhi-wide rates for census towns plus rural areas (the population the
    DMC ward tables leave out). Used for 2022 wards with no DMC ward data."""
    pca = []
    for path in sorted(RAW.glob("pca_*.xlsx")):
        rows = read_xlsx(path)
        pca.append(pd.DataFrame(rows[1:], columns=rows[0]))
    p = pd.concat(pca, ignore_index=True)
    ct = (p["Level"] == "TOWN") & p["Name"].str.contains(r"\(CT\)")
    rural = (p["Level"] == "SUB-DISTRICT") & (p["TRU"] == "Rural")
    units = p[ct | rural].copy()
    for c in ("No_HH", "TOT_P", "P_LIT"):
        units[c] = pd.to_numeric(units[c])
    units["key"] = np.where(ct[ct | rural], units["Town/Village"], "rural")

    shares = []
    for path in sorted(RAW.glob("hl_*.xlsx")):
        rows = read_xlsx(path)
        h = next(i for i, r in enumerate(rows) if any(c.startswith("Main Source of Drinking Water") for c in r))
        tap = next(i for i, c in enumerate(rows[h]) if c.startswith("Main Source of Drinking Water"))
        loc = next(i for i, c in enumerate(rows[h]) if c.startswith("Location of drinking water source"))
        for r in rows[h + 2:]:
            if len(r) <= loc or r[7] not in ("0000", ""):
                continue
            is_ct = "(CT)" in r[8] and r[9].strip() == "Urban"
            is_rural = r[4] != "00000" and r[6] == "000000" and r[9].strip() == "Rural"
            if is_ct or is_rural:
                t, w = (float(r[tap]) + float(r[tap + 1])) / 100, float(r[loc]) / 100
                shares.append({"District": r[2], "Subdistt": r[4], "key": r[6] if is_ct else "rural",
                               "share": min(t, w), "low": max(0.0, t + w - 1)})
    units = units.merge(pd.DataFrame(shares), on=["District", "Subdistt", "key"], how="left")
    hh, pop = units["No_HH"].sum(), units["TOT_P"].sum()
    known = units["share"].notna()
    return {"persons_per_household": pop / hh, "literacy_rate": units["P_LIT"].sum() / pop,
            "piped_premises_share": float((units.loc[known, "No_HH"] * units.loc[known, "share"]).sum()
                                          / units.loc[known, "No_HH"].sum()),
            "piped_premises_low": float((units.loc[known, "No_HH"] * units.loc[known, "low"]).sum()
                                        / units.loc[known, "No_HH"].sum()),
            "units": int(len(units)), "population": int(pop)}


# ---- 2011 -> 2022 -------------------------------------------------------------------------

def apportion(w2011: pd.DataFrame) -> pd.DataFrame:
    old = gpd.read_file(WARDS_2011)
    old = old[old["Ward_No"].astype(str).str.fullmatch(r"\d+")].copy()
    old["ward"] = old["Ward_No"].astype(int)
    old = old.merge(w2011, left_on="ward", right_index=True, how="inner").to_crs(CRS)
    old["geometry"] = old.geometry.make_valid()
    old["area_old"] = old.area

    new = gpd.read_file(MASTER)[["ward_no", "geometry"]].to_crs(CRS)
    new["geometry"] = new.geometry.make_valid()
    pieces = gpd.overlay(old, new, how="intersection", keep_geom_type=True)
    pieces["w"] = pieces.area / pieces["area_old"]
    counts = ["No_HH", "TOT_P", "P_LIT", "Piped_HH", "Piped_low_HH", "HL_HH"]
    for c in counts:
        pieces[c] = pieces[c] * pieces["w"]
    out = pieces.groupby("ward_no")[counts].sum(min_count=1)
    coverage = pieces.groupby("ward_no")["w"].count()
    print(f"  2011 wards matched: {len(old)} of {len(w2011)}; "
          f"2022 wards reached: {out.index.nunique()} of {len(new)}; pieces {len(pieces)} (median {coverage.median():.0f}/ward)")
    return out


def main() -> int:
    fetch_inputs()
    w2011 = wards_2011()
    print(f"2011 DMC wards: {len(w2011)}  households {w2011.No_HH.sum():,.0f}  population {w2011.TOT_P.sum():,.0f}")
    a = apportion(w2011)

    master = gpd.read_file(MASTER)
    pop = pd.to_numeric(master["total_population"], errors="coerce")
    rates = a.reindex(master["ward_no"].values)
    rates.index = master.index
    # Little DMC area in the ward (mostly census towns / villages in 2011): rates unreliable.
    ok = rates["TOT_P"] >= 1000
    hh_size = (rates["TOT_P"] / rates["No_HH"]).where(ok)
    literacy = (rates["P_LIT"] / rates["TOT_P"]).where(ok)
    piped = (rates["Piped_HH"] / rates["HL_HH"]).where(ok)
    piped_low = (rates["Piped_low_HH"] / rates["HL_HH"]).where(ok)

    source = pd.Series(np.where(ok, "dmc_wards_2011", "census_towns_and_villages_2011"), index=master.index)
    fallback = outside_dmc_rates()
    print(f"  fallback (census towns + rural, {fallback['units']} units, {fallback['population']:,} people): "
          f"{fallback['persons_per_household']:.2f} persons/household, literacy {fallback['literacy_rate']:.3f}, "
          f"piped at premises {fallback['piped_premises_share']:.3f}")
    hh_size = hh_size.fillna(fallback["persons_per_household"])
    literacy = literacy.fillna(fallback["literacy_rate"])
    piped = piped.fillna(fallback["piped_premises_share"])
    piped_low = piped_low.fillna(fallback["piped_premises_low"])

    master["total_households"] = (pop / hh_size).round().astype("Int64")
    master["literate_population"] = (pop * literacy).round().astype("Int64")
    master["households_piped_water_premises"] = (master["total_households"] * piped).round().astype("Int64")
    jj = pd.to_numeric(master["jj_households"], errors="coerce")
    master["slum_households"] = jj.clip(upper=master["total_households"].astype(float)).round().astype("Int64")

    table = master[["ward_no", "ward_name", "total_population", "total_households", "literate_population",
                    "households_piped_water_premises", "slum_households"]].copy()
    table["persons_per_household"] = hh_size.round(2)
    table["literacy_rate"] = literacy.round(4)
    table["piped_premises_share"] = piped.round(4)
    table["piped_premises_share_low"] = piped_low.round(4)
    table["slum_households_source"] = "dusib_jj_households"
    table["dmc_2011_population_apportioned"] = rates["TOT_P"].round()
    table["census_rate_source"] = source
    table.sort_values("ward_no").to_csv(OUT_CSV, index=False)
    master.to_file(MASTER, driver="GeoJSON")

    filled = int(master["total_households"].notna().sum())
    print(source.value_counts().to_string())
    print(f"filled {filled} of {len(master)} wards -> {MASTER.relative_to(ROOT)}, {OUT_CSV.relative_to(ROOT)}")
    print(table[["persons_per_household", "literacy_rate", "piped_premises_share", "piped_premises_share_low"]].describe().round(3).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
