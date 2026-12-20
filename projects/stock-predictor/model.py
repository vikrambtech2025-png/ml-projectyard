from datetime import datetime, timedelta

import joblib
import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_squared_error


class StockPredictor:
    def __init__(self):
        self.model = LinearRegression()
        self.is_trained = False

    def fetch_data(self, symbol, period="1y"):
        """Fetch stock data from Yahoo Finance"""
        try:
            print(f"Fetching data for {symbol}")
            stock = yf.Ticker(symbol)
            data = stock.history(period=period)
            print(f"Got {len(data)} rows of data")
            return data
        except Exception as e:
            print(f"Error fetching data: {e}")
            return None

    def prepare_features(self, data):
        """Prepare features for training"""
        df = data.copy()
        df["Day"] = range(len(df))
        df["MA_5"] = df["Close"].rolling(window=5).mean()
        df["MA_10"] = df["Close"].rolling(window=10).mean()
        df["RSI"] = self.calculate_rsi(df["Close"])
        return df.dropna()

    def calculate_rsi(self, prices, window=14):
        """Calculate Relative Strength Index"""
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi

    def train(self, symbol):
        """Train the model"""
        print(f"Training model for {symbol}")
        # Fetch data
        data = self.fetch_data(symbol)
        if data is None or len(data) < 30:
            print("Not enough data for training")
            return False

        # Prepare features
        df = self.prepare_features(data)
        if len(df) < 10:
            print("Not enough prepared data")
            return False

        # Prepare training data
        X = df[["Day", "MA_5", "MA_10", "RSI"]].values
        y = df["Close"].values

        # Train model
        self.model.fit(X[:-5], y[:-5])  # Use all but last 5 days for training
        self.is_trained = True

        # Calculate accuracy on recent data
        predictions = self.model.predict(X[-10:])
        actual = y[-10:]
        mse = mean_squared_error(actual, predictions)

        return {"mse": mse, "last_price": float(y[-1]), "data_points": len(df)}

    def predict_next_price(self, symbol):
        """Predict next day's price"""
        try:
            print(f"Predicting for {symbol}")
            if not self.is_trained:
                print("Training model first...")
                train_result = self.train(symbol)
                if not train_result:
                    print("Training failed")
                    return None

            # Get latest data for prediction
            print("Fetching recent data...")
            data = self.fetch_data(symbol, period="30d")
            if data is None:
                print("Failed to fetch data")
                return None

            df = self.prepare_features(data)
            if len(df) == 0:
                print("No prepared data")
                return None

            # Get last row features
            last_row = df.iloc[-1]
            features = [
                [
                    len(df),  # Next day number
                    last_row["MA_5"],
                    last_row["MA_10"],
                    last_row["RSI"],
                ]
            ]

            print(f"Features for prediction: {features}")
            prediction = self.model.predict(features)[0]
            print(f"Prediction: {prediction}")
            return float(prediction)

        except Exception as e:
            print(f"Error in predict_next_price: {e}")
            import traceback

            traceback.print_exc()
            return None

    def save_model(self, filename="stock_model.pkl"):
        """Save trained model"""
        joblib.dump(self.model, filename)

    def load_model(self, filename="stock_model.pkl"):
        """Load trained model"""
        try:
            self.model = joblib.load(filename)
            self.is_trained = True
            return True
        except:
            return False


# Global predictor instance
predictor = StockPredictor()
