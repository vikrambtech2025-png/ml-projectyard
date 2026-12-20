"""Session-scoped data manager.

Handles user-uploaded datasets so that *all* model outputs are derived only
from the data the user provides, replacing the built-in synthetic datasets.

Design:
  - One/zero datasets bound to ``st.session_state``.
  - ``is_custom()`` tells whether user data is active (vs. built-in).
  - Validation helpers report the columns each pipeline segment needs.
  - ``ensure_geo_model`` / ``ensure_production_models`` lazily (re)train
    model artifacts when user data is present.
"""

import pandas as pd

from src.utils.constants import MOIL_MINES

# Core column constraints (the minimum each sub-system needs from the user).
GEOLOGICAL_REQUIRED = [
    "Latitude", "Longitude", "MnGrade", "ManganesePresent",
]
GEOLOGICAL_OPTIONAL = [
    "Elevation", "Depth", "OreThickness", "NDVI", "NDWI", "LST",
    "SoilMoisture", "Slope", "FaultDistance", "DrillDistance",
    "MagneticAnomaly", "RockType", "Lithology", "Formation",
    "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12",
]

PRODUCTION_REQUIRED = [
    "Date", "Mine", "ActualProduction", "ProductionTarget",
]
PRODUCTION_OPTIONAL = [
    "OreGrade", "WorkingHours", "Capacity", "Availability", "Rainfall",
    "Temperature", "Blasting", "BlastingDelay",
]

EQUIPMENT_REQUIRED = [
    "Date", "Mine", "Downtime",
]
EQUIPMENT_OPTIONAL = [
    "EquipmentID", "EquipmentType", "OperatingHours", "BreakdownCount",
    "Availability", "Utilization", "Efficiency", "EquipmentAge",
]


def validate_geo(df):
    """Return (missing, present) column sets for the geological pipeline."""
    missing = [c for c in GEOLOGICAL_REQUIRED if c not in df.columns]
    present = [c for c in GEOLOGICAL_REQUIRED if c in df.columns]
    return missing, present


def validate_production(df):
    missing = [c for c in PRODUCTION_REQUIRED if c not in df.columns]
    present = [c for c in PRODUCTION_REQUIRED if c in df.columns]
    return missing, present


def validate_equipment(df):
    missing = [c for c in EQUIPMENT_REQUIRED if c not in df.columns]
    present = [c for c in EQUIPMENT_REQUIRED if c in df.columns]
    return missing, present


def mine_list_from(df):
    """Derive mine names from uploaded production data (fall back to MOIL)."""
    if df is not None and "Mine" in df.columns:
        names = [str(x) for x in pd.unique(df["Mine"].dropna())]
        if names:
            return names
    return list(MOIL_MINES.keys())
