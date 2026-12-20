# 🤖 Autonomous AI Data Science Assistant

## 🚀 Overview

This project is an **end-to-end Autonomous AI Data Science Assistant** built using:

* 🧠 **LLM (Sarvam API)** for reasoning and explanations
* 📊 **RAG (Retrieval-Augmented Generation)** for knowledge-based decisions
* 🔁 **CAG (Memory System)** for learning from past interactions
* 🤖 **Machine Learning Pipeline** for predictions
* 📈 **Auto Dashboard Generator** for visualization
* 🌐 **Streamlit UI** for user interaction

---

## 🎯 What This System Does

A user can:

1. 📁 Upload a dataset (CSV)
2. 💬 Ask questions like:

   * "Analyze this dataset"
   * "Train a model"
   * "Create dashboard"
3. 🤖 The system will automatically:

   * Understand intent (Agent)
   * Run EDA
   * Train ML models
   * Generate dashboards
   * Provide AI insights
   * Store and reuse memory

---

## 🧠 System Architecture

```
User Input
   ↓
Agent (Task Decision)
   ↓
 ┌───────────────┬───────────────┬───────────────┐
 │     EDA       │   ML Model    │  Dashboard    │
 └───────────────┴───────────────┴───────────────┘
        ↓                ↓                ↓
      RAG (Knowledge Retrieval) + LLM (Sarvam API)
        ↓
     CAG Memory (Store & Retrieve)
        ↓
     Final Response to User
```

---

## 📁 Project Structure

```
ai-data-assistant/
│── main.py
│── requirements.txt
│── .env
│
├── data/              # Sample datasets
├── ml/                # EDA, Model, Dashboard
├── rag/               # Knowledge base + retriever
├── cag/               # Memory system
├── utils/             # LLM, agent, config
├── ui/                # Streamlit app
```

---

## ⚙️ Setup Instructions

### 🔹 1. Clone / Create Project

```bash
git clone <your-repo>
cd ai-data-assistant
```

---

### 🔹 2. Create Virtual Environment

```bash
python -m venv venv
```

Activate:

**Windows**

```bash
venv\Scripts\activate
```

**Mac/Linux**

```bash
source venv/bin/activate
```

---

### 🔹 3. Install Dependencies

```bash
pip install -r requirements.txt
```

---

### 🔹 4. Setup Environment Variables

Create `.env` file:

```env
SARVAM_API_KEY=your_api_key_here
```

---

### 🔹 5. Run the Application

```bash
streamlit run ui/app.py
```

---

## 🧪 How to Use

### Step 1: Upload Dataset

* Upload any CSV file

### Step 2: Ask Queries

Examples:

```text
analyze dataset
train model
create dashboard
how to improve data
```

---

## 🧠 Core Components Explained

---

### 🔷 1. Agent (Decision Engine)

* Uses LLM to classify user intent
* Routes task:

  * EDA
  * ML
  * Dashboard
  * General Query

---

### 🔷 2. EDA Module

Performs:

* Missing value analysis
* Summary statistics
* Correlation analysis

---

### 🔷 3. ML Pipeline

* Uses **Linear Regression**
* Splits data (train/test)
* Evaluates:

  * MSE
  * R² Score

---

### 🔷 4. RAG System

* Stores ML knowledge in text files
* Retrieves relevant context based on query
* Enhances LLM responses

---

### 🔷 5. CAG Memory

* Stores:

  * User query
  * AI response
* Reuses past answers if query is repeated

---

### 🔷 6. Dashboard Generator

Automatically creates:

* 📊 Key metrics
* 📈 Trends
* 📊 Distributions
* 🔗 Correlation heatmap

---

### 🔷 7. LLM (Sarvam API)

Used for:

* Understanding user queries
* Generating explanations
* Enhancing insights

---

## 🔁 End-to-End Flow

1. User uploads dataset
2. User enters query
3. Agent decides task
4. System checks memory
5. If not found:

   * Runs EDA / ML / Dashboard
   * Uses RAG for knowledge
   * Uses LLM for reasoning
6. Response shown to user
7. Interaction stored in memory

---

## ✅ Features Implemented

* ✔ Autonomous task execution
* ✔ ML model training
* ✔ Dynamic dashboards
* ✔ Memory-based responses
* ✔ Knowledge-enhanced reasoning
* ✔ Interactive UI

---

## 🚀 Future Enhancements

* 🔥 Auto insights (AI-generated analysis)
* 🔥 Advanced models (Random Forest, XGBoost)
* 🔥 Time-series forecasting
* 🔥 Voice assistant (Jarvis mode)
* 🔥 User login + project saving (SaaS)

---

## 🏆 Final Result

You built:

> **Autonomous AI Data Science Assistant**

A system that:

* Thinks 🤖
* Learns 📚
* Remembers 🔁
* Visualizes 📊
* Explains 🧠

---

## 👨‍💻 Author

Built as a hands-on AI engineering project to demonstrate:

* RAG + CAG systems
* Agent-based architecture
* End-to-end ML pipelines

---

## ⭐ Tip

Use this project in:

* Hackathons 🏆
* Portfolio 💼
* Interviews 🎯

---
