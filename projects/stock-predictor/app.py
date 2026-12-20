import os
import traceback

import yfinance as yf
from flask import Flask, jsonify, render_template, request
from flask_cors import CORS
from model import predictor

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api")
def api_docs():
    return jsonify(
        {
            "message": "Welcome to Stock Price Predictor API",
            "version": "1.0.0",
            "endpoints": {
                "GET /": "Web interface",
                "GET /api": "API documentation",
                "GET /health": "Health check",
                "GET /stock/<symbol>": "Get stock information",
                "POST /predict": "Predict next stock price",
            },
        }
    )


@app.route("/health")
def health_check():
    return jsonify({"status": "healthy"}), 200


@app.route("/stock/<symbol>")
def get_stock_info(symbol):
    try:
        symbol = symbol.upper()
        print(f"Fetching info for symbol: {symbol}")  # Debug line

        stock = yf.Ticker(symbol)
        info = stock.info
        print(f"Stock info received: {bool(info)}")  # Debug line

        if not info:
            return jsonify({"error": "Invalid stock symbol"}), 404

        hist = stock.history(period="5d")
        print(f"Historical data length: {len(hist)}")  # Debug line

        if len(hist) == 0:
            return jsonify({"error": "No data available"}), 404

        return jsonify(
            {
                "symbol": symbol,
                "company_name": info.get("longName", "Unknown"),
                "current_price": float(hist["Close"].iloc[-1]),
                "previous_close": info.get("previousClose", 0),
                "market_cap": info.get("marketCap", 0),
                "volume": int(hist["Volume"].iloc[-1]) if len(hist) > 0 else 0,
            }
        )

    except Exception as e:
        print(f"Error in get_stock_info: {str(e)}")  # Debug line
        print(traceback.format_exc())  # Full traceback
        return jsonify({"error": str(e)}), 500


@app.route("/predict", methods=["POST"])
def predict_stock():
    try:
        print("Predict endpoint called")  # Debug line

        # Get JSON data from request
        data = request.get_json()
        print(f"Received data: {data}")  # Debug line

        if not data or "symbol" not in data:
            return jsonify({"error": "Please provide a stock symbol"}), 400

        symbol = data["symbol"].upper()
        print(f"Processing symbol: {symbol}")  # Debug line

        # Validate symbol
        stock = yf.Ticker(symbol)
        info = stock.info
        print(f"Stock info fetched: {bool(info)}")  # Debug line

        if not info:
            return jsonify({"error": "Invalid stock symbol"}), 404

        # Get current price
        hist = stock.history(period="5d")
        print(f"Historical data length: {len(hist)}")  # Debug line

        if len(hist) == 0:
            return jsonify({"error": "No data available for this symbol"}), 404

        current_price = float(hist["Close"].iloc[-1])
        print(f"Current price: {current_price}")  # Debug line

        # Make prediction
        print("Making prediction...")
        predicted_price = predictor.predict_next_price(symbol)
        print(f"Predicted price: {predicted_price}")  # Debug line

        if predicted_price is None:
            return jsonify({"error": "Could not make prediction"}), 500

        # Calculate change
        change = predicted_price - current_price
        change_percent = (change / current_price) * 100

        return jsonify(
            {
                "symbol": symbol,
                "company_name": info.get("longName", "Unknown"),
                "current_price": round(current_price, 2),
                "predicted_price": round(predicted_price, 2),
                "change": round(change, 2),
                "change_percent": round(change_percent, 2),
                "direction": "UP" if change > 0 else "DOWN",
            }
        )

    except Exception as e:
        print(f"Error in predict_stock: {str(e)}")  # Debug line
        print(traceback.format_exc())  # Full traceback
        return jsonify({"error": str(e), "details": traceback.format_exc()}), 500


# For local development only
# Add this at the very end of app.py
if __name__ == "__main__":
    import os

    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port, debug=True)
