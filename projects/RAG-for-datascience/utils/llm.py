import requests
import re
from utils.config import SARVAM_API_KEY

SARVAM_URL = "https://api.sarvam.ai/v1/chat/completions"

def clean_response(text):
    # Remove <think>...</think> blocks
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return text.strip()

def call_llm(prompt):
    headers = {
        "Authorization": f"Bearer {SARVAM_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "sarvam-m",
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.7
    }

    try:
        response = requests.post(SARVAM_URL, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()

        raw_output = data["choices"][0]["message"]["content"]
        clean_output = clean_response(raw_output)

        return clean_output

    except Exception as e:
        return f"Error calling LLM: {str(e)}"