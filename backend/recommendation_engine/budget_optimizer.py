"""
==========================================================
CanopyAI
Recommendation Engine
Budget Optimizer
==========================================================
"""

import numpy as np

from backend.config import COST_PER_TREE, PRIORITY_BUDGET_UPLIFT, STREET_TREE_GUARD_COST


class BudgetOptimizer:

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
            return np.zeros(len(series))

        return (series - mn) / (mx - mn)

    # =====================================================
    # COMPUTE BUDGET
    # =====================================================

    def compute(self):

        print()
        print("=" * 70)
        print("BUDGET OPTIMIZER")
        print("=" * 70)

        impact = self.normalize(

            self.wards["Composite_Score"]

        )

        # Cost per tree from backend.config (issue #20)
        base_budget = (

            self.wards["Recommended_Trees"] * COST_PER_TREE

        )

        # High-priority wards receive up to PRIORITY_BUDGET_UPLIFT extra
        multiplier = 1 + (impact * PRIORITY_BUDGET_UPLIFT)

        # Street trees also need a tree guard (#5), at a fixed cost.
        guards = 0
        if "Street_Trees" in self.wards:
            guards = self.wards["Street_Trees"].fillna(0) * STREET_TREE_GUARD_COST

        self.wards["Estimated_Budget"] = (

            base_budget * multiplier + guards

        ).round(0).astype(int)

        print("✓ Budget Optimization Completed")

        return self.wards

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        print()

        print("=" * 70)
        print("BUDGET SUMMARY")
        print("=" * 70)

        print(
            "Total Budget : ₹{:,.0f}".format(
                self.wards["Estimated_Budget"].sum()
            )
        )

        print(
            "Average Budget/Ward : ₹{:,.0f}".format(
                self.wards["Estimated_Budget"].mean()
            )
        )

        print(
            "Highest Budget : ₹{:,.0f}".format(
                self.wards["Estimated_Budget"].max()
            )
        )

        print(
            "Lowest Budget : ₹{:,.0f}".format(
                self.wards["Estimated_Budget"].min()
            )
        )

        print("=" * 70)