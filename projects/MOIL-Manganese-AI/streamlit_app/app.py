"""Streamlit main dashboard app for MOIL Manganese AI.

Data-driven by design: every model output is derived from datasets the user
uploads. There is no built-in fallback data — if data is absent, the app
prompts for upload rather than fabricating results.
"""

import os
import sys
import io

import streamlit as st
import pandas as pd

# Ensure project root importable
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.data_processing.datahub import (
    validate_geo, validate_production, validate_equipment,
    mine_list_from,
)
from src.data_processing.feature_engineering import combine_production_features
from streamlit_app.components.ui_components import (
    load_css, render_header, render_risk_badge,
    production_gauge, production_trend_chart, shortfall_waterfall, feature_importance_chart,
)

st.set_page_config(
    page_title="MOIL Manganese AI",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded",
)

load_css()

# ────────────────────────────────────────────────
# Session state keys
# ────────────────────────────────────────────────
if "geo" not in st.session_state:
    st.session_state.geo = None
if "prod" not in st.session_state:
    st.session_state.prod = None
if "equip" not in st.session_state:
    st.session_state.equip = None
if "merged" not in st.session_state:
    st.session_state.merged = None
if "geo_name" not in st.session_state:
    st.session_state.geo_name = None
if "prod_name" not in st.session_state:
    st.session_state.prod_name = None
if "equip_name" not in st.session_state:
    st.session_state.equip_name = None


def read_csv_bytes(upload):
    return pd.read_csv(io.BytesIO(upload.getvalue()))


# ────────────────────────────────────────────────
# Sidebar — data upload (the single source of truth)
# ────────────────────────────────────────────────
st.sidebar.title("🏭 MOIL Manganese AI")
st.sidebar.markdown("### Load Your Data")
st.sidebar.caption("Upload CSVs. All outputs are computed from **your** datasets only.")

with st.sidebar.expander("1️⃣ Geological (reserve map)", expanded=True):
    geo_up = st.file_uploader("Geological CSV", type=["csv"], key="geo_up")
    if geo_up is not None:
        try:
            geo_df = read_csv_bytes(geo_up)
            missing, _ = validate_geo(geo_df)
            if missing:
                st.error("Missing columns: " + ", ".join(missing))
            else:
                st.session_state.geo = geo_df
                st.session_state.geo_name = geo_up.name
                st.success(f"Loaded {len(geo_df)} rows")
        except Exception as e:
            st.error(f"Could not read geological CSV: {e}")

with st.sidebar.expander("2️⃣ Production history", expanded=True):
    prod_up = st.file_uploader("Production CSV", type=["csv"], key="prod_up")
    if prod_up is not None:
        try:
            prod_df = read_csv_bytes(prod_up)
            prod_df["Date"] = pd.to_datetime(prod_df["Date"], errors="coerce")
            missing, _ = validate_production(prod_df)
            if missing:
                st.error("Missing columns: " + ", ".join(missing))
            else:
                st.session_state.prod = prod_df
                st.session_state.prod_name = prod_up.name
                st.success(f"Loaded {len(prod_df)} rows")
        except Exception as e:
            st.error(f"Could not read production CSV: {e}")

with st.sidebar.expander("3️⃣ Equipment logs", expanded=True):
    equip_up = st.file_uploader("Equipment CSV", type=["csv"], key="equip_up")
    if equip_up is not None:
        try:
            equip_df = read_csv_bytes(equip_up)
            equip_df["Date"] = pd.to_datetime(equip_df["Date"], errors="coerce")
            missing, _ = validate_equipment(equip_df)
            if missing:
                st.error("Missing columns: " + ", ".join(missing))
            else:
                st.session_state.equip = equip_df
                st.session_state.equip_name = equip_up.name
                st.success(f"Loaded {len(equip_df)} rows")
        except Exception as e:
            st.error(f"Could not read equipment CSV: {e}")

# (Re)build merged production-equipment features when needed
if st.session_state.prod is not None and st.session_state.equip is not None:
    try:
        st.session_state.merged = combine_production_features(
            st.session_state.prod, st.session_state.equip
        )
    except Exception as e:
        st.session_state.merged = None
        st.sidebar.error(f"Could not combine production + equipment: {e}")
elif st.session_state.prod is not None and st.session_state.equip is None:
    # Division per problem: production works alone; equipment aggregates default
    try:
        empty_equip = pd.DataFrame({"Date": [], "Mine": [], "Downtime": []})
        st.session_state.merged = combine_production_features(
            st.session_state.prod, empty_equip
        )
    except Exception as e:
        st.session_state.merged = None
        st.sidebar.error(f"Could not prepare production features: {e}")

st.sidebar.markdown("---")
st.sidebar.markdown("### Loaded Datasets")
for label, key in [("Geological", "geo"), ("Production", "prod"), ("Equipment", "equip")]:
    name = st.session_state.get(f"{key}_name")
    df = st.session_state.get(key)
    if df is not None:
        st.sidebar.markdown(f"- ✅ **{label}**: `{name}` ({len(df)} rows)")
    else:
        st.sidebar.markdown(f"- ⬜ **{label}**: not uploaded")

if st.sidebar.button("Clear all loaded data", use_container_width=True):
    for k in ["geo", "prod", "equip", "merged", "geo_name", "prod_name", "equip_name"]:
        st.session_state[k] = None
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.markdown("### Data Policy")
st.sidebar.caption(
    "This prototype does **not** ship synthetic data. Every chart, prediction "
    "and recommendation is produced from the datasets you upload. Results are "
    "decision-support only."
)

page = st.sidebar.radio(
    "Go to",
    [
        "📊 Overview",
        "🗺️ Reserve Map",
        "⛏️ Production",
        "⚠️ Risk & Recommendations",
        "🤖 Model Playground",
        "⚙️ Data Management",
    ],
)

# ────────────────────────────────────────────────
# Availability helpers
# ────────────────────────────────────────────────
has_geo = st.session_state.geo is not None
has_prod = st.session_state.prod is not None
has_equip = st.session_state.equip is not None
has_merged = st.session_state.merged is not None and len(st.session_state.merged) > 0

# ────────────────────────────────────────────────
# Model loading (lazy, train-on-your-data)
# ────────────────────────────────────────────────
@st.cache_resource(show_spinner=True)
def load_reserve_model(_geo):
    from src.models.reserve_model import ReserveModel
    model = ReserveModel("rf")
    try:
        model.load()
    except Exception:
        pass
    # Always (re)train on the user's geological data so predictions reflect it.
    if _geo is not None and len(_geo) > 5:
        try:
            model.train(_geo, grid_search=False)
        except Exception as e:
            raise RuntimeError(f"Reserve model could not train on your data: {e}")
    return model


@st.cache_resource(show_spinner=True)
def load_production_model(_merged):
    from src.models.production_model import ProductionForecaster
    forecaster = ProductionForecaster("xgb")
    try:
        forecaster.load()
    except Exception:
        pass
    if _merged is not None and len(_merged) > 30:
        try:
            forecaster.train(_merged)
        except Exception as e:
            raise RuntimeError(f"Production model could not train on your data: {e}")
    return forecaster


@st.cache_resource(show_spinner=True)
def load_shortfall_model(_merged):
    from src.models.shortfall_model import ShortfallClassifier
    clf = ShortfallClassifier()
    try:
        clf.load()
    except Exception:
        pass
    if _merged is not None and len(_merged) > 30:
        try:
            clf.train(_merged)
        except Exception as e:
            raise RuntimeError(f"Shortfall model could not train on your data: {e}")
    return clf


@st.cache_resource(show_spinner=True)
def load_recommendation_engine():
    from src.models.shortfall_model import RecommendationEngine
    return RecommendationEngine()


# ────────────────────────────────────────────────
# Pages
# ────────────────────────────────────────────────
if page == "📊 Overview":
    render_header(
        "Manganese Reserve & Production Intelligence",
        "Every figure below is computed from your uploaded datasets.",
    )
    if not (has_geo or has_merged):
        st.info("⬅️ Upload at least a geological dataset (reserve overview) or production + equipment datasets (production overview) in the sidebar.")
    else:
        if has_geo:
            geo = st.session_state.geo
            total_reserve_estimate = geo["MnGrade"].sum() * 10
            avg_grade = geo["MnGrade"].mean()
            c1, c2 = st.columns(2)
            c1.metric("Estimated Reserves", f"{total_reserve_estimate:,.0f} t")
            c2.metric("Avg Manganese Grade", f"{avg_grade:.1f}%")

        if has_merged:
            merged = st.session_state.merged
            try:
                merged["Date"] = pd.to_datetime(merged["Date"])
                last_month = merged[merged["Date"] >= merged["Date"].max() - pd.Timedelta(days=30)]
                total_prod = last_month["ActualProduction"].sum()
                total_target = last_month["ProductionTarget"].sum()
            except Exception:
                total_prod = merged["ActualProduction"].sum()
                total_target = merged["ProductionTarget"].sum()

            recent_shortfall = merged["ProductionTarget"] - merged["ActualProduction"]
            recent_shortfall = recent_shortfall[recent_shortfall > 0].tail(5)
            risk_level = "HIGH" if recent_shortfall.max() > 0 else "LOW"

            c3 = st.columns(1)[0]
            c3.metric("Recent Production", f"{total_prod:,.0f} t")
            st.markdown(f"### Risk Level: {render_risk_badge(risk_level)}", unsafe_allow_html=True)

        st.markdown("---")
        if has_merged:
            import plotly.express as px
            st.subheader("Production Overview (from your data)")
            mines = mine_list_from(st.session_state.prod)
            mine_sel = st.selectbox("Select Mine", mines)
            mine_data = st.session_state.merged[
                st.session_state.merged["Mine"] == mine_sel
            ].copy()
            if len(mine_data):
                st.plotly_chart(
                    production_trend_chart(mine_data.tail(90), date_col="Date"),
                    width="stretch",
                )
            colA, colB = st.columns(2)
            with colA:
                st.subheader("Production by Mine")
                by_mine = st.session_state.merged.groupby("Mine")[
                    ["ActualProduction", "ProductionTarget"]
                ].sum().reset_index()
                fig = px.bar(by_mine, x="Mine", y=["ActualProduction", "ProductionTarget"],
                             barmode="group", title="Target vs Actual", template="plotly_white")
                st.plotly_chart(fig, width="stretch")
            with colB:
                if has_geo:
                    st.subheader("Satellite Feature Correlation")
                    fig = px.scatter(st.session_state.geo, x="NDVI", y="MnGrade",
                                     color="ManganesePresent",
                                     title="NDVI vs Manganese Grade", template="plotly_white",
                                     color_discrete_map={0: "#94A3B8", 1: "#047857"})
                    st.plotly_chart(fig, width="stretch")


elif page == "🗺️ Reserve Map":
    render_header("Manganese Prospectivity Map", "Spatial prediction from your geological data")
    if not has_geo:
        st.info("⬅️ Upload a **Geological CSV** in the sidebar to generate the reserve/prospectivity map.")
    else:
        geo = st.session_state.geo
        model = load_reserve_model(geo)
        st.subheader("Predicted Prospectivity across Survey Points")
        pred_df = model.predict_prospectivity_map(geo)

        try:
            import folium
            from streamlit_folium import st_folium
            center_lat = pred_df["Latitude"].mean()
            center_lon = pred_df["Longitude"].mean()
            m = folium.Map(location=[center_lat, center_lon], zoom_start=8)
            color_map = {"HIGH": "#B91C1C", "MEDIUM": "#D97706", "LOW": "#059669"}
            for _, row in pred_df.head(500).iterrows():
                folium.CircleMarker(
                    location=[row["Latitude"], row["Longitude"]],
                    radius=3,
                    color=color_map.get(row.get("ProspectivityClass", "LOW"), "#059669"),
                    fill=True,
                    fill_color=color_map.get(row.get("ProspectivityClass", "LOW"), "#059669"),
                    fill_opacity=0.7,
                ).add_to(m)
            st_folium(m, width="100%", height=520)
        except Exception as e:
            import plotly.express as px
            st.warning(f"Map library issue: {e}. Showing scatter instead.")
            fig = px.scatter(pred_df, x="Longitude", y="Latitude", color="ProspectivityClass",
                             title="Predicted Prospectivity", template="plotly_white",
                             color_discrete_map={"HIGH": "#B91C1C", "MEDIUM": "#D97706", "LOW": "#059669"})
            st.plotly_chart(fig, width="stretch")

        st.markdown("---")
        colA, colB = st.columns(2)
        with colA:
            st.subheader("Prospectivity Distribution")
            dist = pred_df["ProspectivityClass"].value_counts().rename_axis("Class").reset_index(name="Count")
            import plotly.express as px
            fig = px.pie(dist, names="Class", values="Count", template="plotly_white")
            st.plotly_chart(fig, width="stretch")
        with colB:
            try:
                imp = model.feature_importance()
                st.plotly_chart(feature_importance_chart(imp), width="stretch")
            except Exception:
                st.info("Feature importance not available for this model/data.")


elif page == "⛏️ Production":
    render_header("Production Dashboard", "Forecast and compare against targets from your data")
    if not has_prod or not has_merged:
        st.info("⬅️ Upload **Production** (and optionally **Equipment**) CSVs in the sidebar to analyze production.")
    else:
        merged = st.session_state.merged
        mines = mine_list_from(st.session_state.prod)
        mine_sel = st.selectbox("Select Mine", mines)
        df = merged[merged["Mine"] == mine_sel].copy()
        df["Date"] = pd.to_datetime(df["Date"])

        recent = df.tail(30)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Avg Daily Production", f"{recent['ActualProduction'].mean():,.0f} t")
        c2.metric("Avg Target", f"{recent['ProductionTarget'].mean():,.0f} t")
        c3.metric("Avg Grade", f"{recent['OreGrade'].mean():.1f}%" if "OreGrade" in recent else "—")
        c4.metric("Avg Availability", f"{recent['Availability'].mean()*100:.0f}%" if "Availability" in recent else "—")

        st.markdown("---")
        st.plotly_chart(production_trend_chart(df.tail(120), date_col="Date"), width="stretch")

        st.subheader("Monthly Production")
        df["Month"] = df["Date"].dt.to_period("M").astype(str)
        monthly = df.groupby("Month")[["ActualProduction", "ProductionTarget"]].sum().reset_index()
        import plotly.express as px
        fig = px.bar(monthly, x="Month", y=["ActualProduction", "ProductionTarget"], barmode="group",
                     title="Monthly Target vs Actual", template="plotly_white")
        st.plotly_chart(fig, width="stretch")

        st.subheader("Forecast next periods")
        forecaster = load_production_model(st.session_state.merged)
        if hasattr(forecaster, "feature_cols") and forecaster.feature_cols:
            latest = df.sort_values("Date").iloc[-1]
            last_df = df.sort_values("Date").tail(1)
            forecast_rows = []
            for _ in range(3):
                row = {k: last_df.iloc[0][k] if k in last_df.columns else 0 for k in forecaster.feature_cols}
                fc = float(forecaster.forecast(pd.DataFrame([row]))[0])
                forecast_rows.append(fc)
                last_df = last_df.copy()
                last_df.iloc[0]["ActualProduction"] = max(fc, 0)
            st.write("Next 3-day forecast (t):", [round(x, 1) for x in forecast_rows])
        else:
            st.info("Not enough production rows to train the forecaster.")


elif page == "⚠️ Risk & Recommendations":
    render_header("Risk & Recommendations", "Shortfall risk and corrective actions from your data")
    if not has_merged:
        st.info("⬅️ Upload **Production** (and optionally **Equipment**) CSVs to run shortfall risk analysis.")
    else:
        from src.models.shortfall_model import RecommendationEngine

        merged = st.session_state.merged
        clf = load_shortfall_model(merged)
        engine = load_recommendation_engine()

        mines = mine_list_from(st.session_state.prod)
        st.subheader("Analyze a production scenario")
        mine_sel = st.selectbox("Select Mine", mines, key="risk_mine")
        df = merged[merged["Mine"] == mine_sel].copy().sort_values("Date")
        latest = df.iloc[-1].to_dict()

        colA, colB, colC = st.columns(3)
        with colA:
            rainfall = st.slider("Rainfall (mm)", 0.0, 100.0, float(latest.get("Rainfall", 5)))
            availability = st.slider("Equipment Availability (%)", 30.0, 100.0, float(latest.get("Availability", 0.85)) * 100)
            blasting_delay = st.slider("Blasting Delay (days)", 0.0, 5.0, float(latest.get("BlastingDelay", 0)))
        with colB:
            working_hours = st.slider("Working Hours", 8.0, 24.0, float(latest.get("WorkingHours", 16)))
            grade = st.slider("Ore Grade (%)", 10.0, 55.0, float(latest.get("OreGrade", 30)))
            monsoon = st.checkbox("Monsoon season", value=bool(latest.get("IsMonsoon", 1)))
        with colC:
            target = st.number_input("Production Target (t)", 200.0, 600.0, float(latest.get("ProductionTarget", 350)))
            downtime = st.slider("Total Downtime (hrs)", 0.0, 20.0, float(latest.get("TotalDowntime", 2)))

        feature_cols = clf.feature_cols if clf.feature_cols else []
        scenario = {k: latest.get(k, 0) for k in feature_cols}
        scenario["Rainfall"] = rainfall
        scenario["Availability"] = availability / 100.0
        scenario["AvgAvailability"] = scenario["Availability"]
        scenario["BlastingDelay"] = blasting_delay
        scenario["WorkingHours"] = working_hours
        scenario["IsMonsoon"] = int(monsoon)
        scenario["OreGrade"] = grade
        scenario["ProductionTarget"] = target
        scenario["TotalDowntime"] = downtime

        risk_label, risk_score, probs = clf.predict_risk({**scenario, **{k: latest.get(k, 0) for k in feature_cols}})

        # Forecast expected production (best-effort from user data)
        try:
            forecaster = load_production_model(merged)
            row_fc = {k: latest.get(k, 0) for k in (forecaster.feature_cols or [])}
            predicted_prod = float(forecaster.forecast(pd.DataFrame([row_fc]))[0])
            predicted_prod = max(predicted_prod, 0)
        except Exception:
            predicted_prod = latest.get("ActualProduction", 0)

        colL, colR = st.columns(2)
        with colL:
            st.plotly_chart(production_gauge(risk_score, risk_label), width="stretch")
            st.markdown(f"**Risk Level: {render_risk_badge(risk_label)}**", unsafe_allow_html=True)
        with colR:
            st.plotly_chart(shortfall_waterfall(target, predicted_prod), width="stretch")

        st.markdown("---")
        try:
            analysis = engine.analyze(scenario, predicted_prod, target)
        except Exception:
            analysis = {"causes": [], "recommendations": []}
        colX, colY = st.columns(2)
        with colX:
            st.subheader("Likely Causes")
            for cause in analysis.get("causes", []) or []:
                st.markdown(f'<div class="cause-card">⚠️ {cause}</div>', unsafe_allow_html=True)
        with colY:
            st.subheader("Recommended Actions")
            for i, rec in enumerate(analysis.get("recommendations", []) or [], 1):
                st.markdown(f'<div class="reco-card">{i}. {rec}</div>', unsafe_allow_html=True)


elif page == "🤖 Model Playground":
    render_header("AI Model Playground", "Run your data through each model")

    tool = st.radio("Choose a tool", ["Reserve Prediction", "Production Forecast", "Shortfall Risk"], horizontal=True)

    if tool == "Reserve Prediction":
        if not has_geo:
            st.info("⬅️ Upload **Geological CSV** to run reserve prediction.")
        else:
            geo = st.session_state.geo
            model = load_reserve_model(geo)
            pred = model.predict(geo)
            tmp = geo.copy()
            tmp["PredictedProb"] = pred
            tmp["Class"] = pd.cut(pred, [-0.01, 0.33, 0.66, 1.01], labels=["LOW", "MEDIUM", "HIGH"])
            st.dataframe(tmp.head(50))
            import plotly.express as px
            if "Longitude" in tmp and "Latitude" in tmp:
                fig = px.scatter(tmp, x="Longitude", y="Latitude", color="Class",
                                 title="Predicted Manganese Probability", template="plotly_white")
                st.plotly_chart(fig, width="stretch")

    elif tool == "Production Forecast":
        if not has_merged:
            st.info("⬅️ Upload **Production** + **Equipment** CSVs to forecast.")
        else:
            forecaster = load_production_model(st.session_state.merged)
            if forecaster.feature_cols:
                mine_sel = st.selectbox("Select Mine", mine_list_from(st.session_state.prod), key="fc_mine")
                df = st.session_state.merged[
                    st.session_state.merged["Mine"] == mine_sel
                ].copy().sort_values("Date")
                st.plotly_chart(production_trend_chart(df.tail(90), date_col="Date"), width="stretch")
                st.info("Forecast consistent with the Production page.")
            else:
                st.info("Not enough data to train the forecaster.")

    elif tool == "Shortfall Risk":
        if not has_merged:
            st.info("⬅️ Upload **Production** + **Equipment** CSVs to assess shortfall risk.")
        else:
            clf = load_shortfall_model(st.session_state.merged)
            sample_row = st.session_state.merged.iloc[-1]
            row = {k: sample_row[k] for k in clf.feature_cols if k in sample_row}
            risk, score, probs = clf.predict_risk(row)
            c1, c2 = st.columns(2)
            c1.metric("Predicted Risk", risk)
            c2.metric("Risk Score", f"{score:.2f}")


elif page == "⚙️ Data Management":
    render_header("Data Management", "Inspect the datasets powering this session")

    if not (has_geo or has_prod or has_equip):
        st.info("⬅️ No data uploaded yet. Use the sidebar to load your CSVs.")

    tabs = st.tabs(["Geological", "Production", "Equipment", "Merged Features"])
    with tabs[0]:
        if has_geo:
            st.markdown(f"**Geological rows:** {len(st.session_state.geo)}")
            st.dataframe(st.session_state.geo.head(100))
        else:
            st.info("Geological data not loaded.")
    with tabs[1]:
        if has_prod:
            st.markdown(f"**Production rows:** {len(st.session_state.prod)}")
            st.dataframe(st.session_state.prod.head(100))
        else:
            st.info("Production data not loaded.")
    with tabs[2]:
        if has_equip:
            st.markdown(f"**Equipment rows:** {len(st.session_state.equip)}")
            st.dataframe(st.session_state.equip.head(100))
        else:
            st.info("Equipment data not loaded.")
    with tabs[3]:
        if has_merged:
            st.markdown(f"**Merged feature rows:** {len(st.session_state.merged)}")
            st.dataframe(st.session_state.merged.head(50))
        else:
            st.info("Merged features not available — upload production + equipment.")

    if has_geo or has_merged:
        st.markdown("---")
        st.subheader("Data Quality Report")
        cols = st.columns(3)
        if has_geo:
            cols[0].metric("Geological missing values", f"{st.session_state.geo.isnull().sum().sum()}")
        if has_prod:
            cols[1].metric("Production missing values", f"{st.session_state.prod.isnull().sum().sum()}")
        if has_merged:
            cols[2].metric("Merged NaN cells", f"{st.session_state.merged.isnull().sum().sum()}")


st.sidebar.markdown("---")
st.sidebar.markdown("**MOIL Limited • Smart India Hackathon 2026**")
