"""Data validation and cleaning utilities."""

import numpy as np
import pandas as pd


def validate_geological(df):
    """Validate geological dataset structure."""
    required = ["Latitude", "Longitude", "Elevation", "MnGrade"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    # Remove invalid coordinates
    valid = (
        (df["Latitude"].between(-90, 90))
        & (df["Longitude"].between(-180, 180))
        & (df["Elevation"] >= 0)
    )
    df = df[valid].copy()

    # Handle missing values
    df["MnGrade"] = df["MnGrade"].fillna(df["MnGrade"].median())
    df["OreThickness"] = df["OreThickness"].fillna(0)
    df["Depth"] = df["Depth"].fillna(df["Depth"].median())

    return df


def validate_production(df):
    """Validate production dataset."""
    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date"])
    df["ActualProduction"] = df["ActualProduction"].clip(lower=0)
    df["ProductionTarget"] = df["ProductionTarget"].clip(lower=0)
    df["Rainfall"] = df["Rainfall"].clip(lower=0)
    return df


def remove_outliers(df, cols, n_std=3):
    """Remove rows where any column exceeds n_std from its mean."""
    for col in cols:
        if col in df.columns:
            mean, std = df[col].mean(), df[col].std()
            if std > 0:
                df = df[np.abs(df[col] - mean) <= n_std * std]
    return df


def standardize(df, cols, scaler=None, fit=True):
    """Standardize numeric columns."""
    from sklearn.preprocessing import StandardScaler
    if scaler is None:
        scaler = StandardScaler()
    if fit:
        scaled = scaler.fit_transform(df[cols])
    else:
        scaled = scaler.transform(df[cols])
    df[cols] = scaled
    return df, scaler
