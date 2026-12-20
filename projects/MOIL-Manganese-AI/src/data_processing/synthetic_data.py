"""Synthetic data generation for the MOIL prototype.

IMPORTANT DISCLAIMER:
- Satellite/remote-sensing features are generated using realistic spatial patterns
  but are NOT real MOIL reserve values.
- Production/equipment data are SIMULATED for demonstration only.
- All data is clearly labeled as synthetic/simulated.
"""

import os
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from src.utils.constants import DATA_DIR, MOIL_MINES, SEED


def generate_geological_dataset(n_samples=2000, seed=SEED):
    """Generate synthetic geological + drilling + satellite dataset.

    Produces a dataframe where each row represents a survey/drill point
    with geological features and derived satellite/terrain features.
    Target: manganese presence probability (0/1) and grade.
    """
    rng = np.random.default_rng(seed)

    mine_names = list(MOIL_MINES.keys())
    records = []

    for i in range(n_samples):
        mine = mine_names[rng.integers(0, len(mine_names))]
        m = MOIL_MINES[mine]

        # Location jitter within mine area
        lat = m["lat"] + rng.normal(0, 0.02)
        lon = m["lon"] + rng.normal(0, 0.02)

        # Terrain / elevation around mine (typical plateau terrain in this belt)
        elevation = 250 + 150 * np.sin(lat * 40) + rng.normal(0, 25)

        # Rock types typical for manganese-bearing Gondwana / Sausar belt
        rock_types = ["Mansar", "Sitasaongi", "Bharweli", "Chikla", "Lotapahar",
                      "Gondite", "Hospet", "Quartzite", "Schist"]
        rock_type = rock_types[rng.integers(0, len(rock_types))]

        lithologies = ["Manganese Oxide", "Manganese Carbonate", "Ferruginous Manganese",
                       "Quartz Schist", "Gondite", "Metasediment", "Clay", "Banded Iron"]
        lithology = lithologies[rng.integers(0, len(lithologies))]

        formations = ["Sausar Group", "Gondwana", "Archaean", "Vindhyan", "Bengal"]
        formation = formations[rng.integers(0, len(formations))]

        depth = rng.uniform(5, 300)
        ore_thickness = max(0.0, np.clip(rng.normal(6, 4), 0, 40))

        # Manganese grade influenced by rock type and thickness
        base_grade = {
            "Manganese Oxide": 42, "Manganese Carbonate": 32, "Ferruginous Manganese": 25,
            "Quartz Schist": 5, "Gondite": 30, "Metasediment": 12,
            "Clay": 3, "Banded Iron": 8,
        }
        base = base_grade.get(lithology, 15)
        mn_grade = float(np.clip(base + ore_thickness * 0.8 + rng.normal(0, 6), 0, 60))

        # Satellite-derived features (synthetic but correlated with grade)
        ndvi = float(np.clip(0.15 + 0.3 * np.exp(-(elevation - 300) ** 2 / 20000) + rng.normal(0, 0.05), 0, 1))
        ndwi = float(np.clip(-0.3 + 0.15 * np.sin(lat * 30) + rng.normal(0, 0.08), -1, 1))
        lst = float(22 + 8 * np.sin(lat * 20) - elevation * 0.005 + rng.normal(0, 2))
        soil_moisture = float(np.clip(55 - mn_grade * 0.4 + rng.normal(0, 8), 5, 95))

        # Relative spectral bands simulation
        b2 = float(np.clip(300 + ndvi * 500 + rng.normal(0, 80), 0, 2200))
        b3 = float(np.clip(320 + ndvi * 500 + rng.normal(0, 80), 0, 2200))
        b4 = float(np.clip(280 + (1 - ndvi) * 600 + rng.normal(0, 80), 0, 2500))
        b8 = float(np.clip(2800 - (1 - ndvi) * 600 + rng.normal(0, 120), 0, 5000))
        slope = float(np.abs(np.gradient([elevation, elevation + rng.normal(0, 2)])).max() * 100)

        # Distances (km) - used as spatial features
        fault_distance = float(rng.uniform(0, 20))
        drill_distance = float(rng.uniform(0, 8))

        # Determine manganese presence: strong geological + spatial correlation
        presence_prob = 0.05
        if formation in ("Sausar Group", "Gondwana"):
            presence_prob += 0.35
        if lithology in ("Manganese Oxide", "Manganese Carbonate", "Gondite"):
            presence_prob += 0.30
        if ore_thickness > 5 and mn_grade > 25:
            presence_prob += 0.15
        presence_prob -= min(drill_distance / 50, 0.3)
        presence_prob = float(np.clip(presence_prob, 0.02, 0.97))

        presence = 1 if rng.random() < presence_prob else 0
        if presence == 0:
            mn_grade = float(np.clip(mn_grade * 0.2, 0, 15))

        record = {
            "SampleID": i + 1,
            "Mine": mine,
            "Latitude": round(lat, 5),
            "Longitude": round(lon, 5),
            "Elevation": round(elevation, 2),
            "RockType": rock_type,
            "Lithology": lithology,
            "Formation": formation,
            "Depth": round(depth, 1),
            "OreThickness": round(ore_thickness, 2),
            "MnGrade": round(mn_grade, 2),
            "FaultDistance": round(fault_distance, 2),
            "DrillDistance": round(drill_distance, 2),
            "B2": round(b2, 1), "B3": round(b3, 1), "B4": round(b4, 1), "B8": round(b8, 1),
            "NDVI": round(ndvi, 4), "NDWI": round(ndwi, 4),
            "LST": round(lst, 2), "SoilMoisture": round(soil_moisture, 2),
            "Slope": round(slope, 3),
            "ManganesePresent": presence,
        }
        records.append(record)

    df = pd.DataFrame(records)
    return df


def generate_production_dataset(start_date="2022-01-01", end_date="2025-12-31", seed=SEED):
    """Generate synthetic daily production data for each mine.

    Correlates production with weather (rainfall), equipment availability,
    and blasting operations. Labels clearly as simulated.
    """
    rng = np.random.default_rng(seed)
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d")

    mine_names = list(MOIL_MINES.keys())
    records = []

    for mine in mine_names:
        m = MOIL_MINES[mine]
        capacity = rng.uniform(250, 500)  # daily capacity tonnes

        date = start
        prev_rain7 = 0.0
        while date <= end:
            month = date.month
            day = date.day

            # Rainfall: monsoon (Jun-Sep) heavy, winter mild, summer dry
            if 6 <= month <= 9:
                rainfall = rng.exponential(8) + 5 if rng.random() < 0.6 else rng.exponential(2)
            elif month in (10, 11, 2, 3, 4):
                rainfall = rng.exponential(2) * 0.5
            else:
                rainfall = rng.exponential(1) * 0.5

            rainfall = round(min(rainfall, 120), 1)

            # Temperature varies by season
            base_temp = 22 + 8 * np.sin((month - 3) / 12 * 2 * np.pi)
            temperature = round(base_temp + rng.normal(0, 3), 1)

            # Equipment availability - random but with occasional breakdowns
            availability = float(np.clip(rng.normal(0.82, 0.06) - rng.random() * 0.2, 0.3, 1.0))

            # Blasting: ~every 3-5 days per mine
            blasting = 1 if rng.random() < 0.28 else 0
            blasting_delay = round(rng.uniform(0, 3), 1) if blasting else 0.0

            working_hours = round(rng.uniform(14, 20), 1)
            if rainfall > 30:
                working_hours = round(working_hours * 0.6, 1)

            grade = round(float(np.clip(rng.normal(mn_grade_base := 28 + rng.normal(0, 5), 5), 10, 55)), 2)

            # Actual production: capacity * availability * weather * ops
            weather_factor = 1.0
            if rainfall > 20:
                weather_factor = max(0.3, 1.0 - (rainfall - 20) / 120)
            if prev_rain7 > 100:
                weather_factor *= 0.9  # sustained rain reducing ore access

            equipment_factor = availability
            blast_factor = 1.0 - blasting_delay * 0.05

            production = capacity * equipment_factor * weather_factor * blast_factor
            production = round(float(np.clip(production + rng.normal(0, 15), 0, capacity * 1.05)), 1)

            # Target typically close to capacity
            target = round(capacity, 1)

            forecast_error = (target - production) / target * 100 if target > 0 else 0

            records.append({
                "Date": date.strftime("%Y-%m-%d"),
                "Mine": mine,
                "Latitude": round(m["lat"], 5),
                "Longitude": round(m["lon"], 5),
                "ProductionTarget": target,
                "ActualProduction": production,
                "OreGrade": grade,
                "WorkingHours": working_hours,
                "Capacity": round(capacity, 1),
                "Availability": round(availability, 3),
                "Rainfall": rainfall,
                "Temperature": temperature,
                "WeaPrev7days": round(prev_rain7, 1),
                "Blasting": blasting,
                "BlastingDelay": blasting_delay,
                "Rain7cum": round(prev_rain7 + rainfall, 1),
            })

            prev_rain7 = (prev_rain7 + rainfall) * 0.86  # decay
            date += timedelta(days=1)

    df = pd.DataFrame(records)
    df["Source"] = "SIMULATED (for demo)"
    return df


def generate_equipment_dataset(production_df, seed=SEED):
    """Generate synthetic equipment logs linked to production data."""
    rng = np.random.default_rng(seed)
    equipment_types = ["Excavator", "Dumper", "Drill", "Loader", "Crusher"]
    records = []

    for mine in production_df["Mine"].unique():
        for etype in equipment_types:
            equip_id = f"{mine[:3].upper()}-{etype[:3].upper()}-{rng.integers(100, 999)}"
            age = rng.uniform(1, 12)
            for _, row in production_df[production_df["Mine"] == mine].iterrows():
                operating_hours = round(row["WorkingHours"] * rng.uniform(0.7, 0.95), 1)
                breakdown = 1 if rng.random() < (0.03 + age * 0.008) else 0
                downtime = round(row["BlastingDelay"] + (rng.uniform(0, 8) if breakdown else rng.uniform(0, 1.5)), 1)
                fuel = round(operating_hours * rng.uniform(8, 20), 1)
                utilization = round(np.clip(row["Availability"], 0, 1), 3)

                records.append({
                    "Date": row["Date"],
                    "Mine": mine,
                    "EquipmentID": equip_id,
                    "EquipmentType": etype,
                    "OperatingHours": operating_hours,
                    "Downtime": downtime,
                    "BreakdownCount": breakdown,
                    "Availability": utilization,
                    "Utilization": utilization,
                    "FuelConsumption": fuel,
                    "EquipmentAge": round(age, 1),
                    "Efficiency": round(float(np.clip(rng.normal(0.85, 0.1), 0.4, 1.0)), 3),
                })
    df = pd.DataFrame(records)
    df["Source"] = "SIMULATED (for demo)"
    return df


def create_sample_files(output_dir=None):
    """Create sample demo files and save all synthetic datasets."""
    if output_dir is None:
        output_dir = DATA_DIR

    print("Generating synthetic datasets...")

    geo = generate_geological_dataset()
    geo_path = os.path.join(output_dir, "samples", "geological_sample.csv")
    geo.to_csv(geo_path, index=False)
    print(f"  Geological: {len(geo)} samples -> {geo_path}")

    prod = generate_production_dataset()
    prod_path = os.path.join(output_dir, "samples", "production_sample.csv")
    prod.to_csv(prod_path, index=False)
    print(f"  Production: {len(prod)} rows -> {prod_path}")

    equip = generate_equipment_dataset(prod)
    equip_path = os.path.join(output_dir, "samples", "equipment_sample.csv")
    equip.to_csv(equip_path, index=False)
    print(f"  Equipment: {len(equip)} rows -> {equip_path}")

    # Small preview for gradio examples
    prod_small = prod[prod["Mine"] == "Balaghat"].head(60)
    prod_small.to_csv(os.path.join(output_dir, "samples", "production_balaghat_60d.csv"), index=False)

    geo_small = geo.head(200)
    geo_small.to_csv(os.path.join(output_dir, "samples", "geological_200.csv"), index=False)

    print("Sample files created.")

    return geo, prod, equip


if __name__ == "__main__":
    create_sample_files()
