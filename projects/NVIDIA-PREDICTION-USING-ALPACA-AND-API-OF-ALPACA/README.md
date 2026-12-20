<div align="center">

<img src="assets/icon.svg" width="100%" alt="AI Stock Oracle"/>

# AI Stock Oracle

**AI-powered NVIDIA stock prediction dashboard with real-time data and Gemini AI forecasting**

[![React 19](https://img.shields.io/badge/react-19-61DAFB.svg?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/typescript-5.8-3178C6.svg?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/vite-6.2-646CFF.svg?style=for-the-badge&logo=vite&logoColor=white)](https://vite.dev/)
[![Gemini AI](https://img.shields.io/badge/gemini-3%20flash-4285F4.svg?style=for-the-badge&logo=google&logoColor=white)](https://ai.google.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=for-the-badge)](LICENSE)

</div>

---

## Overview

AI Stock Oracle is a modern stock analysis dashboard that combines real-time market data with Google Gemini AI to provide sentiment-aware price predictions. It uses Google Search grounding to fetch live market data and technical indicators (RSI, MACD, Bollinger Bands, Moving Averages) to generate predictions.

> **Disclaimer:** This tool is for educational purposes only. Always conduct your own research before making financial decisions.

---

## Features

| Feature | Description |
|---------|-------------|
| **Live Market Data** | Google Search grounding fetches real-time stock prices and historical data |
| **AI Predictions** | Gemini 3 Flash acts as a Random Forest Regressor for next-day price prediction |
| **Technical Indicators** | RSI (14-day), MACD (12/26/9), Bollinger Bands (20-day), 5/10/20-day MAs |
| **Interactive Charts** | Price history with overlayed moving averages and Bollinger Bands via Recharts |
| **Trend Analysis** | AI-generated bullish/bearish/neutral sentiment with confidence scores |
| **Grounding Sources** | Shows the real-world sources Gemini used for its analysis |
| **Responsive UI** | Dark theme dashboard, works on desktop and mobile |

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Frontend | React 19, TypeScript, Vite | UI framework and build tool |
| Styling | Tailwind CSS | Utility-first responsive design |
| Charts | Recharts | Interactive price and indicator visualizations |
| AI Engine | Google Gemini 3 Flash | Stock analysis and price prediction |
| Data Source | Google Search Grounding | Real-time market data retrieval |
| API Client | @google/genai | Official Google GenAI SDK |

---

## Quick Start

### Prerequisites

- **Node.js** v18+
- **Google Gemini API Key** — Get one at [ai.google.dev](https://ai.google.dev/)

### Installation

```bash
git clone https://github.com/vikrambtech2025-png/NVIDIA-PREDICTION-USING-ALPACA-AND-API-OF-ALPACA.git
cd NVIDIA-PREDICTION-USING-ALPACA-AND-API-OF-ALPACA
npm install
```

### Configure Environment

Create a `.env.local` file:

```env
API_KEY=your_gemini_api_key_here
```

### Run

```bash
npm run dev
```

Open **http://localhost:5173** and enter a stock ticker (e.g., `NVDA`).

---

## Project Structure

```
NVIDIA-PREDICTION-USING-ALPACA-AND-API-OF-ALPACA/
├── App.tsx                          # Root component with navbar + footer
├── index.tsx                        # Entry point
├── types.ts                         # TypeScript type definitions
├── components/
│   ├── StockDashboard.tsx           # Main dashboard orchestrator
│   ├── PriceChart.tsx               # Interactive price + indicator chart
│   └── PredictionCard.tsx           # AI prediction display card
├── services/
│   └── gemini.ts                    # Gemini API integration + Search grounding
├── package.json
├── vite.config.ts
├── tsconfig.json
└── index.html
```

---

## How It Works

1. **User enters a stock symbol** (e.g., `NVDA`)
2. **Gemini receives a structured prompt** requesting 30-day historical data, technical indicators, and a prediction
3. **Google Search grounding** fetches real market data — no API key needed for market data
4. **Gemini returns structured JSON** with: current price, predicted price, trend, RSI, MACD, Bollinger Bands, and historical data points
5. **React dashboard renders** the data as interactive charts and prediction cards

---

## Contributing

Contributions are welcome! Open an issue or submit a pull request.

## License

MIT

---

<div align="center">

**Built with React + TypeScript + Gemini AI**

</div>
