import json
import os

MEMORY_PATH = "cag/memory.json"


def load_memory():
    if not os.path.exists(MEMORY_PATH):
        return []

    with open(MEMORY_PATH, "r") as f:
        return json.load(f)


def save_memory(memory):
    with open(MEMORY_PATH, "w") as f:
        json.dump(memory, f, indent=4)


def store_interaction(query, response):
    memory = load_memory()

    memory.append({
        "query": query,
        "response": response
    })

    save_memory(memory)


def retrieve_similar(query):
    memory = load_memory()

    for item in memory:
        if query.lower() in item["query"].lower():
            return item["response"]

    return None