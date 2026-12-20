"""Probe llama3.2:3b with the production prompt vs a refusal-proof variant."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_loader import chat_complete
from dotenv import load_dotenv

load_dotenv(override=True)

context = (
    "- Q3 2025 Market Intelligence Report Executive Summary Revenue grew to $37M in Q3 2025, "
    "led by the Cloud product line (22M USD). Devices declined slightly while Services "
    "accelerated after the model-licensing deal announced in August.\n"
    "- The Cloud line passed Devices in Q2 and widened the gap through Q3.\n"
    "- Competitive landscape Three clusters dominate.\n"
    "- Chemistry | Cost $/kWh | Density Wh/kg LFP | 45 | 210 NMC 811.\n"
    "- MAJESTRONICZ 10, Nachiappa 2nd St, Erode... Invoice total."
)

print("---- PROMPT A (current production prompt) ----")
user_a = (
    "Use the context to answer the question.\n\n"
    f"Context:\n{context}\n"
    "Answer concisely and accurately. If the context does not contain the answer, say 'I don't know'."
)
print(
    chat_complete(
        [
            {"role": "system", "content": "You answer questions using only the provided context"},
            {"role": "user", "content": user_a},
        ],
        max_tokens=120,
        temperature=0.2,
    )
)
print()
print("---- PROMPT B (no refusal latch-phrase) ----")
user_b = (
    "Context:\n"
    + context
    + "\n\nQuestion: What was the company total revenue in Q3 2025?\n"
    "Answer with the exact figure from the context."
)
print(
    chat_complete(
        [
            {"role": "system", "content": "You are a helpful analyst. Answer strictly from the context."},
            {"role": "user", "content": user_b},
        ],
        max_tokens=120,
        temperature=0.2,
    )
)