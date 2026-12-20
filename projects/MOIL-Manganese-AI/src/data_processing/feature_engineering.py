"""Feature engineering pipeline for geological, production, and equipment data."""

import numpy as np
import pandas as pd


def engineer_production_features(df):
    """Create time-based features for production prediction."""
    df = df.copy()

    # Default columns used downstream in derived features so that
    # user-uploaded data with a minimal schema does not break.
    for col, default in {
        "Rainfall": 0.0,
        "WorkingHours": 16.0,
        "OreGrade": 30.0,
        "Temperature": 28.0,
        "Availability": 0.85,
        "Blasting": 0.0,
        "BlastingDelay": 0.0,
        "Capacity": 500.0,
    }.items():
        if col not in df.columns:
            df[col] = default

    df["Date"] = pd.to_datetime(df["Date"])

    # Sort by date within each mine
    df = df.sort_values(["Mine", "Date"])

    # Temporal features
    df["DayOfWeek"] = df["Date"].dt.dayofweek
    df["DayOfMonth"] = df["Date"].dt.day
    df["Month"] = df["Date"].dt.month
    df["IsMonsoon"] = df["Month"].isin([6, 7, 8, 9]).astype(int)

    # Production lag / moving averages (per mine)
    for mine in df["Mine"].unique():
        mask = df["Mine"] == mine
        # Previous day production
        df.loc[mask, "PrevDayProduction"] = df.loc[mask, "ActualProduction"].shift(1)
        # 7-day moving average
        df.loc[mask, "ProdMA7"] = df.loc[mask, "ActualProduction"].rolling(7).mean()
        df.loc[mask, "ProdMA30"] = df.loc[mask, "ActualProduction"].rolling(30).mean()
        # Rainfall 7-day cumulative
        df.loc[mask, "Rain7cum"] = df.loc[mask, "Rainfall"].rolling(7).sum()
        # Previous week production
        df.loc[mask, "PrevWeekProduction"] = df.loc[mask, "ActualProduction"].shift(7)

    # Derived ratios
    df["ProdDeviationTarget"] = (df["ActualProduction"] - df["ProductionTarget"]) / df["ProductionTarget"]
    df["UtilizationRatio"] = df["WorkingHours"] / 24.0
    df["WeatherImpact"] = (100 - df["Rain7cum"] * 0.3).clip(lower=0)

    # Fill NaN for leading rows (backfill within each mine group)
    for col in ["PrevDayProduction", "ProdMA7", "ProdMA30", "PrevWeekProduction"]:
        df[col] = df.groupby("Mine")[col].transform(lambda s: s.bfill())

    return df


def engineer_equipment_features(df):
    """Aggregate equipment data into production-day level features.

    Tolerant of missing columns: any aggregation column that is not present
    is defaulted to a neutral value so user-uploaded data with a minimal
    schema still flows through the pipeline.
    """
    df = df.copy()

    def _sum(col, default=0):
        return df[col].sum() if col in df.columns else default

    def _mean(col, default=0.8):
        return df[col].mean() if col in df.columns else default

    rows = []
    for key, grp in df.groupby(["Date", "Mine"]):
        agg = {
            "Date": key[0],
            "Mine": key[1],
            "TotalDowntime": grp["Downtime"].sum() if "Downtime" in df.columns else 0,
            "TotalBreakdowns": int(grp["BreakdownCount"].sum()) if "BreakdownCount" in df.columns else 0,
            "AvgAvailability": float(grp["Availability"].mean()) if "Availability" in df.columns else 0.85,
            "AvgUtilization": float(grp["Utilization"].mean()) if "Utilization" in df.columns else 0.75,
            "AvgEfficiency": float(grp["Efficiency"].mean()) if "Efficiency" in df.columns else 0.8,
            "AvgEquipmentAge": float(grp["EquipmentAge"].mean()) if "EquipmentAge" in df.columns else 3.0,
            "TotalOperatingHours": float(grp["OperatingHours"].sum()) if "OperatingHours" in df.columns else 24.0 * len(grp),
            "FuelConsumption": float(grp["FuelConsumption"].sum()) if "FuelConsumption" in df.columns else 0.0,
            "EquipmentCount": int(len(grp)),
        }
        rows.append(agg)

    agg = pd.DataFrame(rows, columns=[
        "Date", "Mine", "TotalDowntime", "TotalBreakdowns", "AvgAvailability",
        "AvgUtilization", "AvgEfficiency", "AvgEquipmentAge",
        "TotalOperatingHours", "FuelConsumption", "EquipmentCount",
    ])
    agg["DowntimePct"] = agg["TotalDowntime"] / agg["TotalOperatingHours"].replace(0, 1)
    return agg


def combine_production_features(production_df, equipment_df):
    """Combine production and equipment features into a single table."""
    prod_feat = engineer_production_features(production_df)
    equip_feat = engineer_equipment_features(equipment_df)
    equip_feat["Date"] = pd.to_datetime(equip_feat["Date"])

    merged = prod_feat.merge(equip_feat, on=["Date", "Mine"], how="left")

    # Fill missing equipment aggregates
    equip_cols = [c for c in equip_feat.columns if c not in ("Date", "Mine")]
    for col in equip_cols:
        merged[col] = merged[col].fillna(merged[col].median())

    return merged


def engineer_geological_features(df):
    """Add derived spatial features for geological dataset."""
    df = df.copy()

    # Ratio features
    df["NDVI_NDWI"] = df["NDVI"] - df["NDWI"]
    df["B4_B3"] = df["B4"] / (df["B3"] + 1e-6)
    df["B8_B4"] = df["B8"] / (df["B4"] + 1e-6)
    df["LST_anomaly"] = df["LST"] - df["LST"].mean()

    # Local grade statistics
    df["GradeAboveRegional"] = (df["MnGrade"] - df["MnGrade"].median()).clip(lower=0)

    # Distance-based features are already in the dataset

    # Combine into a "prospectivity score" proxy for ranking
    df["ProspectivityScore"] = (
        df["MnGrade"] / 60.0 * 0.4
        + df["OreThickness"] / 40.0 * 0.3
        + (1 - df["DrillDistance"] / 10.0).clip(0, 1) * 0.2
        + (df["NDVI"] / 1.0) * 0.1
    ).clip(0, 1)

    return df


def encode_categorical(df, categorical_cols):
    """One-hot encode categorical columns."""
    return pd.get_dummies(df, columns=categorical_cols, drop_first=False)
