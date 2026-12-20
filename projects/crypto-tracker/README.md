<div align="center">

<img src="assets/icon.svg" width="100%" alt="Crypto Tracker"/>

# Crypto Tracker

**Real-time cryptocurrency dashboard with interactive charts**

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-3776AB.svg?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.40+-FF4B4B.svg?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Pandas](https://img.shields.io/badge/pandas-2.2+-150458.svg?style=for-the-badge&logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=for-the-badge)](LICENSE)

Track top cryptocurrencies in real-time with price charts, 24h changes, and market data.

</div>

---

## Overview

Crypto Tracker is a Streamlit dashboard that fetches real-time cryptocurrency data from the CoinGecko API. Track prices, view 24-hour changes, compare market caps, and visualize historical price trends for the top 50 cryptocurrencies.

---

## Features

| Feature | Description |
|---------|-------------|
| **Real-time Prices** | Live data from CoinGecko API for top 50 cryptos |
| **Interactive Charts** | Price history charts via Matplotlib |
| **24h Statistics** | Price change, high/low, and percentage change |
| **Market Cap Ranking** | Sorted by market capitalization |
| **Multi-Coin View** | Compare multiple cryptocurrencies side by side |
| **Responsive UI** | Clean Streamlit dashboard |

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| UI | Streamlit | Interactive dashboard |
| Data | CoinGecko API | Real-time crypto market data |
| Processing | Pandas | Data manipulation and analysis |
| Charts | Matplotlib | Price history visualization |
| HTTP | Requests | API client |

---

## Quick Start

### Prerequisites

- Python 3.8+
- pip

### Installation

```bash
git clone https://github.com/vikrambtech2025-png/crypto-tracker.git
cd crypto-tracker
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Run

```bash
streamlit run crypto.py
```

Open **http://localhost:8501** in your browser.

---

## Usage

1. **Launch the app** — Run `streamlit run crypto.py`
2. **Select coins** — Choose cryptocurrencies from the sidebar
3. **View dashboard** — See real-time prices, 24h changes, and charts
4. **Compare** — View multiple coins side by side

---

## Project Structure

```
crypto-tracker/
├── crypto.py           # Streamlit app — dashboard, charts, API calls
├── requirements.txt    # Python dependencies
└── README.md
```

---

## Contributing

Contributions are welcome! Open an issue or submit a pull request.

## License

MIT

---

<div align="center">

**Built with Streamlit + CoinGecko API + Pandas**

</div>
