"""Gradio app tabs for the ML model playground.

Every tab is driven by data the user uploads. No synthetic fallback data is
used — if a required file is missing, the tab explains what is needed.
"""

import os
import sys
import io
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gradio as gr
import matplotlib
matplotlib.use("Agg")

from src.data_processing.feature_engineering import combine_production_features
from src.models.reserve_model import ReserveModel
from src.models.production_model import ProductionForecaster
from src.models.shortfall_model import ShortfallClassifier, RecommendationEngine


def _read(path):
    if not path:
        return None
    try:
        ext = os.path.splitext(path.name)[1].lower() if hasattr(path, "name") else os.path.splitext(path)[1].lower()
        if ext == ".xlsx":
            return pd.read_excel(path.name if hasattr(path, "name") else path)
        return pd.read_csv(path.name if hasattr(path, "name") else path)
    except Exception:
        return pd.read_csv(io.BytesIO(path.getvalue()))


def _reserve_model_on(df):
    m = ReserveModel("rf")
    try:
        m.load()
    except Exception:
        pass
    if df is not None and len(df) > 5:
        m.train(df, grid_search=False)
    return m


def _fc_model_on(merged):
    m = ProductionForecaster("xgb")
    try:
        m.load()
    except Exception:
        pass
    if merged is not None and len(merged) > 30:
        m.train(merged)
    return m


def _sf_model_on(merged):
    m = ShortfallClassifier()
    try:
        m.load()
    except Exception:
        pass
    if merged is not None and len(merged) > 30:
        m.train(merged)
    return m


def _merge_from(prod, equip):
    if prod is None:
        return None
    if equip is None:
        equip = pd.DataFrame({"Date": [], "Mine": [], "Downtime": []})
    return combine_production_features(prod, equip)


# ────────────────────────────────────────────────
# Tab 1: Reserve Prediction
# ────────────────────────────────────────────────
def build_reserve_tab():
    with gr.Blocks() as tab:
        gr.Markdown("## 🗺️ Reserve Prospectivity Prediction")
        gr.Markdown(
            "Upload your geological survey / drilling CSV to predict manganese "
            "probability per location. **The model is trained on your file each run.**"
        )

        model_choice = gr.Dropdown(
            ["Random Forest", "XGBoost", "LightGBM"],
            value="Random Forest", label="Select Model"
        )
        file = gr.File(label="Upload Geological CSV (required)", file_types=[".csv", ".xlsx"])

        predict_btn = gr.Button("🔮 Predict", variant="primary")
        table_out = gr.Dataframe(label="Predictions")
        plot_out = gr.Plot(label="Prospectivity Map")

        def predict_reserve(file, model_choice):
            df = _read(file)
            if df is None:
                return pd.DataFrame({"Message": ["Please upload a geological CSV."]}), None
            mtype = {"Random Forest": "rf", "XGBoost": "xgb", "LightGBM": "lgbm"}.get(model_choice, "rf")
            m = _reserve_model_on(df)
            if m.model is None:
                return pd.DataFrame({"Message": ["Need at least 6 rows with MnGrade + ManganesePresent to train."]}), None
            pred = m.predict(df)
            tmp = df.copy()
            tmp["PredictedProb"] = np.clip(pred, 0, 1)
            tmp["Class"] = pd.cut(tmp["PredictedProb"], [-0.01, 0.33, 0.66, 1.01], labels=["LOW", "MEDIUM", "HIGH"])
            cols = [c for c in ["SampleID", "Latitude", "Longitude", "Mine", "MnGrade", "OreThickness", "PredictedProb", "Class"] if c in tmp.columns]

            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(8, 5))
            colors = {"LOW": "#059669", "MEDIUM": "#D97706", "HIGH": "#B91C1C"}
            for cls, grp in tmp.groupby("Class"):
                ax.scatter(grp["Longitude"], grp["Latitude"], c=colors.get(cls, "#999"),
                           label=f"{cls} ({len(grp)})", s=12)
            ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
            ax.set_title("Predicted Manganese Prospectivity")
            ax.legend(); ax.grid(alpha=0.3)
            return tmp[cols], plt.gcf()

        predict_btn.click(predict_reserve, inputs=[file, model_choice], outputs=[table_out, plot_out])
    return tab


# ────────────────────────────────────────────────
# Tab 2: Production Forecast
# ────────────────────────────────────────────────
def build_production_tab():
    with gr.Blocks() as tab:
        gr.Markdown("## ⛏️ Production Forecast")
        gr.Markdown(
            "Upload your historical production CSV (and optional equipment CSV) "
            "to forecast expected production. **Model trained on your data.**"
        )

        prod_file = gr.File(label="Production CSV (required)", file_types=[".csv", ".xlsx"])
        equip_file = gr.File(label="Equipment CSV (optional)", file_types=[".csv", ".xlsx"])
        mine_dd = gr.Dropdown([], label="Select Mine")
        predict_btn = gr.Button("🔮 Forecast", variant="primary")
        table_out = gr.Dataframe(label="Recent + Forecast")
        plot_out = gr.Plot(label="Production Trend & Forecast")

        def load_mines(prod_file, equip_file):
            prod = _read(prod_file)
            equip = _read(equip_file)
            merged = _merge_from(prod, equip)
            if merged is None or "Mine" not in merged.columns:
                return gr.Dropdown.update(choices=[], value=None)
            return gr.Dropdown.update(choices=sorted(merged["Mine"].unique().tolist()),
                                      value=str(merged["Mine"].unique()[0]))

        def forecast_production(prod_file, equip_file, mine):
            prod = _read(prod_file)
            equip = _read(equip_file)
            merged = _merge_from(prod, equip)
            if merged is None or "Mine" not in merged.columns:
                return pd.DataFrame({"Message": ["Upload a production CSV."]}), None
            m = _fc_model_on(merged)
            if m.model is None or not m.feature_cols:
                return pd.DataFrame({"Message": ["Need > 30 production rows to train the forecaster."]}), None

            df = merged[merged["Mine"] == mine].sort_values("Date").copy()
            df["Date"] = pd.to_datetime(df["Date"])
            fc_rows = df.tail(30).copy()
            last = fc_rows.iloc[-1]
            fc_vals = []
            for _ in range(30):
                row = last.to_dict()
                pred = float(m.forecast(pd.DataFrame([{k: row.get(k, 0) for k in m.feature_cols}]))[0])
                fc_vals.append(pred)
                last = last.copy()
                last["ActualProduction"] = pred
                last["PrevDayProduction"] = pred

            future_dates = pd.date_range(df["Date"].max() + pd.Timedelta(days=1), periods=30)
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(10, 5))
            ax.plot(df["Date"], df["ActualProduction"], label="Actual", color="#047857", linewidth=2)
            ax.plot(future_dates, fc_vals, label="Forecast", color="#B45309", linestyle="--", linewidth=2)
            target_mean = df["ProductionTarget"].mean() if "ProductionTarget" in df.columns else np.nan
            if not np.isnan(target_mean):
                ax.axhline(target_mean, color="#D97706", linestyle=":", label="Avg Target")
            ax.set_xlabel("Date"); ax.set_ylabel("Tonnes")
            ax.set_title(f"Production Forecast — {mine}")
            ax.legend(); ax.grid(alpha=0.3)
            return pd.DataFrame({"Date": future_dates.strftime("%Y-%m-%d"), "ForecastedProduction": fc_vals}), plt.gcf()

        prod_file.change(load_mines, inputs=[prod_file, equip_file], outputs=[mine_dd])
        predict_btn.click(forecast_production, inputs=[prod_file, equip_file, mine_dd], outputs=[table_out, plot_out])
    return tab


# ────────────────────────────────────────────────
# Tab 3: Shortfall Classifier
# ────────────────────────────────────────────────
def build_shortfall_tab():
    with gr.Blocks() as tab:
        gr.Markdown("## ⚠️ Production Shortfall Risk Classifier")
        gr.Markdown(
            "Upload production (+ optional equipment) data so the classifier is "
            "trained on **your** history, then adjust factors to assess risk."
        )
        prod_file = gr.File(label="Production CSV (required)", file_types=[".csv", ".xlsx"])
        equip_file = gr.File(label="Equipment CSV (optional)", file_types=[".csv", ".xlsx"])

        with gr.Row():
            rainfall = gr.Slider(0, 100, 5, label="Rainfall (mm)")
            availability = gr.Slider(30, 100, 80, label="Equipment Availability (%)")
            blasting_delay = gr.Slider(0, 5, 0, step=0.5, label="Blasting Delay (days)")
        with gr.Row():
            working_hours = gr.Slider(8, 24, 16, label="Working Hours")
            grade = gr.Slider(10, 55, 30, label="Ore Grade (%)")
            temp = gr.Slider(15, 40, 28, label="Temperature (°C)")
        target = gr.Number(value=350, label="Production Target (t)")
        monsoon = gr.Checkbox(value=True, label="Monsoon season")

        predict_btn = gr.Button("🔮 Assess Risk", variant="primary")
        risk_out = gr.Label(label="Predicted Risk Level")
        prob_out = gr.Dataframe(label="Class Probabilities")
        causes_out = gr.Dataframe(label="Likely Causes")
        reco_out = gr.Dataframe(label="Recommended Actions")

        def assess(prod_file, equip_file, rainfall, availability, blasting_delay, working_hours, grade, temp, target, monsoon):
            prod = _read(prod_file)
            equip = _read(equip_file)
            merged = _merge_from(prod, equip)
            if merged is None:
                return "NO DATA", pd.DataFrame({"Message": ["Upload a production CSV to train the classifier."]}), None, None
            clf = _sf_model_on(merged)
            if clf.model is None:
                return "NO DATA", pd.DataFrame({"Message": ["Need > 30 rows to train."]}), None, None

            engine = RecommendationEngine()
            row = {
                "Rainfall": rainfall,
                "Availability": availability / 100,
                "AvgAvailability": availability / 100,
                "BlastingDelay": blasting_delay,
                "WorkingHours": working_hours,
                "OreGrade": grade,
                "Temperature": temp,
                "ProductionTarget": target,
                "IsMonsoon": int(monsoon),
                "TotalDowntime": blasting_delay * 2,
                "TotalBreakdowns": int(availability / 30),
                "Blasting": int(blasting_delay > 0),
            }
            risk, score, probs = clf.predict_risk(row)
            expected = target * (availability / 100) * (1 - min(rainfall / 120, 1) * 0.4) * (1 - blasting_delay * 0.05)
            analysis = engine.analyze(row, expected, target)
            prob_df = pd.DataFrame({"Class": ["LOW", "MEDIUM", "HIGH"], "Probability": probs})
            return risk, prob_df, pd.DataFrame({"Cause": analysis["causes"]}), pd.DataFrame({"Action": analysis["recommendations"]})

        predict_btn.click(
            assess,
            inputs=[prod_file, equip_file, rainfall, availability, blasting_delay, working_hours, grade, temp, target, monsoon],
            outputs=[risk_out, prob_out, causes_out, reco_out],
        )
    return tab


# ────────────────────────────────────────────────
# Tab 4: What-if Scenario
# ────────────────────────────────────────────────
def build_whatif_tab():
    with gr.Blocks() as tab:
        gr.Markdown("## 🧪 What-If Production Scenario")
        gr.Markdown("Explore how changes to operations affect expected production and risk.")

        with gr.Row():
            base_prod = gr.Slider(100, 500, 300, label="Baseline Daily Production (t)")
            weather_hit = gr.Slider(0, 50, 10, label="Weather Impact (%)")
            equip_hit = gr.Slider(0, 50, 10, label="Equipment Impact (%)")
            blast_hit = gr.Slider(0, 30, 5, label="Blasting Impact (%)")

        calculate_btn = gr.Button("🧮 Calculate Scenario", variant="primary")
        out_df = gr.Dataframe(label="Scenario Results")

        def calc(base, weather, equip, blast):
            production = base * (1 - weather / 100) * (1 - equip / 100) * (1 - blast / 100)
            shortfall = base - production
            risk = "HIGH" if shortfall / base > 0.15 else ("MEDIUM" if shortfall / base > 0.05 else "LOW")
            return pd.DataFrame({
                "Metric": ["Baseline Production", "Expected Production", "Shortfall",
                           "Shortfall (%)", "Risk Level"],
                "Value": [f"{base:.0f} t", f"{production:.0f} t", f"{shortfall:.0f} t",
                          f"{shortfall / base * 100:.1f}%", risk],
            })

        calculate_btn.click(calc, inputs=[base_prod, weather_hit, equip_hit, blast_hit], outputs=out_df)
    return tab
