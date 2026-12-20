"""End-to-end training pipeline for all MOIL models."""

import os
import sys

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_processing.synthetic_data import (
    generate_geological_dataset,
    generate_production_dataset,
    generate_equipment_dataset,
)
from src.data_processing.feature_engineering import combine_production_features
from src.models.reserve_model import train_all_reserve_models
from src.models.production_model import ProductionForecaster
from src.models.shortfall_model import ShortfallClassifier
from src.utils.constants import SEED


def run_training_pipeline(verbose=True):
    """Generate data, train all models, and save them."""
    print("=" * 60)
    print("MOIL Manganese AI - Training Pipeline")
    print("=" * 60)

    # 1. Generate data
    print("\n[1/4] Generating synthetic datasets...")
    geo_df = generate_geological_dataset(seed=SEED)
    prod_df = generate_production_dataset(seed=SEED)
    equip_df = generate_equipment_dataset(prod_df, seed=SEED)
    if verbose:
        print(f"  Geological: {len(geo_df)} samples")
        print(f"  Production: {len(prod_df)} rows")
        print(f"  Equipment: {len(equip_df)} rows")

    # 2. Train reserve models
    print("\n[2/4] Training reserve / prospectivity models...")
    reserve_models = train_all_reserve_models(geo_df)

    # 3. Train production forecaster
    print("\n[3/4] Training production forecaster...")
    merged_prod = combine_production_features(prod_df, equip_df)
    forecaster = ProductionForecaster(model_type="xgb")
    prod_metrics = forecaster.train(merged_prod)
    forecaster.save()
    if verbose:
        print(f"  Production metrics: {prod_metrics}")

    # 4. Train shortfall classifier
    print("\n[4/4] Training shortfall classifier...")
    classifier = ShortfallClassifier()
    sf_metrics = classifier.train(merged_prod)
    classifier.save()
    if verbose:
        print(f"  Shortfall metrics: {sf_metrics}")

    print("\n" + "=" * 60)
    print("Training complete. All models saved to /models.")
    print("=" * 60)

    return {
        "reserve": {k: v.metrics for k, v in reserve_models.items()},
        "production": prod_metrics,
        "shortfall": sf_metrics,
    }


if __name__ == "__main__":
    results = run_training_pipeline()
