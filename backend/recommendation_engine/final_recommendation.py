"""
==========================================================
CanopyAI
Recommendation Engine
Final Recommendation Engine
==========================================================
"""

import numpy as np


class FinalRecommendation:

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
    # COMPUTE
    # =====================================================

    def compute(self):

        print()
        print("=" * 70)
        print("FINAL RECOMMENDATION ENGINE")
        print("=" * 70)

        # One official score (improvement #3): the ward Priority score
        # (Composite_Score) from the ward engine. Water, carbon, cooling and
        # cost are reported per ward but no longer blended into a second
        # "Final_Score" that ranked wards differently.
        self.wards = self.wards.sort_values(
            "Composite_Score", ascending=False, kind="stable"
        ).reset_index(drop=True)

        self.wards["Final_Rank"] = np.arange(1, len(self.wards) + 1)

        self.wards["Recommendation"] = self.wards["Priority"]

        def explanation(row):
            reasons = [f"impact score {row['Composite_Score']:.1f}"]
            if row.get("Water_Class") == "HIGH":
                reasons.append("strong water feasibility")
            elif row.get("Water_Class") == "LOW":
                reasons.append("water-constrained; drought-tolerant species advised")
            else:
                reasons.append("moderate water feasibility")
            reasons.append(f"estimated {int(row['Recommended_Trees']):,} trees")
            return "; ".join(reasons)

        self.wards["Why_This_Ward"] = self.wards.apply(explanation, axis=1)

        print("✓ Final Recommendation Generated")

        return self.wards

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        print()

        print("=" * 70)
        print("TOP 10 RECOMMENDED WARDS")
        print("=" * 70)

        print(

            self.wards[[

                "Final_Rank",

                "ward_name",

                "Composite_Score",

                "Recommendation"

            ]]

            .head(10)

            .to_string(index=False)

        )

        print("=" * 70)
