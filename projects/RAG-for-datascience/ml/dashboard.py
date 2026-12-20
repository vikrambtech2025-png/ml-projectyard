import streamlit as st
import matplotlib.pyplot as plt


def show_dashboard(df):
    st.subheader("📊 Automated Data Dashboard")

    numeric_cols = df.select_dtypes(include=['number']).columns

    # =====================
    # 🔢 Metrics
    # =====================
    if len(numeric_cols) > 0:
        st.markdown("### 🔢 Key Metrics")
        cols = st.columns(len(numeric_cols))

        for i, col in enumerate(numeric_cols):
            cols[i].metric(f"Avg {col}", round(df[col].mean(), 2))

    # =====================
    # 📈 Trends
    # =====================
    st.markdown("### 📈 Trends")
    for col in numeric_cols:
        st.line_chart(df[col])

    # =====================
    # 📊 Distribution
    # =====================
    st.markdown("### 📊 Distributions")
    for col in numeric_cols:
        fig, ax = plt.subplots()
        ax.hist(df[col])
        ax.set_title(f"Distribution of {col}")
        st.pyplot(fig)

    # =====================
    # 🔗 Correlation
    # =====================
    if len(numeric_cols) > 1:
        st.markdown("### 🔗 Correlation Heatmap")

        corr = df[numeric_cols].corr()

        fig, ax = plt.subplots()
        cax = ax.matshow(corr)
        fig.colorbar(cax)

        ax.set_xticks(range(len(corr.columns)))
        ax.set_yticks(range(len(corr.columns)))
        ax.set_xticklabels(corr.columns, rotation=45)
        ax.set_yticklabels(corr.columns)

        st.pyplot(fig)