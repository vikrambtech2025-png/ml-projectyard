<div align="center">

<img src="assets/icon.svg" width="100%" alt="Stock Predictor"/>

# Stock Predictor

**ML-powered stock price prediction with Flask and scikit-learn**

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/flask-2.3+-000000.svg?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![scikit-learn](https://img.shields.io/badge/scikit--learn-1.3+-F7931E.svg?style=for-the-badge&logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=for-the-badge)](LICENSE)

Enter a stock ticker, get a machine learning prediction for the next closing price.

</div>

---

## Overview

Stock Predictor is a web application that fetches historical stock data via Yahoo Finance and uses scikit-learn regression models to predict the next day's closing price. It features a Flask REST API and a simple web interface.

---

## Features

| Feature | Description |
|---------|-------------|
| **Stock Data Fetching** | Pulls historical data from Yahoo Finance via `yfinance` |
| **ML Prediction** | Scikit-learn regression model trained on historical features |
| **REST API** | JSON endpoints for stock info and predictions |
| **Web Interface** | Browser-based UI for entering tickers and viewing results |
| **Health Check** | `/health` endpoint for monitoring |

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Backend | Flask, Flask-CORS | Web framework with cross-origin support |
| ML | scikit-learn, joblib | Regression model training and inference |
| Data | yfinance, pandas, NumPy | Stock data fetching and manipulation |

---

## Quick Start

### Prerequisites

- Python 3.8+
- pip

### Installation

```bash
git clone https://github.com/vikrambtech2025-png/stock-predictor.git
cd stock-predictor
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Run

```bash
flask run
```

Open **http://127.0.0.1:5000** in your browser.

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Web interface |
| `GET` | `/api` | API documentation |
| `GET` | `/health` | Health check |
| `GET` | `/stock/<symbol>` | Get stock info for a ticker |
| `POST` | `/predict` | Predict next closing price |

---

## Project Structure

```
stock-predictor/
├── app.py              # Flask routes — web UI and API
├── model.py            # ML model — training, prediction, feature engineering
├── requirements.txt    # Python dependencies
├── templates/
│   └── index.html      # Web interface
└── README.md
```

---

## Contributing

Contributions are welcome! Open an issue or submit a pull request.

## License

MIT

---

<div align="center">

**Built with Flask + scikit-learn + yfinance**

</div>
