from dataclasses import dataclass
from typing import Final

import pandas as pd
import requests
import streamlit as st

# API Constants
BASE_URL: Final[str] = "https://api.coingecko.com/api/v3/coins/markets"
HISTORY_URL: Final[str] = "https://api.coingecko.com/api/v3/coins/{id}/market_chart"


@dataclass
class Coin:
    id: str
    name: str
    symbol: str
    current_price: float
    high_24h: float
    low_24h: float
    price_change_24h: float
    price_change_percentage_24h: float


def get_coins(vs_currency: str = "usd") -> list[Coin]:
    pay_load = {
        "vs_currency": vs_currency,
        "order": "market_cap_desc",
        "per_page": 50,
        "page": 1,
    }
    try:
        response = requests.get(BASE_URL, params=pay_load)
        response.raise_for_status()
        data = response.json()
        return [
            Coin(
                id=item["id"],
                name=item["name"],
                symbol=item["symbol"],
                current_price=item["current_price"],
                high_24h=item["high_24h"],
                low_24h=item["low_24h"],
                price_change_24h=item["price_change_24h"],
                price_change_percentage_24h=item["price_change_percentage_24h"],
            )
            for item in data
        ]
    except Exception as e:
        st.error(f"An error occurred: {e}")
        return []


def get_price_history(
    coin_id: str, vs_currency: str = "usd", days: int = 7
) -> pd.DataFrame:
    url = HISTORY_URL.format(id=coin_id)
    params = {"vs_currency": vs_currency, "days": days}
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        prices = response.json()["prices"]
        df = pd.DataFrame(prices, columns=["timestamp", "price"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
        return df
    except Exception as e:
        st.warning(f"Could not fetch history: {e}")
        return pd.DataFrame()


# Main dashboard logic
if __name__ == "__main__":
    st.set_page_config(
        page_title="Cryptocurrency Dashboard",
        page_icon=":chart_with_upwards_trend:",
        layout="wide",
    )
    st.title("Real Time Crypto Tracker Dashboard")

    currency = st.sidebar.selectbox("Select Currency", ["usd", "inr", "eur", "jpy"])
    coins = get_coins(currency)

    if coins:
        coin_options = [f"{c.name} ({c.symbol.upper()})" for c in coins]
        selected_coin_str = st.sidebar.selectbox("Select Coin", coin_options)

        # Match selection to object
        coin_obj = next(
            c for c in coins if f"{c.name} ({c.symbol.upper()})" == selected_coin_str
        )

        st.subheader(f"{coin_obj.name} ({coin_obj.symbol.upper()})")
        st.metric(
            f"Current Price", f"{coin_obj.current_price :,.2f} {currency.upper()}"
        )

        col1, col2, col3 = st.columns(3)
        col1.metric("24h High", f"{coin_obj.high_24h :,.2f} {currency.upper()}")
        col2.metric("24h Low", f"{coin_obj.low_24h :,.2f} {currency.upper()}")
        col3.metric("Change (24h)", f"{coin_obj.price_change_24h :,.2f}")

        df_history = get_price_history(coin_obj.id, vs_currency=currency)
        if not df_history.empty:
            st.line_chart(df_history.set_index("timestamp")["price"])
        else:
            st.info("No historical data available.")
    else:
        st.error("No coin data available.")
