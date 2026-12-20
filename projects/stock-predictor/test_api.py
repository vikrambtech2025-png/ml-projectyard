import json

import requests

# Test the API
url = "http://localhost:8000/predict"
data = {"symbol": "AAPL"}

try:
    response = requests.post(url, json=data)
    print("Status Code:", response.status_code)
    print("Response:", response.json())
except Exception as e:
    print("Error:", str(e))
