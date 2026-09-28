"""Transparent native-species guidance based on water feasibility and priority."""


class SpeciesRecommender:
    def __init__(self, wards):
        self.wards = wards

    def compute(self):
        def recommend(row):
            water = str(row.get("Water_Class", "MEDIUM")).upper()
            priority = str(row.get("Priority", "MEDIUM")).upper()
            if water == "LOW":
                return "Neem, Arjun, Khejri"
            if priority in {"VERY HIGH", "HIGH"}:
                return "Neem, Jamun, Peepal"
            return "Jamun, Amaltas, Arjun"

        self.wards["Recommended_Species"] = self.wards.apply(recommend, axis=1)
        self.wards["Species_Note"] = "Validate with local ecology, utilities, and land-owner approval before planting."
        return self.wards
