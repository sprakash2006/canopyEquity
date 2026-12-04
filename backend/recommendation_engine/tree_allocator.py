"""
==========================================================
CanopyAI
Recommendation Engine
Tree Allocation Engine
==========================================================
"""

import numpy as np

from backend.config import STREET_TREE_SPACING_M, STREET_VERGE_USABLE_SHARE, TREE_SPACING_M2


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
        # plantable m² (bare land, half of cropland, roads and excluded land
        # use removed) / spacing. What open land cannot hold goes along road
        # verges as street trees, up to the verge's capacity (#5).
        if "Plantable_Area_m2" in self.wards:
            area = self.wards["Plantable_Area_m2"].astype(float).fillna(0).clip(lower=0)
            capacity = np.floor(area / TREE_SPACING_M2)
            self.wards["Tree_Capacity"] = capacity.astype(int)
            ground = np.minimum(trees, capacity)
            street = np.zeros(len(trees))
            if "Street_Verge_m" in self.wards:
                verge = self.wards["Street_Verge_m"].astype(float).fillna(0).clip(lower=0)
                street_capacity = np.floor(verge * STREET_VERGE_USABLE_SHARE / STREET_TREE_SPACING_M)
                self.wards["Street_Tree_Capacity"] = street_capacity.astype(int)
                street = np.minimum(trees - ground, street_capacity)
            self.wards["Ground_Trees"] = ground.astype(int)
            self.wards["Street_Trees"] = np.asarray(street).astype(int)
            short = int((trees > capacity).sum())
            trees = ground + street
            print(f"Open land too small in {short} wards (1 tree per {TREE_SPACING_M2} m²); "
                  f"{int(np.sum(street)):,} street trees planned along road verges")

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