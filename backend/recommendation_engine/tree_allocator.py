"""
==========================================================
CanopyAI
Recommendation Engine
Tree Allocation Engine
==========================================================
"""

import numpy as np

from backend.config import TREE_SPACING_M2


class TreeAllocator:

    def __init__(self, wards):

        self.wards = wards

    # =====================================================
    # NORMALIZATION
    # =====================================================

    @staticmethod
    def normalize(series):

        mn = series.min()
        mx = series.max()

        if mx == mn:
            return np.ones(len(series))

        return (series - mn) / (mx - mn)

    # =====================================================
    # TREE ALLOCATION
    # =====================================================

    def allocate(self):

        print()
        print("=" * 70)
        print("TREE ALLOCATION ENGINE")
        print("=" * 70)

        impact = self.normalize(

            self.wards["Composite_Score"]

        )

        population = self.normalize(

            self.wards["Pixel_Count"]

        )

        trees = (

            2000
            +
            impact * 12000
            +
            population * 6000

        )

        trees = trees.round()

        # Never more trees than the ward's plantable space holds (#10):
        # plantable m² (bare land, half of cropland, roads removed) / spacing.
        if "Plantable_Area_m2" in self.wards:
            area = self.wards["Plantable_Area_m2"].astype(float).fillna(0).clip(lower=0)
            capacity = np.floor(area / TREE_SPACING_M2)
            self.wards["Tree_Capacity"] = capacity.astype(int)
            capped = int((trees > capacity).sum())
            trees = np.minimum(trees, capacity)
            print(f"Trees capped by plantable space in {capped} wards "
                  f"(1 tree per {TREE_SPACING_M2} m²)")

        self.wards["Recommended_Trees"] = trees.astype(int)

        print("✓ Tree Allocation Completed")

        return self.wards

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        print()

        print("=" * 70)

        print("TREE ALLOCATION SUMMARY")

        print("=" * 70)

        print(

            "Total Trees :",

            f"{self.wards['Recommended_Trees'].sum():,}"

        )

        print(

            "Average Trees/Ward :",

            int(

                self.wards["Recommended_Trees"].mean()

            )

        )

        print(

            "Maximum Trees :",

            int(

                self.wards["Recommended_Trees"].max()

            )

        )

        print(

            "Minimum Trees :",

            int(

                self.wards["Recommended_Trees"].min()

            )

        )

        print("=" * 70)