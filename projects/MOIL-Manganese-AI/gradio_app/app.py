"""Gradio app — main entry point for the ML model playground."""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gradio as gr

from gradio_app.tabs.model_tabs import (
    build_reserve_tab, build_production_tab, build_shortfall_tab, build_whatif_tab,
)

# Optimistic, vision-friendly theme
MOIL_THEME = gr.themes.Soft(
    primary_hue=gr.themes.colors.emerald,   # optimistic green — AA on white
    secondary_hue=gr.themes.colors.amber,   # sunny accent
    neutral_hue=gr.themes.colors.slate,     # strong text contrast
    font=[gr.themes.GoogleFont("Inter"), "Segoe UI", "sans-serif"],
)

MOIL_CSS = """
    .gradio-container { background: #FFFFFF; }
    h1 { color: #064E3B !important; font-weight: 700; font-size: clamp(1.4rem, 3vw + 0.8rem, 2.2rem) !important; }
    h2, h3 { color: #065F46 !important; font-weight: 600; }
    p, label, .markdown-text { color: #111827; }
    button.primary, button.gr-button-primary {
        background: linear-gradient(120deg, #047857, #065F46) !important;
        color: #FFFFFF !important; font-weight: 600;
        border: none !important; border-radius: 10px;
    }
    button.primary:hover, button.gr-button-primary:hover {
        background: linear-gradient(120deg, #059669, #047857) !important;
    }
    .tab-nav button.selected { color: #065F46 !important; font-weight: 700; }
    .prose ul, .prose ol { color: #111827; }
    footer { color: #4B5563 !important; }

    /* ===== Responsive layer ===== */
    .gradio-container .wrap { flex-wrap: wrap; }
    .gradio-container img, .gradio-container svg, .gradio-container video {
        max-width: 100% !important; height: auto;
    }
    .gradio-container .prose pre { max-width: 100%; overflow-x: auto; }

    @media (max-width: 1100px) {
        .gradio-container { max-width: 100% !important; padding: 0 0.75rem !important; }
        .gradio-container .gr-box { padding: 0.75rem; }
    }
    @media (max-width: 768px) {
        .gradio-container .gr-form, .gradio-container .gr-panel, .gradio-container .gr-group {
            min-width: 0 !important;
        }
        .gradio-container .gr-column, .gradio-container .gr-col, .gradio-container [class*="col"] {
            width: 100% !important; min-width: 100% !important; flex: 1 1 100% !important;
        }
        .gradio-container .gr-row, .gradio-container .gr-box { flex-direction: column !important; }
        .gradio-container button { min-height: 2.6rem; font-size: 1rem !important; }
        .gradio-container input, .gradio-container textarea { font-size: 1rem !important; }
        .gradio-container .prose { font-size: 1rem; line-height: 1.5; }
    }
    @media (max-width: 480px) {
        .gradio-container { padding: 0 0.4rem !important; }
        h1 { font-size: clamp(1.25rem, 5vw, 1.6rem) !important; }
        .gr-accordion { padding: 0.5rem; }
    }
"""


def build_app():
    with gr.Blocks(title="MOIL Manganese AI — Model Playground",
                   theme=MOIL_THEME, css=MOIL_CSS) as demo:
        gr.Markdown(
            """
            # 🏭 MOIL Manganese AI — Model Playground
            Interactive AI decision-support tools for manganese reserve mapping,
            production forecasting, and shortfall risk assessment.
            """
        )

        with gr.Tab("🗺️ Reserve Prediction"):
            build_reserve_tab()

        with gr.Tab("⛏️ Production Forecast"):
            build_production_tab()

        with gr.Tab("⚠️ Shortfall Risk"):
            build_shortfall_tab()

        with gr.Tab("🧪 What-If Scenario"):
            build_whatif_tab()

    return demo


if __name__ == "__main__":
    app = build_app()
    app.launch(server_name="0.0.0.0", server_port=7860, share=True)
