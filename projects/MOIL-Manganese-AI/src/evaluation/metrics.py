"""Model evaluation and explainability utilities."""

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import io


def plot_confusion_matrix(cm, labels=("Negative", "Positive"), title="Confusion Matrix"):
    """Render a confusion matrix as an image buffer (for Plotly/Streamlit)."""
    import seaborn as sns
    fig, ax = plt.subplots(figsize=(5, 4))
    sns.heatmap(np.array(cm), annot=True, fmt="d", cmap="Blues", ax=ax,
                xticklabels=labels, yticklabels=labels)
    ax.set_title(title)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    return fig


def compute_shap_explanations(model, X_sample, feature_names=None):
    """Return SHAP values for a sample for feature attribution."""
    import shap

    if feature_names is None:
        feature_names = list(X_sample.columns) if isinstance(X_sample, pd.DataFrame) else None

    explainer = shap.TreeExplainer(model)
    shap_values = explainer.shap_values(X_sample)
    return shap_values


def shap_summary_plot(model, X, feature_names=None, max_display=15):
    """Generate SHAP summary plot figure."""
    import shap
    if feature_names is None:
        feature_names = list(X.columns) if isinstance(X, pd.DataFrame) else None
    explainer = shap.TreeExplainer(model)
    shap_values = explainer.shap_values(X)
    fig = shap.summary_plot(shap_values, X, feature_names=feature_names, max_display=max_display, show=False)
    return plt.gcf()


def feature_contribution(importances, top_n=5):
    """Format feature importances into human-readable contribution list."""
    if isinstance(importances, dict):
        items = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:top_n]
    else:
        items = sorted(importances, key=lambda x: x[1], reverse=True)[:top_n]
    total = sum(v for _, v in items) or 1
    return [{"feature": k, "weight": float(v), "percent": float(v / total * 100)} for k, v in items]
