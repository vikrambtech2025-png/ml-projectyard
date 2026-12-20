# MOIL Manganese AI — Decision Support Platform

AI-powered decision-support system for **MOIL Limited** (Ministry of Steel),
developed for the Smart India Hackathon 2026 problem:

> **"Using AI/ML and Space Technology to Identify Manganese Reserves and Overcome Production Shortfalls"** (SIH26009)

The platform fuses **geological, drilling, satellite/space (NDVI, NDWI, LST),
historical production, equipment performance and weather** data to:

1. **Identify & map manganese reserves** more accurately from surface and sub-surface indicators.
2. **Predict production shortfalls** by analysing equipment downtime, weather conditions and blasting delays.
3. **Recommend corrective actions** — rescheduling mine plans, optimising blasting, redeploying equipment — to ensure continuous ore availability.

---

## Table of Contents

- [Key Features](#key-features)
- [Data-Driven Design](#data-driven-design)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Models](#models)
- [Repository Structure](#repository-structure)
- [Quick Start](#quick-start)
- [Data Disclaimer](#data-disclaimer)
- [License](#license)

---

## Key Features

| | Feature | Detail |
|---|---|---|
| 📊 | **Dashboard** | Streamlit app with 6 pages: Overview, Reserve Map, Production, Risk & Recommendations, Model Playground, Data Management |
| 🤖 | **Model Playground** | Gradio app with upload-and-infer tabs (Reserve, Forecast, Shortfall, What-if) |
| 🗺️ | **Prospectivity Mapping** | Folium interactive map + Plotly charts of predicted manganese probability |
| ⏱️ | **Production Forecasting** | XGBoost regressor with engineered time-series features |
| ⚠️ | **Shortfall Risk** | XGBoost classifier (LOW / MEDIUM / HIGH) + rule-based recommendation engine |
| 📱 | **Responsive UI** | Fluid typography & mobile stacking via media queries |
| 🔒 | **Data-Driven by Design** | All outputs are produced solely from user-uploaded datasets |

---

## Data-Driven Design

This prototype is **fully data-driven** — it does **not** ship a built-in dataset.
Every chart, prediction and recommendation is computed **only from the datasets
you upload**. The app prompts for uploads and never fabricates results.

- **Streamlit dashboard** → upload CSVs in the sidebar ("Load Your Data").
- **Gradio playground** → each tab accepts a file upload and trains on it per run.

Reference schemas are provided as downloadable templates in `data/templates/`:

| Template | Purpose | Required columns |
|----------|---------|------------------|
| `geological_template.csv` | Reserve / prospectivity | `Latitude`, `Longitude`, `MnGrade`, `ManganesePresent` |
| `production_template.csv` | Production history | `Date`, `Mine`, `ActualProduction`, `ProductionTarget` |
| `equipment_template.csv` | Equipment logs | `Date`, `Mine`, `Downtime` |

Models are **retrained on your uploaded data** before prediction, so outputs
always reflect the data you provide.

---

## Architecture

```
                    DATA SOURCES  (user-uploaded)
                         │
     ┌───────────────────┼──────────────────┐
     ↓                   ↓                  ↓
 Geological          Production           Satellite/EO
   Data                Data              (NDVI, NDWI, LST)
     │                   │                  │
     └───────────────────┼──────────────────┘
                         ↓
                  Feature Engineering
                         ↓
            ┌────────────┴────────────┐
            ↓                         ↓
     Reserve Prediction         Production Prediction
     (RF/XGB/LGBM)              (XGBoost)
            ↓                         ↓
     Manganese Map               Expected Production
            │                         │
            └────────────┬────────────┘
                         ↓
                  Shortfall Prediction
                  (XGBoost Classifier)
                         ↓
                   Risk Identification
                         ↓
                  Recommendation Engine
                         ↓
            ┌───────────────────────────┐
            │      DASHBOARD            │
            │  Streamlit + Gradio       │
            └───────────────────────────┘
```

---

## Tech Stack

- **Languages:** Python 3
- **Data:** NumPy, Pandas, PyYAML
- **Machine Learning:** Scikit-learn, XGBoost, LightGBM, SHAP, Joblib
- **Geospatial / Earth observation:** GeoPandas, Rasterio, GDAL, PyProj, Folium, Streamlit-folium
- **Visualisation:** Matplotlib, Seaborn, Plotly
- **Application layer:** Streamlit (dashboard), Gradio (model playground)
- **Infrastructure:** Responsive custom CSS, session-scoped data management

---

## Models

| Module | Code | Algorithm |
|--------|------|-----------|
| Reserve Prospectivity | `src/models/reserve_model.py` | Random Forest / XGBoost / LightGBM (regression on presence probability) |
| Production Forecast | `src/models/production_model.py` | XGBoost Regressor (time-series features) |
| Shortfall Classifier | `src/models/shortfall_model.py` | XGBoost Classifier (LOW / MEDIUM / HIGH) |
| Recommendation | `src/models/shortfall_model.py` | Rule-based engine |

---

## Repository Structure

```
├── src/
│   ├── data_processing/    # datahub (validation), feature engineering, synthetic generator, validation
│   ├── models/             # reserve, production, shortfall models + recommendation engine
│   ├── evaluation/         # metrics
│   ├── utils/              # constants, geo utils, helpers
│   └── train_pipeline.py   # standalone training entry point
├── streamlit_app/          # Streamlit dashboard (app.py, components, styles)
├── gradio_app/             # Gradio model playground (app.py, tabs)
├── tests/                  # AppTest page regression tests (test_dashboard.py)
├── data/                   # data folders & downloadable template schemas
│   └── templates/          # geological / production / equipment CSV templates
├── datasets/               # standalone sample datasets (synthetic reference)
├── models/                 # pre-trained artifacts (git-ignored)
├── notebooks/              # exploratory notebooks
├── requirements.txt
├── launch.py               # start both Streamlit + Gradio servers
├── spawn_servers.py        # process-managed server launcher
└── README.md
```

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) Generate sample/template CSVs to experiment with
python -c "from src.data_processing.synthetic_data import generate_geological_dataset, generate_production_dataset, generate_equipment_dataset; from src.utils.constants import DATA_DIR; import os; os.makedirs(os.path.join(DATA_DIR,'templates'),exist_ok=True); generate_geological_dataset().to_csv(os.path.join(DATA_DIR,'templates','geological_template.csv'),index=False); p=generate_production_dataset(); p.to_csv(os.path.join(DATA_DIR,'templates','production_template.csv'),index=False); generate_equipment_dataset(p).to_csv(os.path.join(DATA_DIR,'templates','equipment_template.csv'),index=False)"

# 3. Run both servers (Streamlit + Gradio)
python launch.py

# OR run individually:
streamlit run streamlit_app/app.py      # Dashboard   → http://localhost:8501
python gradio_app/app.py                # Playground  → http://localhost:7860

# 4. Run regression tests (all 6 dashboard pages)
python tests/test_dashboard.py
```

---

## Data Disclaimer

As a hackathon prototype, if you use the built-in synthetic generator to produce
sample CSVs, that data is **synthetic** (labelled `SIMULATED`) and must **not**
be interpreted as actual MOIL reserves or production. Satellite/terrain features
use realistic spatial patterns but are not real remote-sensing retrievals over
MOIL mines. The system remains a **decision-support** tool for human engineers
and does not replace geological or mining safety authorities.

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

> Built for the **Smart India Hackathon 2026** · Problem Statement **SIH26009** · Ministry of Steel / MOIL Ltd.
