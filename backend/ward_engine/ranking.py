"""
==========================================================
CanopyAI
Ward Ranking Engine
==========================================================
"""

import numpy as np
import pandas as pd


class WardRanking:

    def __init__(self, wards):
        self.scales = {}

        self.wards = wards

    # =====================================================
    # NORMALIZATION
    # =====================================================

    @staticmethod
    def normalize(series):

        # Replace invalid values
        series = (

            series

            .replace([np.inf, -np.inf], np.nan)

            .fillna(0)

        )

        mn = series.min()

        mx = series.max()

        if mx == mn:

            return np.zeros(len(series))

        return (

            series - mn

        ) / (

            mx - mn

        )

    # =====================================================
    # PRIORITY CLASS
    # =====================================================

    # Priority classes from this run's own ranking (improvement #2). Fixed
    # cut-offs (80/65/45) collapsed every ward into LOW whenever a city's
    # scores were all low. Shares are of wards with a positive score.
    PRIORITY_SHARES = (("VERY HIGH", 0.10), ("HIGH", 0.20), ("MEDIUM", 0.30))

    @classmethod
    def priority_classes(cls, scores):
        """VERY HIGH = top 10 %, HIGH = next 20 %, MEDIUM = next 30 %, rest LOW.

        Wards with no positive score are LOW. If every positive score is the
        same, the ranking cannot separate them and they are all MEDIUM.
        """
        scores = pd.to_numeric(pd.Series(scores), errors="coerce").fillna(0)
        classes = pd.Series("LOW", index=scores.index, dtype=object)
        positive = scores[scores > 0]
        if positive.empty:
            return classes
        if positive.max() - positive.min() <= 1e-9:
            classes[positive.index] = "MEDIUM"
            return classes
        # Share of positive wards scoring strictly higher than this one.
        above = positive.rank(ascending=False, method="min").sub(1) / len(positive)
        label = pd.Series("LOW", index=positive.index, dtype=object)
        edge = 0.0
        for name, share in cls.PRIORITY_SHARES:
            start, edge = edge, edge + share
            label[(above >= start - 1e-12) & (above < edge - 1e-12)] = name
        classes[positive.index] = label
        return classes

    # =====================================================
    # COMPUTE RANKING
    # =====================================================

    def compute(self):

        print()

        print("=" * 70)

        print("COMPUTING WARD RANKINGS")

        print("=" * 70)

        # =================================================
        # HANDLE MISSING VALUES
        # =================================================

        numeric_cols = [

            "Impact_Mean",

            "Impact_Max",

            "Impact_Median",

            "Pixel_Count"

        ]

        for col in numeric_cols:

            self.wards[col] = (

                self.wards[col]

                .replace([np.inf, -np.inf], np.nan)

                .fillna(0)

            )

        # =================================================
        # NORMALIZED FEATURES
        # =================================================

        # What 0 and 1 meant for each feature in this run (#13). Same
        # cleaning as normalize(): inf/NaN count as 0.
        self.scales = {"composite_weights": {"Impact_Mean": 0.60, "Impact_Max": 0.20,
                                             "Impact_Median": 0.10, "Pixel_Count": 0.10},
                       "maps_to": "ward min -> 0, ward max -> 1 per feature, composite x 100",
                       "features": {}}
        for col in ("Impact_Mean", "Impact_Max", "Impact_Median", "Pixel_Count"):
            clean = self.wards[col].replace([np.inf, -np.inf], np.nan).fillna(0)
            self.scales["features"][col] = {"min": float(clean.min()), "max": float(clean.max())}

        mean = self.normalize(

            self.wards["Impact_Mean"]

        )

        maximum = self.normalize(

            self.wards["Impact_Max"]

        )

        median = self.normalize(

            self.wards["Impact_Median"]

        )

        pixels = self.normalize(

            self.wards["Pixel_Count"]

        )

        # =================================================
        # COMPOSITE SCORE
        # =================================================

        self.wards["Composite_Score"] = (

              0.60 * mean
            + 0.20 * maximum
            + 0.10 * median
            + 0.10 * pixels

        ) * 100

        # Safety check

        self.wards["Composite_Score"] = (

            self.wards["Composite_Score"]

            .replace([np.inf, -np.inf], np.nan)

            .fillna(0)

        )

        # =================================================
        # SORT
        # =================================================

        self.wards = self.wards.sort_values(

            "Composite_Score",

            ascending=False

        ).reset_index(drop=True)

        # =================================================
        # RANK
        # =================================================

        self.wards["Rank"] = np.arange(

            1,

            len(self.wards) + 1

        )

        self.wards["Percentile"] = (

            self.wards["Composite_Score"]

            .rank(

                pct=True

            ) * 100

        ).round(2)

        self.wards["Priority"] = self.priority_classes(self.wards["Composite_Score"])

        print("✓ Ward Ranking Completed")

        return self.wards

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        print()

        print("=" * 70)

        print("TOP 10 WARDS")

        print("=" * 70)

        cols = [

            "Rank",

            "ward_name",

            "Composite_Score",

            "Priority"

        ]

        print(

            self.wards[cols]

            .head(10)

            .to_string(index=False)

        )

        print()

        print("=" * 70)

        print("WARD RANKING SUMMARY")

        print("=" * 70)

        print(f"Total Wards       : {len(self.wards)}")

        print(f"Highest Score     : {self.wards['Composite_Score'].max():.2f}")

        print(f"Lowest Score      : {self.wards['Composite_Score'].min():.2f}")

        print(f"Average Score     : {self.wards['Composite_Score'].mean():.2f}")

        print("=" * 70)