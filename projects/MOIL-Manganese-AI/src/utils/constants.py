"""Constants and configuration for the MOIL Manganese AI platform."""

import os

# Paths
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODELS_DIR = os.path.join(BASE_DIR, "models")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR, exist_ok=True)

# Mine locations in the MOIL manganese belt (Nagpur, Maharashtra / Madhya Pradesh)
# Synthetic reference coordinates around actual MOIL mining areas
MOIL_MINES = {
    "Balaghat": {"lat": 21.83, "lon": 80.19, "state": "Madhya Pradesh"},
    "Chikla": {"lat": 21.65, "lon": 80.25, "state": "Maharashtra"},
    "Chhindwara": {"lat": 22.06, "lon": 78.94, "state": "Madhya Pradesh"},
    "Dongri Buzurg": {"lat": 21.56, "lon": 80.12, "state": "Maharashtra"},
    "Gumgaon": {"lat": 21.14, "lon": 79.08, "state": "Maharashtra"},
    "Kandri": {"lat": 21.42, "lon": 79.30, "state": "Maharashtra"},
    "Mansar": {"lat": 21.16, "lon": 79.15, "state": "Maharashtra"},
    "Munsar": {"lat": 21.72, "lon": 80.34, "state": "Maharashtra"},
    "Sitapatore": {"lat": 21.92, "lon": 80.22, "state": "Madhya Pradesh"},
    "Ukwa": {"lat": 22.01, "lon": 80.52, "state": "Madhya Pradesh"},
}

# Satellite feature bands (Sentinel-2 equivalent indices)
SATELLITE_FEATURES = [
    "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12",
    "NDVI", "NDWI", "LST", "SoilMoisture",
    "Elevation", "Slope",
]

# Geological features
GEOLOGICAL_FEATURES = [
    "Latitude", "Longitude", "Elevation", "RockType", "Lithology",
    "Formation", "Depth", "OreThickness", "MnGrade", "FaultDistance",
    "DrillDistance", "MagneticAnomaly",
]

# Production targets
TARGET_MONTHLY = 10000.0  # tonnes
TARGET_DAILY = 350.0  # tonnes

# Risk levels
RISK_LEVELS = ["LOW", "MEDIUM", "HIGH"]

# Model filenames
RESERVE_MODEL_PATHS = {
    "rf": os.path.join(MODELS_DIR, "reserve", "rf_model.pkl"),
    "xgb": os.path.join(MODELS_DIR, "reserve", "xgb_model.pkl"),
    "lgbm": os.path.join(MODELS_DIR, "reserve", "lgbm_model.pkl"),
}

PRODUCTION_MODEL_PATH = os.path.join(MODELS_DIR, "production", "production_forecaster.pkl")
SCALER_PATH = os.path.join(MODELS_DIR, "production", "scaler.pkl")
SHORTFALL_MODEL_PATH = os.path.join(MODELS_DIR, "shortfall", "shortfall_classifier.pkl")

# Random seed for reproducibility
SEED = 42
