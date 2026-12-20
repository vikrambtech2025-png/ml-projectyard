import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import streamlit as st
import pandas as pd

from ml.eda import run_eda
from ml.model import train_model
from ml.dashboard import show_dashboard
from rag.retriever import retrieve_relevant_knowledge
from utils.llm import call_llm
from utils.agent import run_agent
from cag.memory import store_interaction, retrieve_similar


st.set_page_config(page_title="AI Data Science Assistant", layout="wide")

st.title("🤖 Autonomous AI Data Science Assistant")

# 📁 Upload
uploaded_file = st.file_uploader("Upload your CSV file", type=["csv"])

if uploaded_file is not None:
    df = pd.read_csv(uploaded_file)

    st.subheader("📊 Dataset Preview")
    st.write(df.head())

    # 💬 Input
    user_query = st.text_input("Ask your question about the dataset")

    # 🔘 Button (DEFINE BEFORE USE)
    run_button = st.button("Run AI Assistant")

    # 🚀 MAIN EXECUTION
    if run_button:
        if user_query.strip() == "":
            st.warning("Please enter a query.")
        else:
            # 🤖 Agent
            task = run_agent(user_query, df)
            st.info(f"Agent Decision: {task}")

            # 🔁 Memory
            cached = retrieve_similar(user_query)
            if cached:
                st.success("⚡ Retrieved from Memory")
                st.write(cached)
            else:
                response = ""

                # =====================
                # 🎯 TASK ROUTING
                # =====================

                if "EDA" in task:
                    st.subheader("📊 EDA Report")
                    st.write(df.describe())

                    st.subheader("🔗 Correlation")
                    st.write(df.corr(numeric_only=True))

                    response = "EDA completed."

                elif "TRAIN_MODEL" in task:
                    model = train_model(df)
                    st.success("Model trained successfully!")
                    response = "Model trained."

                elif "DASHBOARD" in task:
                    show_dashboard(df)
                    response = "Dashboard generated."

                else:
                    # 🔍 RAG + LLM
                    knowledge = retrieve_relevant_knowledge(user_query)

                    prompt = f"""
                    You are a data science assistant.

                    Dataset columns:
                    {df.columns.tolist()}

                    Knowledge:
                    {knowledge}

                    Question:
                    {user_query}
                    """

                    response = call_llm(prompt)

                    st.subheader("🧠 AI Response")
                    st.write(response)

                # 💾 Store Memory
                store_interaction(user_query, response)