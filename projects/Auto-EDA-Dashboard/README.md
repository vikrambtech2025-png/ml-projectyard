<div align="center">

<img src="assets/icon.svg" width="100%" alt="Auto EDA Dashboard"/>

# Auto EDA Dashboard

**Automated Exploratory Data Analysis — upload a dataset, get instant insights**

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/fastapi-0.115+-009688.svg?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Pandas](https://img.shields.io/badge/pandas-2.2+-150458.svg?style=for-the-badge&logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ED.svg?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=for-the-badge)](LICENSE)

Upload a CSV, XLS, or XLSX file — get a complete EDA report with data quality scores, distributions, correlations, and exportable JSON.

</div>

---

## Overview

Auto EDA Dashboard is a full-stack web application that automates Exploratory Data Analysis. Upload any structured dataset and the system generates a comprehensive report covering data quality, statistical summaries, correlations, and categorical breakdowns — all in one click.

Built with FastAPI, Pandas, and vanilla JavaScript. Deploy with Docker in one command.

---

## Features

| Feature | Description |
|---------|-------------|
| **File Upload** | Supports CSV, XLS, and XLSX formats |
| **Data Quality Score** | Automated scoring based on missing values, duplicates, and types |
| **Missing Value Analysis** | Quantifies and visualizes missing data per column |
| **Duplicate Detection** | Identifies duplicate rows for cleaning |
| **Numeric Summaries** | Descriptive stats, quantiles, skew, IQR outlier detection |
| **Categorical Summaries** | Top categories, value counts, cardinality analysis |
| **Correlation Ranking** | Pearson correlation between all numeric variables |
| **Visual Dashboard** | Canvas-based charts for distributions and correlations |
| **JSON Export** | Download the full EDA report as structured JSON |
| **Persistent History** | SQLite-backed dataset run history across restarts |

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Backend | FastAPI + Uvicorn | Async API framework |
| Data Processing | Pandas, NumPy | Statistical analysis and aggregation |
| Database | SQLite | Persistent dataset history |
| Frontend | Vanilla JS + HTML/CSS | Dashboard UI with canvas charts |
| Deployment | Docker, Render, Railway | One-command containerized deploy |

---

## Quick Start

### Option 1: Docker (Recommended)

```bash
git clone https://github.com/vikrambtech2025-png/Auto-EDA-Dashboard.git
cd Auto-EDA-Dashboard
docker compose up --build
```

Open **http://localhost:8000**

### Option 2: Local

```bash
git clone https://github.com/vikrambtech2025-png/Auto-EDA-Dashboard.git
cd Auto-EDA-Dashboard
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**

---

## Usage

1. **Upload a dataset** — Drag and drop a CSV, XLS, or XLSX file
2. **View the report** — The dashboard shows data quality score, missing values, duplicates, and statistical summaries
3. **Explore correlations** — See which numeric variables are most correlated
4. **Export** — Download the full EDA report as JSON

---

## Project Structure

```
Auto-EDA-Dashboard/
├── app/
│   ├── main.py           # FastAPI routes — upload, report, export
│   ├── eda.py            # Core EDA logic — profiling, scoring, stats
│   ├── db.py             # SQLite database layer
│   ├── config.py         # Configuration (upload dir, limits)
│   ├── templates/
│   │   └── index.html    # Dashboard UI
│   └── static/
│       ├── app.js        # Frontend JavaScript
│       ├── styles.css    # Dashboard styling
│       └── favicon.svg   # App icon
├── data/uploads/         # Uploaded datasets (gitignored)
├── Dockerfile
├── docker-compose.yml
├── render.yaml           # Render deployment config
├── railway.json          # Railway deployment config
├── requirements.txt
└── README.md
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Dashboard UI |
| `GET` | `/api/health` | Health check |
| `GET` | `/api/datasets` | List all analyzed datasets |
| `GET` | `/api/datasets/{id}` | Get EDA report for a dataset |
| `POST` | `/api/upload` | Upload and analyze a new dataset |
| `GET` | `/api/datasets/{id}/download` | Download report as JSON |

---

## Deployment

### Render

1. Push to GitHub
2. Go to [render.com](https://render.com) → New Blueprint
3. Connect repo — Render reads `render.yaml` automatically
4. Deploy

### Railway

1. Push to GitHub
2. Create Railway project from repo
3. Railway reads `railway.json` and builds the Docker image

---

## Contributing

Contributions are welcome! Open an issue or submit a pull request.

## License

MIT

---

<div align="center">

**Built with FastAPI + Pandas + Docker**

</div>
