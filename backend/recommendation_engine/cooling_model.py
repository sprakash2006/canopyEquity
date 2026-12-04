"""
==========================================================
CanopyAI
Recommendation Engine
Cooling Model
==========================================================
"""

import numpy as np


from backend.config import (
    COOLING_MIN_WARDS, CROWN_AREA_M2_PER_TREE, MAX_COOLING_C, TEMP_REDUCTION_PER_1000_TREES,
)


def fit_cooling(wards):
    """Least-squares fit of ward mean LST (deg C) on ward canopy share.

    Returns slope (deg C per unit canopy share; negative = trees cool),
    intercept, r2 and n, or a reason the fit could not be used.
    """
    if not {"Mean_LST_C", "Canopy_Fraction"} <= set(wards.columns):
        return {"usable": False, "reason": "no per-ward temperature or canopy data"}
    lst = wards["Mean_LST_C"].astype(float)
    canopy = wards["Canopy_Fraction"].astype(float)
    ok = np.isfinite(lst) & np.isfinite(canopy)
    n = int(ok.sum())
    if n < COOLING_MIN_WARDS:
        return {"usable": False, "n": n, "reason": f"only {n} wards with data ({COOLING_MIN_WARDS} needed)"}
    x, y = canopy[ok].to_numpy(), lst[ok].to_numpy()
    if np.ptp(x) <= 1e-6:
        return {"usable": False, "n": n, "reason": "canopy share is the same in every ward"}
    slope, intercept = np.polyfit(x, y, 1)
    predicted = intercept + slope * x
    total = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float(((y - predicted) ** 2).sum()) / total if total > 0 else 0.0
    fit = {"n": n, "slope_c_per_canopy_share": round(float(slope), 4),
           "intercept_c": round(float(intercept), 3), "r2": round(r2, 4),
           "canopy_share_range": [round(float(x.min()), 4), round(float(x.max()), 4)]}
    if slope >= 0:
        return {**fit, "usable": False, "reason": "wards with more canopy are not cooler in this run"}
    return {**fit, "usable": True}


class CoolingModel:

    def __init__(self, wards):
        self.wards = wards
        self.fit = None

    def compute(self):
        """Cooling per ward from this run's own LST-vs-canopy slope (#7).

        Added canopy share = trees x crown area / ward area (capped at the
        ward's remaining non-canopy share); cooling = -slope x added share.
        Falls back to the fixed rate when the fit is not usable.
        """
        print()
        print("=" * 70)
        print("COOLING MODEL")
        print("=" * 70)

        trees = self.wards["Recommended_Trees"].astype(float).fillna(0)
        self.fit = fit_cooling(self.wards)
        has_area = "Ward_Area_m2" in self.wards and self.wards["Ward_Area_m2"].astype(float).gt(0).any()

        if self.fit["usable"] and has_area:
            area = self.wards["Ward_Area_m2"].astype(float).where(lambda a: a > 0)
            current = self.wards["Canopy_Fraction"].astype(float).fillna(0).clip(0, 1)
            added = (trees * CROWN_AREA_M2_PER_TREE / area).fillna(0)
            added = np.minimum(added, 1 - current)
            cooling = -self.fit["slope_c_per_canopy_share"] * added
            self.fit.update(method="fitted", crown_area_m2_per_tree=CROWN_AREA_M2_PER_TREE)
            print(f"LST vs canopy: {self.fit['slope_c_per_canopy_share']} deg C per unit canopy share "
                  f"(r2 {self.fit['r2']}, {self.fit['n']} wards)")
        else:
            if self.fit.get("usable") and not has_area:
                self.fit.update(usable=False, reason="no ward areas")
            cooling = trees / 1000 * TEMP_REDUCTION_PER_1000_TREES
            self.fit.update(method="fixed_rate", rate_c_per_1000_trees=TEMP_REDUCTION_PER_1000_TREES)
            print(f"Cooling fit not usable ({self.fit['reason']}); using the fixed rate.")

        self.wards["Estimated_Cooling_C"] = cooling.clip(lower=0, upper=MAX_COOLING_C).round(2)
        print("✓ Cooling Estimation Completed")
        return self.wards

    def warnings(self):
        if self.fit and self.fit.get("method") == "fixed_rate":
            return [f"cooling: {self.fit['reason']}; the fixed rate of "
                    f"{TEMP_REDUCTION_PER_1000_TREES} deg C per 1000 trees was used."]
        return []

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        print()

        print("=" * 70)
        print("COOLING SUMMARY")
        print("=" * 70)

        print(

            "Average Cooling :",

            round(

                self.wards["Estimated_Cooling_C"].mean(),

                2

            ),

            "°C"

        )

        print(

            "Maximum Cooling :",

            round(

                self.wards["Estimated_Cooling_C"].max(),

                2

            ),

            "°C"

        )

        print(

            "Minimum Cooling :",

            round(

                self.wards["Estimated_Cooling_C"].min(),

                2

            ),

            "°C"

        )

        print("=" * 70)