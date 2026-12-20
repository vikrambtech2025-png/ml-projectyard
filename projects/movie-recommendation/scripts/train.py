import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print(f"Train script for {ROOT}.")
print("Recommendation baseline uses dataset statistics; run scripts/fetch_data.py to populate data/.")
