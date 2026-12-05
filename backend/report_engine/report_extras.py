"""Report sections for the newer results (improvement #11).

Model accuracy on held-out blocks, plantable land and street trees, the top
wards with their species and absolute need, the cooling fit and the weight
sensitivity. Everything is read from files the pipeline already writes, and
each part is skipped when its file is missing.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

CLASSES = ["bare", "tree", "built-up", "cropland"]


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _pct(value) -> str:
    return "--" if value is None else f"{float(value) * 100:.1f}%"


def _num(value, digits=0) -> str:
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "--"


def _table(rows, widths, styles, header=True):
    body = [[Paragraph(str(c), styles["table_bold"] if header and i == 0 else styles["table"]) for c in r]
            for i, r in enumerate(rows)]
    t = Table(body, colWidths=widths, repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, styles["border"]),
             ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 1.2 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2 * mm)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), styles["header_bg"]))
    t.setStyle(TableStyle(style))
    return t


# ------------------------------------------------------------------ model accuracy

def evaluation_columns(ev: dict) -> list[tuple[str, dict]]:
    """(label, metrics) pairs in display order, for either evaluation file layout."""
    if "test" in ev:
        cols = [("Held-out test blocks", ev["test"])]
        if ev.get("baseline_test"):
            cols.append(("Same split, original recipe", ev["baseline_test"]))
        if ev.get("improved_test"):
            cols.append(("Same split, tree-weighted recipe", ev["improved_test"]))
        if ev.get("random_split_model_on_test"):
            cols.append(("Deployed model (saw these pixels)", ev["random_split_model_on_test"]))
        return cols
    cols = []
    if ev.get("holdout"):
        cols.append(("Holdout pixels only", ev["holdout"]))
    if ev.get("validation"):
        cols.append(("All validation pixels", ev["validation"]))
    return cols


def evaluation_flowables(outputs: Path, styles) -> list:
    ev = _json(outputs / "model_evaluation.json")
    cols = evaluation_columns(ev)
    if not cols:
        return []
    rows = [["Metric"] + [label for label, _ in cols],
            ["Pixel accuracy"] + [_pct(m.get("pixel_accuracy")) for _, m in cols],
            ["Macro F1"] + [_pct(m.get("macro_f1")) for _, m in cols],
            ["Mean IoU"] + [_pct(m.get("mean_iou")) for _, m in cols]]
    rows += [[f"IoU: {c}"] + [_pct(m.get("per_class_iou", {}).get(c)) for _, m in cols] for c in CLASSES]
    rows.append(["Pixels scored"] + [_num(m.get("pixels")) for _, m in cols])
    out = [Paragraph(f"<b>{ev.get('model', 'Land-cover model')}.</b> " + _split_text(ev), styles["body"]),
           Spacer(1, 1.5 * mm),
           _table(rows, [42 * mm] + [52 * mm] * len(cols), styles), Spacer(1, 1.5 * mm)]
    for note in ev.get("caveats", []):
        out.append(Paragraph("- " + note, styles["small"]))
    return out


def _split_text(ev: dict) -> str:
    split = ev.get("split") or {}
    if split:
        return (f"To measure accuracy on land the model has not seen, the same recipe was retrained with the "
                f"scene cut into {split.get('block_km', 10):.0f} km blocks: whole blocks for training "
                f"({split.get('train_tiles')} tiles), choosing the checkpoint ({split.get('val_tiles')}) and "
                f"testing ({split.get('test_tiles')}). The first column is the expected accuracy on new areas.")
    return "Use the holdout column: it counts only validation pixels that no training tile covers."


# ------------------------------------------------------------------ plan details

def land_rows(df: pd.DataFrame, summary: dict) -> list[list[str]]:
    def total(col):
        return float(pd.to_numeric(df[col], errors="coerce").sum()) if col in df else None

    raw, final = total("Plantable_Area_Raw_m2"), total("Plantable_Area_m2")
    rows = [["Measure", "Value", "What it means"]]
    if final is not None:
        removed = f"; {(raw - final) / 1e6:,.1f} km2 of roads, airports, railways, water and similar removed" \
            if raw is not None else ""
        rows.append(["Plantable land", f"{final / 1e6:,.1f} km2", "open land from the land-cover model" + removed])
    if total("Plantable_Public_Area_m2") is not None:
        rows.append(["Of which public", f"{total('Plantable_Public_Area_m2') / 1e6:,.1f} km2",
                     "parks, forests, school, college and hospital grounds (OpenStreetMap)"])
    if total("Ground_Trees") is not None:
        rows.append(["Trees on open land", _num(total("Ground_Trees")), "limited to one tree per 25 m2 of plantable land"])
    if total("Street_Trees") is not None:
        wards = int((pd.to_numeric(df["Street_Trees"], errors="coerce") > 0).sum())
        rows.append(["Street trees", _num(total("Street_Trees")),
                     f"{wards} wards; {_num(total('Street_Verge_m') / 1000 if 'Street_Verge_m' in df else None)} km "
                     "of road verge, a quarter usable, one tree per 10 m"])
    if "Recommended_Trees" in df:
        zero = int((pd.to_numeric(df["Recommended_Trees"], errors="coerce") <= 0).sum())
        rows.append(["Wards with no trees planned", str(zero), "every ward gets street trees if it lacks open land"])
    if "Absolute_Need_Score" in df:
        need = pd.to_numeric(df["Absolute_Need_Score"], errors="coerce")
        rows.append(["Absolute need (city mean)", f"{need.mean():.1f} / 100",
                     "fixed ranges (surface temperature 30-50 C, NDVI 0.6-0, canopy share); "
                     "comparable between runs and cities"])
    if "Estimated_Budget" in df:
        rows.append(["Budget", f"Rs {total('Estimated_Budget') / 1e7:,.2f} crore",
                     "planting cost x water multiplier, plus a tree guard for each street tree"])
    return rows


def top_ward_rows(df: pd.DataFrame, k: int = 10) -> list[list[str]]:
    rank_col = "Final_Rank" if "Final_Rank" in df else "Rank"
    top = df.sort_values(rank_col).head(k)
    name = next((c for c in ("ward_name", "Ward_Name", "WARD_NAME") if c in df), None)
    rows = [["#", "Ward", "Priority", "Need", "Open land trees", "Street trees", "Species, open land", "Species, streets"]]
    for _, r in top.iterrows():
        street = r.get("Street_Species")
        rows.append([_num(r.get(rank_col)), str(r.get(name, "")).title(), _num(r.get("Composite_Score"), 1),
                     _num(r.get("Absolute_Need_Score"), 1), _num(r.get("Ground_Trees")), _num(r.get("Street_Trees")),
                     str(r.get("Recommended_Species") or ""),
                     street if isinstance(street, str) and street else "--"])
    return rows


def plan_flowables(outputs: Path, styles) -> list:
    path = outputs / "final_recommendations.csv"
    if not path.is_file():
        return []
    df = pd.read_csv(path)
    out = [Paragraph("10. PLANTING PLAN DETAILS", styles["section"]),
           _table(land_rows(df, {}), [45 * mm, 32 * mm, 138 * mm], styles), Spacer(1, 3 * mm),
           Paragraph("<b>Top 10 wards with their species mix.</b> Species are chosen from water supply, "
                     "Delhi Ridge land, heat and crown size; confirm with the Delhi Forest Department or "
                     "civic horticulture before planting.", styles["body"]), Spacer(1, 1.5 * mm),
           _table(top_ward_rows(df), [7 * mm, 32 * mm, 15 * mm, 13 * mm, 22 * mm, 18 * mm, 54 * mm, 54 * mm],
                  styles),
           Spacer(1, 3 * mm)]

    cooling = _json(outputs / "cooling_model.json")
    sens = _json(outputs / "sensitivity.json")
    lines = []
    if cooling.get("slope_c_per_canopy_share") is not None:
        lines.append(f"<b>Cooling.</b> Across {cooling.get('n')} wards, each extra 10% of canopy goes with "
                     f"{abs(cooling['slope_c_per_canopy_share']) / 10:.2f} C lower land surface temperature "
                     f"(fit r2 {cooling.get('r2', 0):.2f}). This is a correlation across wards, not a measured "
                     "effect of planting.")
    summary = sens.get("summary") or {}
    if summary:
        lines.append(f"<b>Weight sensitivity.</b> Moving each scoring weight by 10% kept at least "
                     f"{summary.get('min_top_k_kept_pct', 0):.0f}% of the top {sens.get('k', 20)} wards "
                     f"(lowest rank correlation {summary.get('min_rank_correlation', 0):.3f}), so the "
                     "priority list does not hinge on the exact weights.")
    out += [Paragraph(line, styles["body"]) for line in lines]
    return out
