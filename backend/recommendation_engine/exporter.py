"""
==========================================================
CanopyAI
Recommendation Engine
Exporter
==========================================================
"""

from pathlib import Path
from backend.settings import OUTPUT_DIR
import json

import pandas as pd


class RecommendationExporter:


    def __init__(self, wards):

        self.wards = wards

        self.output_dir = OUTPUT_DIR

        self.output_dir.mkdir(exist_ok=True)



    # Fields the map's ward panel shows (issue #28).
    MAP_FIELDS = (
        "Recommended_Trees", "Estimated_Budget", "Annual_CO2_Tons", "Estimated_Cooling_C",
        "Water_Class", "Recommended_Species", "Why_This_Ward", "Composite_Score", "Priority", "Final_Rank",
        "Ground_Trees", "Street_Trees", "Street_Species", "Species_Reason", "Absolute_Need_Score",
        "Plantable_Area_m2", "Plantable_Public_Area_m2",
    )

    def add_to_map_geojson(self):
        """Join the recommendation fields into ward_rankings_web.geojson.

        The ward engine writes that file before recommendations exist, so the
        map panel showed "--" for trees, budget, carbon and cooling (#28).
        """
        path = self.output_dir / "ward_rankings_web.geojson"
        if not path.exists() or "ward_name" not in self.wards.columns:
            return 0
        fields = [f for f in self.MAP_FIELDS if f in self.wards.columns]
        by_name = {}
        for _, row in self.wards.iterrows():
            by_name[str(row["ward_name"])] = {
                f: (None if pd.isna(row[f]) else (row[f].item() if hasattr(row[f], "item") else row[f]))
                for f in fields
            }
        geojson = json.loads(path.read_text(encoding="utf-8"))
        joined = 0
        for feature in geojson.get("features", []):
            props = feature.setdefault("properties", {}) or {}
            extra = by_name.get(str(props.get("ward_name")))
            if extra:
                props.update(extra)
                feature["properties"] = props
                joined += 1
        path.write_text(json.dumps(geojson), encoding="utf-8")
        print(f"Updated : {path} ({joined} wards)")
        return joined

    # =====================================================
    # EXPORT
    # =====================================================

    def export(self):


        print()

        print("=" * 70)
        print("EXPORTING RECOMMENDATIONS")
        print("=" * 70)



        # =================================================
        # CSV EXPORT
        # =================================================

        csv_path = self.output_dir / "final_recommendations.csv"


        self.wards.to_csv(

            csv_path,

            index=False

        )


        print(f"Saved : {csv_path}")

        self.add_to_map_geojson()




        # =================================================
        # FRONTEND JSON FORMAT
        # =================================================


        frontend_data=[]


        for _,row in self.wards.head(10).iterrows():


            frontend_data.append({


                "name":

                row.get(
                    "Ward_Name",
                    row.get("name","Unknown")
                ),



                "priority":

                row.get(
                    "Priority",
                    "VERY HIGH"
                ),



                "score":

                float(
                    row.get(
                        "Impact_Score",
                        row.get("score",0)
                    )
                ),



                "trees":

                int(
                    row.get(
                        "Recommended_Trees",
                        0
                    )
                ),



                "budget":

                float(
                    row.get(
                        "Estimated_Budget",
                        0
                    )
                ),



                "cooling":

                str(
                    row.get(
                        "Estimated_Cooling_C",
                        "0"
                    )
                ) + "°C"

            })



        top10_path = (

            self.output_dir /
            "top10_recommendations.json"

        )


        with open(

            top10_path,

            "w",

            encoding="utf-8"

        ) as f:


            json.dump(

                frontend_data,

                f,

                indent=4

            )


        print(
            f"Saved : {top10_path}"
        )




        # =================================================
        # DASHBOARD JSON
        # =================================================


        dashboard_path = (

            self.output_dir /
            "dashboard_recommendations.json"

        )


        self.wards.to_json(

            dashboard_path,

            orient="records",

            indent=2

        )


        print(
            f"Saved : {dashboard_path}"
        )




        # =================================================
        # SUMMARY
        # =================================================


        summary={


            "total_wards":

            int(len(self.wards)),



            "total_trees":

            int(
                self.wards[
                    "Recommended_Trees"
                ].sum()
            ),



            "total_budget":

            float(
                self.wards[
                    "Estimated_Budget"
                ].sum()
            ),



            "annual_co2_tons":

            float(
                self.wards[
                    "Annual_CO2_Tons"
                ].sum()
            ),



            "ten_year_co2_tons":

            float(
                self.wards[
                    "CO2_10Y_Tons"
                ].sum()
            ),



            "average_cooling":

            float(
                self.wards[
                    "Estimated_Cooling_C"
                ].mean()
            )

        }



        summary_path=(

            self.output_dir /
            "recommendation_summary.json"

        )


        with open(

            summary_path,

            "w"

        ) as f:


            json.dump(

                summary,

                f,

                indent=4

            )



        print(
            f"Saved : {summary_path}"
        )



        print()

        print("=" * 70)
        print("ALL FILES EXPORTED")
        print("=" * 70)